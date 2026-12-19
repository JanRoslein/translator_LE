"""
Tests for the consolidated service layer: chunker, validators, extractor,
cache manager, LLM client and translation service.
"""

import base64

import pytest
from unittest.mock import AsyncMock, MagicMock

from app.services.chunker import TextChunker
from app.services import validators
from app.services.validators import ValidationError
from app.services.extractor import FileExtractor
from app.services.cache_manager import CacheManager
from app.services.llm_client import LLMClient
from app.services.translation_service import TranslationService


# ============================================
# TextChunker
# ============================================
class TestTextChunker:
    def test_short_text_single_chunk(self):
        chunker = TextChunker(token_limit=2048)
        chunks = chunker.chunk_text("Hello world. This is a short text.")
        assert len(chunks) == 1
        assert chunks[0][0] == 0

    def test_long_text_multiple_chunks_preserves_order(self):
        chunker = TextChunker(token_limit=15, words_per_token=0.75)
        text = ("This is sentence number one. This is sentence number two. "
                "This is sentence number three. This is sentence number four. "
                "This is sentence number five. This is sentence number six.")
        chunks = chunker.chunk_text(text)
        assert len(chunks) > 1
        indices = [idx for idx, _ in chunks]
        assert indices == sorted(indices)

    def test_empty_text_returns_no_chunks(self):
        assert TextChunker().chunk_text("   ") == []

    def test_sentences_not_cut_in_half(self):
        chunker = TextChunker(token_limit=15, words_per_token=0.75)
        text = ("Alpha. Bravo. Charlie. Delta. Echo. Foxtrot.")
        for _, chunk in chunker.chunk_text(text):
            assert chunk.strip() in text
            assert chunk.endswith('.')


# ============================================
# Validators
# ============================================
class TestValidators:
    def test_validate_language_code_ok(self):
        assert validators.validate_language_code('en') == 'en'
        assert validators.validate_language_code('  ES ') == 'es'

    def test_validate_language_code_unknown(self):
        with pytest.raises(ValidationError):
            validators.validate_language_code('xx')

    def test_validate_language_code_missing(self):
        with pytest.raises(ValidationError):
            validators.validate_language_code('')

    def test_validate_translation_type(self):
        assert validators.validate_translation_type('text') == 'text'
        with pytest.raises(ValidationError):
            validators.validate_translation_type('video')

    def test_validate_character_count(self):
        assert validators.validate_character_count('hello', max_length=10) == 'hello'
        with pytest.raises(ValidationError):
            validators.validate_character_count('x' * 6000)

    def test_validate_file_size(self):
        validators.validate_file_size(b'x' * 1024)  # small ok
        with pytest.raises(ValidationError):
            validators.validate_file_size(b'x' * (validators.MAX_FILE_SIZE_MB * 1024 * 1024 + 1))

    def test_validate_file_type(self):
        assert validators.validate_file_type('doc.pdf') == 'pdf'
        with pytest.raises(ValidationError):
            validators.validate_file_type('evil.exe')


# ============================================
# FileExtractor
# ============================================
class TestFileExtractor:
    def test_extract_txt(self):
        assert FileExtractor().extract('a.txt', 'Hello world') == 'Hello world'

    def test_extract_unsupported(self):
        with pytest.raises(ValueError):
            FileExtractor().extract('a.exe', b'x')

    def test_extract_docx(self):
        from docx import Document
        buffer = __import__('io').BytesIO()
        doc = Document()
        doc.add_paragraph('Hello from docx')
        doc.save(buffer)
        text = FileExtractor().extract('a.docx', buffer.getvalue())
        assert 'Hello from docx' in text

    def test_extract_pdf(self):
        import fitz
        pdf = fitz.open()
        page = pdf.new_page()
        page.insert_text((72, 72), 'Hello from pdf')
        data = pdf.tobytes()
        pdf.close()
        text = FileExtractor().extract('a.pdf', data)
        assert 'Hello from pdf' in text


# ============================================
# CacheManager (memory fallback when Redis unreachable)
# ============================================
class TestCacheManager:
    @pytest.fixture
    def cache(self):
        return CacheManager(redis_url='redis://127.0.0.1:1/0', default_ttl=60)

    def test_set_get(self, cache):
        key = cache.make_key('result', 'en', 'es', 'hello')
        cache.set(key, 'hola')
        assert cache.get(key) == 'hola'

    def test_delete(self, cache):
        key = cache.make_key('result', 'en', 'es', 'hello')
        cache.set(key, 'hola')
        cache.delete(key)
        assert cache.get(key) is None

    def test_ttl_expiry(self, cache):
        key = 'translation:test:x'
        cache.set(key, 'v', ttl=1)
        import time
        time.sleep(1.1)
        assert cache.get(key) is None

    async def test_async_set_get(self, cache):
        key = cache.make_key('result', 'en', 'es', 'async-hello')
        await cache.aset(key, 'hola')
        assert await cache.aget(key) == 'hola'


# ============================================
# LLMClient
# ============================================
class TestLLMClient:
    def test_build_messages(self):
        client = LLMClient(base_url='http://x/v1', model='m', api_key='k')
        messages = client.build_messages('hello', 'en', 'es')
        assert messages[0]['role'] == 'system'
        assert 'English' in messages[0]['content']
        assert 'Spanish' in messages[0]['content']
        assert messages[1]['role'] == 'user'
        assert 'hello' in messages[1]['content']

    def test_translate_sync_mocked(self):
        client = LLMClient(base_url='http://x/v1', model='m', api_key='k')
        client.client = MagicMock()
        client.client.chat.completions.create.return_value = MagicMock(
            choices=[MagicMock(message=MagicMock(content='hola'))]
        )
        assert client.translate('hello', 'en', 'es') == 'hola'

    async def test_translate_async_mocked(self):
        client = LLMClient(base_url='http://x/v1', model='m', api_key='k')
        client.async_client = MagicMock()
        client.async_client.chat.completions.create = AsyncMock(return_value=MagicMock(
            choices=[MagicMock(message=MagicMock(content='hola'))]
        ))
        assert await client.translate_async('hello', 'en', 'es') == 'hola'

    def test_translate_raises_llm_error_on_failure(self):
        client = LLMClient(base_url='http://x/v1', model='m', api_key='k')
        client.client = MagicMock()
        client.client.chat.completions.create.side_effect = Exception('boom')
        from app.services.llm_client import LLMError
        with pytest.raises(LLMError):
            client.translate('hello', 'en', 'es')


# ============================================
# TranslationService
# ============================================
class TestTranslationService:
    @pytest.fixture
    def service(self):
        llm = MagicMock()
        llm.translate.return_value = 'hola'
        llm.translate_async = AsyncMock(return_value='hola')
        return TranslationService(llm_client=llm,
                                  cache=CacheManager(redis_url='redis://127.0.0.1:1/0'))

    def test_translate_text(self, service):
        assert service.translate_text('hello', 'en', 'es') == 'hola'

    def test_translate_text_same_lang_returns_original(self, service):
        assert service.translate_text('hello', 'en', 'en') == 'hello'
        service.llm_client.translate.assert_not_called()

    async def test_translate_text_async(self, service):
        assert await service.translate_text_async('hello', 'en', 'es') == 'hola'

    def test_translate_text_async_from_sync(self, service):
        assert service.translate_text_async_from_sync('hello', 'en', 'es') == 'hola'

    def test_validation_error_unknown_lang(self, service):
        with pytest.raises(ValidationError):
            service.translate_text('hello', 'en', 'xx')

    def test_validation_error_too_long(self, service):
        with pytest.raises(ValidationError):
            service.translate_text('x' * 6000, 'en', 'es')

    def test_caches_results(self, service):
        first = service.translate_text('cached phrase', 'en', 'es')
        second = service.translate_text('cached phrase', 'en', 'es')
        assert first == second == 'hola'
        assert service.llm_client.translate.call_count == 1

    def test_available_languages(self, service):
        langs = service.get_available_languages()
        assert 'en' in langs and 'es' in langs
