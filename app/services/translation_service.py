"""
Translation service - orchestrates the end-to-end translation flow.

Consolidated from the previous mock-based `app_services/translation_service.py`
and `app/services/translator.py` (langchain). Now talks to the LLM through
`app.services.llm_client.LLMClient` using the OpenAI SDK, with chunking,
caching, sanitization and validation applied consistently for both the
synchronous fast-path and the asynchronous path.
"""

import asyncio
import logging
from typing import Dict, List, Optional, Tuple

from config import Config

from .llm_client import LLMClient, LLMError
from .chunker import TextChunker
from .extractor import FileExtractor
from .cache_manager import CacheManager, get_cache_manager
from .input_sanitizer import InputSanitizer
from .validators import (
    ValidationError,
    SUPPORTED_LANGUAGES,
    validate_character_count,
    validate_language_code,
    validate_file_size,
    validate_file_type,
)

logger = logging.getLogger(__name__)


class TranslationService:
    """High-level translation service.

    Provides both synchronous and asynchronous entry points so the
    sync fast-path (WSGI) and asyncio paths (SSE, async endpoints,
    Celery worker via asyncio.run) share identical logic.
    """

    def __init__(
        self,
        llm_client: Optional[LLMClient] = None,
        chunker: Optional[TextChunker] = None,
        extractor: Optional[FileExtractor] = None,
        cache: Optional[CacheManager] = None,
    ):
        self.llm_client = llm_client or LLMClient()
        self.chunker = chunker or TextChunker(
            token_limit=Config.CHUNK_TOKEN_LIMIT,
            words_per_token=Config.WORDS_PER_TOKEN,
        )
        self.extractor = extractor or FileExtractor()
        self.cache = cache or get_cache_manager()

    # ------------------------------------------------------------------
    # Language / capability helpers
    # ------------------------------------------------------------------
    @staticmethod
    def get_available_languages() -> List[str]:
        return sorted(SUPPORTED_LANGUAGES)

    @staticmethod
    def get_language_names() -> Dict[str, str]:
        return dict(SUPPORTED_LANGUAGES)

    # ------------------------------------------------------------------
    # Core translation (sync fast-path)
    # ------------------------------------------------------------------
    def translate_text(self, text: str, source_lang: str, target_lang: str) -> str:
        """Translate plain text synchronously (fast path)."""
        text = validate_character_count(text)
        source_lang = validate_language_code(source_lang)
        target_lang = validate_language_code(target_lang)

        if source_lang == target_lang:
            return text

        text = InputSanitizer.sanitize(text)
        if not text:
            raise ValidationError("Text to translate is empty after sanitization")

        return self._translate_full(text, source_lang, target_lang)

    def translate_file(self, filename: str, file_content: bytes,
                       source_lang: str, target_lang: str,
                       ocr: bool = False, ocr_model: str = None) -> str:
        """Extract and translate a file synchronously.

        `ocr=True` (scanned PDF) transcribes pages with a vision model
        (default OCR_MODEL / lfm3-vl-2b) before translation.
        """
        validate_file_type(filename)
        validate_file_size(file_content)
        source_lang = validate_language_code(source_lang)
        target_lang = validate_language_code(target_lang)

        extracted = self.extractor.extract(
            filename, file_content, ocr=ocr, ocr_model=ocr_model,
            llm_base_url=self.llm_client.base_url,
            llm_api_key=self.llm_client.api_key,
        )
        if not extracted.strip():
            raise ValidationError("No text could be extracted from the uploaded file. "
                "If this is a scanned PDF (no text layer), enable OCR (scanned PDF) "
                "with a vision model such as lfm3-vl-2b.")

        return self._translate_full(extracted, source_lang, target_lang)

    # ------------------------------------------------------------------
    # Core translation (async path)
    # ------------------------------------------------------------------
    async def translate_text_async(self, text: str, source_lang: str, target_lang: str) -> str:
        """Translate plain text asynchronously (uses AsyncOpenAI)."""
        text = validate_character_count(text)
        source_lang = validate_language_code(source_lang)
        target_lang = validate_language_code(target_lang)

        if source_lang == target_lang:
            return text

        text = InputSanitizer.sanitize(text)
        if not text:
            raise ValidationError("Text to translate is empty after sanitization")

        return await self._translate_full_async(text, source_lang, target_lang)

    async def translate_file_async(self, filename: str, file_content: bytes,
                                   source_lang: str, target_lang: str,
                                   ocr: bool = False, ocr_model: str = None) -> str:
        """Extract and translate a file asynchronously."""
        validate_file_type(filename)
        validate_file_size(file_content)
        source_lang = validate_language_code(source_lang)
        target_lang = validate_language_code(target_lang)

        extracted = self.extractor.extract(
            filename, file_content, ocr=ocr, ocr_model=ocr_model,
            llm_base_url=self.llm_client.base_url,
            llm_api_key=self.llm_client.api_key,
        )
        if not extracted.strip():
            raise ValidationError("No text could be extracted from the uploaded file. "
                "If this is a scanned PDF (no text layer), enable OCR (scanned PDF) "
                "with a vision model such as lfm3-vl-2b.")

        return await self._translate_full_async(extracted, source_lang, target_lang)

    # ------------------------------------------------------------------
    # Async driver usable from sync contexts (Celery workers)
    # ------------------------------------------------------------------
    def translate_text_async_from_sync(self, text, source_lang, target_lang) -> str:
        """Run the async translation path from a sync caller via asyncio.run."""
        return asyncio.run(self.translate_text_async(text, source_lang, target_lang))

    def translate_file_async_from_sync(self, filename, file_content,
                                       source_lang, target_lang,
                                       ocr: bool = False, ocr_model: str = None) -> str:
        """Run the async file path from a sync caller via asyncio.run."""
        return asyncio.run(self.translate_file_async(
            filename, file_content, source_lang, target_lang,
            ocr=ocr, ocr_model=ocr_model))

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    def _cache_key(self, text: str, source_lang: str, target_lang: str) -> str:
        # Include provider + model so results cached from one LLM are not
        # served for a different provider/model selection.
        return self.cache.make_key(
            'result',
            self.llm_client.base_url,
            self.llm_client.model,
            source_lang, target_lang, text,
        )

    def _translate_full(self, text: str, source_lang: str, target_lang: str) -> str:
        """Translate text synchronously, chunking as needed, with cache lookup."""
        cache_key = self._cache_key(text, source_lang, target_lang)
        cached = self.cache.get(cache_key)
        if cached:
            logger.debug("Translation cache hit (%s->%s)", source_lang, target_lang)
            return cached

        chunks = self.chunker.chunk_text(text)
        translated_parts: List[str] = []

        for idx, chunk in chunks:
            translated = self.llm_client.translate(chunk, source_lang, target_lang)
            translated_parts.append(translated)
            logger.info("Translated chunk %d/%d (%s->%s)", idx + 1, len(chunks),
                        source_lang, target_lang)

        result = '\n\n'.join(translated_parts)
        self.cache.set(cache_key, result)
        return result

    async def _translate_full_async(self, text: str, source_lang: str, target_lang: str) -> str:
        """Translate text asynchronously, chunking as needed, with cache lookup."""
        cache_key = self._cache_key(text, source_lang, target_lang)
        cached = await self.cache.aget(cache_key)
        if cached:
            logger.debug("Translation cache hit (%s->%s)", source_lang, target_lang)
            return cached

        chunks = self.chunker.chunk_text(text)
        translated_parts: List[str] = []

        for idx, chunk in chunks:
            translated = await self.llm_client.translate_async(chunk, source_lang, target_lang)
            translated_parts.append(translated)
            logger.info("Translated chunk %d/%d (%s->%s)", idx + 1, len(chunks),
                        source_lang, target_lang)

        result = '\n\n'.join(translated_parts)
        await self.cache.aset(cache_key, result)
        return result


_service_instance: Optional[TranslationService] = None


def get_translation_service(llm_client: Optional[LLMClient] = None) -> TranslationService:
    """Return a cached TranslationService, optionally with an injected client."""
    global _service_instance
    if _service_instance is None or llm_client is not None:
        _service_instance = TranslationService(llm_client=llm_client)
    return _service_instance


__all__ = [
    'TranslationService',
    'TranslationError',
    'get_translation_service',
]

# Alias for imports that expect a domain error type.
TranslationError = LLMError
