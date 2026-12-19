"""
Celery configuration for async translation processing.

Single source of truth is `config.py` (REDIS_URL, CELERY_* settings,
loaded from env / .env). Queues:
    text_translations    - plain-text translation tasks
    file_translations    - text-content file translation tasks
    document_processing  - PDF/DOCX document processing + translation
"""

from pathlib import Path

from celery import Celery
from celery.schedules import crontab

from config import Config

# Queue routing for the worker tasks
CELERY_TASK_ROUTES = {
    'app_worker.tasks.translate_text_task': {'queue': 'text_translations'},
    'app_worker.tasks.translate_file_task': {'queue': 'file_translations'},
    'app_worker.tasks.process_document_task': {'queue': 'document_processing'},
    'app_worker.tasks.cleanup_old_directories': {'queue': 'document_processing'},
}

CELERY_BEAT_SCHEDULE = {
    'cleanup-old-translation-directories': {
        'task': 'app_worker.tasks.cleanup_old_directories',
        'schedule': crontab(minute=0, hour=3),  # Daily at 03:00 UTC
        'args': (24,),  # Remove directories older than 24 hours
    },
}

# Upload base directory (from config, which itself reads UPLOAD_FOLDER)
UPLOAD_DIR = Path(Config.UPLOAD_FOLDER)


def _make_app() -> Celery:
    app = Celery(
        'translation_worker',
        broker=Config.CELERY_BROKER_URL,
        backend=Config.CELERY_RESULT_BACKEND,
        include=['app_worker.tasks'],
    )
    app.conf.update(
        task_routes=CELERY_TASK_ROUTES,
        beat_schedule=CELERY_BEAT_SCHEDULE,
        task_track_started=True,
        task_time_limit=Config.CELERY_TASK_TIME_LIMIT,
        task_soft_time_limit=Config.CELERY_TASK_SOFT_TIME_LIMIT,
        task_max_retries=Config.CELERY_TASK_MAX_RETRIES,
        result_expires=Config.CELERY_RESULT_EXPIRES,
        result_serializer='json',
        accept_content=['json'],
        task_serializer='json',
        timezone='UTC',
        worker_prefetch_multiplier=1,
        worker_max_tasks_per_child=100,
        worker_send_task_events=True,
        task_send_sent_event=True,
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_hijack_root_logger=False,
    )
    return app


celery_app = _make_app()


def get_celery_app() -> Celery:
    """Return the configured Celery application."""
    return celery_app


def validate_redis_config() -> dict:
    """Validate the Redis / broker configuration."""
    issues = []
    if not Config.CELERY_BROKER_URL:
        issues.append("CELERY_BROKER_URL not configured")
    return {'valid': len(issues) == 0, 'issues': issues}


def init_celery_config(app) -> Celery:
    """Align the Celery app with Flask configuration."""
    from flask import current_app

    celery_app.conf.update({
        'broker_url': current_app.config.get('CELERY_BROKER_URL', Config.CELERY_BROKER_URL),
        'result_backend': current_app.config.get('CELERY_RESULT_BACKEND', Config.CELERY_RESULT_BACKEND),
    })

    validation = validate_redis_config()
    if not validation['valid']:
        for issue in validation['issues']:
            app.logger.warning("Redis configuration issue: %s", issue)
    return celery_app


__all__ = [
    'celery_app',
    'get_celery_app',
    'UPLOAD_DIR',
    'init_celery_config',
    'validate_redis_config',
]
