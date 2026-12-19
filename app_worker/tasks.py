"""
Celery tasks for async translation processing.

Consolidated rewrite: uses the new `app.services` layer (real LLM via the
OpenAI SDK, chunking, caching, validation) and runs the translation through
the asyncio path inside the worker. Task IDs are honored when provided so
task directories line up with the task_id returned to clients.

Retry policy:
- Validation errors fail immediately (no pointless retries).
- Transient errors (LLM/network) are retried with Celery.
"""

import base64
import logging
import os
import shutil
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from celery.utils.log import get_task_logger

from celery_config import celery_app, UPLOAD_DIR
from app.services.extractor import FileExtractor
from app.services.llm_client import LLMClient, LLMError, extract_llm_overrides
from app.services.translation_service import TranslationService
from app.services.validators import ValidationError, validate_language_code
from app.security import log_security_event

logger = get_task_logger(__name__)

# Queue subfolders for task output storage
TEXT_QUEUE_DIR = 'text_translations'
FILE_QUEUE_DIR = 'file_translations'
DOCUMENT_QUEUE_DIR = 'document_processing'

MAX_FILE_SIZE_MB = int(os.environ.get('MAX_FILE_SIZE_MB', '100'))
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024


# ============================================
# Storage helpers
# ============================================
def create_uuid_directory(base_dir: Path = None, subfolder: str = None,
                          task_uuid: str = None) -> str:
    """Create (or reuse) a task directory named by task_uuid."""
    if base_dir is None:
        base_dir = UPLOAD_DIR
    if subfolder:
        base_dir = base_dir / subfolder
    task_uuid = task_uuid or str(uuid.uuid4())
    task_dir = base_dir / task_uuid
    task_dir.mkdir(parents=True, exist_ok=True)
    return task_uuid


def delete_uuid_directory(uuid_dir: str, base_dir: Path = None):
    """Recursively delete a task directory."""
    if base_dir is None:
        base_dir = UPLOAD_DIR
    target_dir = base_dir / uuid_dir
    if target_dir.exists():
        try:
            shutil.rmtree(target_dir)
            logger.info("Deleted task directory: %s", target_dir)
        except Exception as e:
            logger.error("Failed to delete directory %s: %s", target_dir, e)


def get_task_output_path(task_uuid: str, filename: str,
                         base_dir: Path = None, subfolder: str = None) -> Path:
    """Return the path for a task output file."""
    if base_dir is None:
        base_dir = UPLOAD_DIR
    if subfolder:
        base_dir = base_dir / subfolder
    return base_dir / task_uuid / filename


def _should_retry(exc: Exception) -> bool:
    """Return True for transient errors worth retrying."""
    if isinstance(exc, ValidationError):
        return False
    if isinstance(exc, LLMError):
        return True
    if isinstance(exc, (ConnectionError, TimeoutError, OSError)):
        return True
    return False


def _handle_task_error(self, exc: Exception, task_id: str, kind: str):
    logger.error("%s failed for task %s: %s", kind, task_id, exc)
    log_security_event('task_failed', f'{kind} task failed', task_id=task_id, error=str(exc))
    if _should_retry(exc) and self.request.retries < self.max_retries:
        raise self.retry(exc=exc, countdown=60)
    raise exc


def _validate_language_pair(source_lang: str, target_lang: str) -> tuple:
    source_lang = validate_language_code(source_lang)
    target_lang = validate_language_code(target_lang)
    if source_lang == target_lang:
        raise ValidationError("Source and target languages must be different")
    return source_lang, target_lang


def _build_service(llm_overrides: Optional[Dict[str, str]] = None) -> TranslationService:
    """Build a TranslationService honoring per-task LLM provider overrides.

    `llm_overrides` may contain `base_url`, `api_key`, `model` (canonical
    names or `llm_*` aliases). Invalid input raises ValidationError so the
    task fails fast without retries. Note: overrides are transported via the
    Celery broker; use TLS/firewalling on Redis in production. Nothing is
    logged that contains secrets.
    """
    try:
        overrides = extract_llm_overrides(llm_overrides)
    except ValueError as e:
        raise ValidationError(str(e)) from e
    if overrides:
        return TranslationService(llm_client=LLMClient.from_overrides(overrides))
    return TranslationService()


# ============================================
# Translation tasks
# ============================================
@celery_app.task(
    bind=True,
    name='app_worker.tasks.translate_text_task',
    queue='text_translations',
    max_retries=3,
    default_retry_delay=60,
)
def translate_text_task(self, source_text: str, source_lang: str, target_lang: str,
                        task_id: str = None, user_id: str = None,
                        llm_overrides: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """Translate plain text asynchronously."""
    task_uuid = task_id or self.request.id or str(uuid.uuid4())
    task_uuid_dir = create_uuid_directory(subfolder=TEXT_QUEUE_DIR, task_uuid=task_uuid)

    logger.info("Starting text translation task: %s", task_uuid)
    log_security_event('task_started', 'Text translation task started',
                       task_id=task_uuid, source_lang=source_lang, target_lang=target_lang)

    try:
        source_lang, target_lang = _validate_language_pair(source_lang, target_lang)
        service = _build_service(llm_overrides)

        result = service.translate_text_async_from_sync(
            source_text, source_lang, target_lang
        )

        result_file = get_task_output_path(task_uuid, 'translation.txt',
                                           subfolder=TEXT_QUEUE_DIR)
        result_file.write_text(result, encoding='utf-8')

        log_security_event('task_completed', 'Text translation task completed',
                           task_id=task_uuid, output_size=len(result))
        return {
            'success': True,
            'task_id': task_uuid,
            'translation': result,
            'source_lang': source_lang,
            'target_lang': target_lang,
            'output_path': str(result_file),
            'timestamp': datetime.now().isoformat(),
        }
    except Exception as e:
        _handle_task_error(self, e, task_uuid, 'Text translation')


@celery_app.task(
    bind=True,
    name='app_worker.tasks.translate_file_task',
    queue='file_translations',
    max_retries=3,
    default_retry_delay=60,
)
def translate_file_task(self, filename: str, file_content: str, source_lang: str,
                        target_lang: str, task_id: str = None, user_id: str = None,
                        file_type: str = 'text', content_type: str = None,
                        llm_overrides: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """Translate already-extracted text content from a file."""
    task_uuid = task_id or self.request.id or str(uuid.uuid4())
    task_uuid_dir = create_uuid_directory(subfolder=FILE_QUEUE_DIR, task_uuid=task_uuid)

    logger.info("Starting file translation task: %s", task_uuid)
    log_security_event('task_started', 'File translation task started',
                       task_id=task_uuid, filename=filename,
                       source_lang=source_lang, target_lang=target_lang)

    try:
        source_lang, target_lang = _validate_language_pair(source_lang, target_lang)
        service = _build_service(llm_overrides)

        result = service.translate_text_async_from_sync(
            file_content, source_lang, target_lang
        )

        result_filename = f'translation_{filename}'
        result_file = get_task_output_path(task_uuid, result_filename,
                                           subfolder=FILE_QUEUE_DIR)
        result_file.write_text(result, encoding='utf-8')

        log_security_event('task_completed', 'File translation task completed',
                           task_id=task_uuid, filename=filename, output_size=len(result))
        return {
            'success': True,
            'task_id': task_uuid,
            'translation': result,
            'source_lang': source_lang,
            'target_lang': target_lang,
            'filename': filename,
            'output_path': str(result_file),
            'timestamp': datetime.now().isoformat(),
        }
    except Exception as e:
        _handle_task_error(self, e, task_uuid, 'File translation')


@celery_app.task(
    bind=True,
    name='app_worker.tasks.process_document_task',
    queue='document_processing',
    max_retries=3,
    default_retry_delay=60,
)
def process_document_task(self, filename: str, file_content: str, source_lang: str,
                          target_lang: str, task_id: str = None, user_id: str = None,
                          content_type: str = None,
                          llm_overrides: Optional[Dict[str, str]] = None,
                          ocr: bool = False, ocr_model: str = None) -> Dict[str, Any]:
    """Extract text from a document (PDF/DOCX) and translate it asynchronously.

    `file_content` is a base64-encoded string so the JSON serializer is safe.
    """
    task_uuid = task_id or self.request.id or str(uuid.uuid4())
    task_uuid_dir = create_uuid_directory(subfolder=DOCUMENT_QUEUE_DIR, task_uuid=task_uuid)

    logger.info("Starting document processing task: %s", task_uuid)
    log_security_event('task_started', 'Document processing task started',
                       task_id=task_uuid, filename=filename,
                       source_lang=source_lang, target_lang=target_lang)

    try:
        source_lang, target_lang = _validate_language_pair(source_lang, target_lang)

        # Decode base64 transport payload to raw bytes
        try:
            raw_content = base64.b64decode(file_content.encode('utf-8'), validate=True)
        except Exception as exc:
            raise ValidationError("Invalid file content encoding") from exc

        if len(raw_content) > MAX_FILE_SIZE_BYTES:
            raise ValidationError(f"File size exceeds maximum of {MAX_FILE_SIZE_MB}MB")

        # OCR provider reuses translation provider unless overridden
        ov = llm_overrides or {}
        try:
            from app.services.llm_client import extract_llm_overrides
            ov = extract_llm_overrides(ov)
        except ValueError:
            ov = {}
        extractor = FileExtractor()
        extracted_text = extractor.extract(
            filename, raw_content, ocr=bool(ocr), ocr_model=ocr_model,
            llm_base_url=ov.get('base_url'),
            llm_api_key=ov.get('api_key'),
        )
        if not extracted_text.strip():
            raise ValidationError("No text could be extracted from the document")

        service = _build_service(llm_overrides)
        result = service.translate_text_async_from_sync(
            extracted_text, source_lang, target_lang
        )

        # Save original + translation
        original_file = get_task_output_path(task_uuid, filename,
                                             subfolder=DOCUMENT_QUEUE_DIR)
        original_file.parent.mkdir(parents=True, exist_ok=True)
        original_file.write_bytes(raw_content)

        result_filename = f'translation_{filename}'
        result_file = get_task_output_path(task_uuid, result_filename,
                                           subfolder=DOCUMENT_QUEUE_DIR)
        result_file.write_text(result, encoding='utf-8')

        log_security_event('task_completed', 'Document processing task completed',
                           task_id=task_uuid, filename=filename, output_size=len(result))
        return {
            'success': True,
            'task_id': task_uuid,
            'translation': result,
            'extracted_text': extracted_text,
            'source_lang': source_lang,
            'target_lang': target_lang,
            'filename': filename,
            'output_path': str(result_file),
            'timestamp': datetime.now().isoformat(),
        }
    except Exception as e:
        _handle_task_error(self, e, task_uuid, 'Document processing')


# ============================================
# Housekeeping
# ============================================
@celery_app.task(
    name='app_worker.tasks.cleanup_old_directories',
    queue='document_processing',
)
def cleanup_old_directories(max_age_hours: int = 24):
    """Remove task output directories older than max_age_hours."""
    now = time.time()
    cutoff = max_age_hours * 3600
    removed = 0

    for subfolder in (TEXT_QUEUE_DIR, FILE_QUEUE_DIR, DOCUMENT_QUEUE_DIR, 'user_uploads'):
        base = UPLOAD_DIR / subfolder
        if not base.exists():
            continue
        for entry in base.iterdir():
            if entry.is_dir() and (now - entry.stat().st_mtime) > cutoff:
                try:
                    shutil.rmtree(entry)
                    removed += 1
                    logger.info("Removed stale task directory: %s", entry)
                except Exception as e:
                    logger.error("Failed to remove %s: %s", entry, e)

    logger.info("Cleanup finished: removed %d stale directories", removed)
    return {'removed': removed}


# ============================================
# Task management helpers
# ============================================
def get_task_status(task_id: str) -> Dict[str, Any]:
    """Return the current status of a task."""
    from celery.result import AsyncResult
    result = AsyncResult(task_id, app=celery_app)
    return {
        'task_id': task_id,
        'state': result.state,
        'ready': result.ready(),
        'successful': result.successful() if result.ready() else None,
        'result': result.get(propagate=False) if result.ready() else None,
    }


def cancel_task(task_id: str) -> bool:
    """Attempt to revoke a queued/running task."""
    from celery.result import AsyncResult
    result = AsyncResult(task_id, app=celery_app)
    result.revoke(terminate=False)
    return True


__all__ = [
    'translate_text_task',
    'translate_file_task',
    'process_document_task',
    'cleanup_old_directories',
    'create_uuid_directory',
    'delete_uuid_directory',
    'get_task_output_path',
    'get_task_status',
    'cancel_task',
]
