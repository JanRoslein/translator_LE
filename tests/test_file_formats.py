"""Regression tests: file upload decoding, format support, chunking.

Covers the .docx/text 'no output' bug: the web UI sends base64 for EVERY
file type; text formats must be base64-decoded too, while plain-text API
callers must still work. Multi-format extraction + chunking roundtrip.
"""

import base64

import pytest

from app.routes.api import _decode_file_content
from app.services.chunker import TextChunker
from app.services.extractor import FileExtractor
from app.services.validators import ValidationError


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode('utf-8')


# ----------------------------------------------------------------------
# _decode_file_content
# ----------------------------------------------------------------------
class TestDecodeFileContent:
    def test_base64_text_txt(self):
        raw = b"Hello police report."
        assert _decode_file_content(_b64(raw), 'doc.txt') == raw

    def test_base64_markdown(self):
        raw = b"# Title\n\nSome **markdown**.\n"
        assert _decode_file_content(_b64(raw), 'doc.md') == raw

    def test_plain_text_txt_not_base64(self):
        assert _decode_file_content("plain hello world", 'doc.txt') == b"plain hello world"

    def test_plain_ascii_word_that_is_valid_b64_still_plain(self):
        # "test" is technically valid base64 but decodes to non-UTF-8 bytes;
        # it must stay plain text.
        assert _decode_file_content("test", 'doc.txt') == b"test"

    def test_base64_docx_binary(self):
        raw = b"PK\x03\x04" + bytes(range(256))
        assert _decode_file_content(_b64(raw), 'doc.docx') == raw

    def test_base64_pdf_binary(self):
        raw = b"%PDF-1.4\n..." + bytes(range(256))
        assert _decode_file_content(_b64(raw), 'doc.pdf') == raw

    def test_base64_with_newlines(self):
        raw = b"hello world " * 10
        wrapped = "\n".join([_b64(raw)[i:i+8] for i in range(0, len(_b64(raw)), 8)])
        assert _decode_file_content(wrapped, 'doc.txt') == raw

    def test_non_string_rejected(self):
        with pytest.raises(ValidationError):
            _decode_file_content(b'raw', 'doc.txt')


# ----------------------------------------------------------------------
# Extraction per format
# ----------------------------------------------------------------------
class TestFormats:
    def test_txt(self):
        assert FileExtractor().extract('a.txt', b"hello world") == "hello world"

    def test_markdown(self):
        assert FileExtractor().extract('a.md', b"# hi\n\ntext") == "# hi\n\ntext"

    def test_docx_roundtrip(self, tmp_path):
        docx = pytest.importorskip("docx")
        p = tmp_path / "t.docx"
        d = docx.Document(); d.add_paragraph("DOCX body text for testing.")
        d.save(str(p))
        out = FileExtractor().extract('t.docx', p.read_bytes())
        assert "DOCX body text for testing." in out

    def test_pdf_roundtrip(self, tmp_path):
        fitz = pytest.importorskip("fitz")
        p = tmp_path / "t.pdf"
        pdf = fitz.open(); page = pdf.new_page()
        page.insert_text((72, 72), "PDF body text for testing.")
        pdf.save(str(p)); pdf.close()
        out = FileExtractor().extract('t.pdf', p.read_bytes())
        assert "PDF body text for testing." in out

    def test_unsupported_extension(self):
        with pytest.raises(ValueError):
            FileExtractor().extract('a.exe', b"x")


# ----------------------------------------------------------------------
# Chunking + roundtrip
# ----------------------------------------------------------------------
class TestChunkingRoundtrip:
    def test_long_text_multi_chunk_ordered(self):
        text = " ".join(f"Sentence number {i} here." for i in range(1, 200))
        chunks = TextChunker(token_limit=50).chunk_text(text)
        assert len(chunks) > 1
        # indices ordered, no chunk empty
        idxs = [i for i, _ in chunks]
        assert idxs == sorted(idxs)
        assert all(c.strip() for _, c in chunks)
        # nothing dropped
        joined = " ".join(c for _, c in chunks)
        assert "Sentence number 1 " in joined and "Sentence number 199" in joined

    def test_chunk_then_translate_join(self):
        # service-level chunking preserves all content through translation
        from unittest.mock import MagicMock
        from app.services.translation_service import TranslationService
        from app.services.cache_manager import CacheManager
        llm = MagicMock(); llm.translate.side_effect = lambda t, s, tg: t  # echo
        svc = TranslationService(llm_client=llm, cache=CacheManager(redis_url='redis://127.0.0.1:1/0'))
        svc.chunker = TextChunker(token_limit=20)
        text = " ".join(f"Sentence {i}." for i in range(1, 100))
        out = svc.translate_text(text, 'en', 'es')
        assert llm.translate.call_count > 1
        # every input sentence survives somewhere in output
        for i in (1, 50, 99):
            assert f"Sentence {i}." in out
