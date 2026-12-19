"""OCR (scanned PDF) + size-limit regression tests."""

import base64

import pytest

from app.services.ocr import OCRService, render_pdf_pages_png, OCR_PROMPT
from app.services.extractor import FileExtractor
from app.services import validators
from app.routes.api import _truthy


def _make_scanned_pdf(tmp_path) -> bytes:
    """Render text -> image -> image-only PDF (no text layer)."""
    pymupdf = pytest.importorskip("pymupdf")
    src = pymupdf.open()
    p = src.new_page()
    p.insert_text((72, 72), "POLICE REPORT\n\nThe suspect was identified.\nDate 2026-12-01.", fontsize=14)
    pix = p.get_pixmap(dpi=200, alpha=False)
    scanned = pymupdf.open()
    sp = scanned.new_page(width=pix.width, height=pix.height)
    sp.insert_image(sp.rect, pixmap=pix)
    out = tmp_path / "scanned.pdf"
    scanned.save(str(out))
    return out.read_bytes()


# ----------------------------------------------------------------------
# render_pdf_pages_png
# ----------------------------------------------------------------------
class TestRenderPages:
    def test_renders_png_at_dpi(self, tmp_path):
        raw = _make_scanned_pdf(tmp_path)
        pages = list(render_pdf_pages_png(raw, dpi=200))
        assert len(pages) == 1
        page_no, png = pages[0]
        assert page_no == 1 and png[:8] == b'\x89PNG\r\n\x1a\n'
        assert len(png) > 1000  # reasonable quality

    def test_dpi_clamped(self, tmp_path):
        raw = _make_scanned_pdf(tmp_path)
        assert len(list(render_pdf_pages_png(raw, dpi=5))) == 1
        assert len(list(render_pdf_pages_png(raw, dpi=99999))) == 1


# ----------------------------------------------------------------------
# OCRService (vision model mocked)
# ----------------------------------------------------------------------
class TestOCRService:
    def test_ocr_prompt_exact(self):
        assert "ONLY the transcribed text" in OCR_PROMPT
        assert "Do NOT translate" in OCR_PROMPT

    def test_default_model(self):
        assert OCRService(base_url='http://x/v1').model == 'lfm3-vl-2b'

    def test_ocr_pdf_calls_vlm_per_page(self, tmp_path, monkeypatch):
        raw = _make_scanned_pdf(tmp_path)
        svc = OCRService(base_url='http://x/v1', model='lfm3-vl-2b')
        called = {}

        def fake_ocr(png):
            called['png'] = png
            return "POLICE REPORT\n\nThe suspect was identified."

        monkeypatch.setattr(svc, 'ocr_image_png', fake_ocr)
        out = svc.ocr_pdf(raw)
        assert "POLICE REPORT" in out
        assert called['png'][:8] == b'\x89PNG\r\n\x1a\n'


# ----------------------------------------------------------------------
# FileExtractor.ocr
# ----------------------------------------------------------------------
class TestExtractorOCR:
    def test_scanned_pdf_no_text_layer(self, tmp_path):
        raw = _make_scanned_pdf(tmp_path)
        pymupdf = pytest.importorskip("pymupdf")
        assert pymupdf.open(stream=raw, filetype='pdf')[0].get_text().strip() == ''
        # without OCR: no text extracted
        assert FileExtractor().extract('scanned.pdf', raw).replace('--- Page 1 ---', '').strip() == ''

    def test_ocr_flag_routes_to_vision(self, tmp_path, monkeypatch):
        raw = _make_scanned_pdf(tmp_path)
        monkeypatch.setattr(
            OCRService, 'ocr_pdf',
            lambda self, r: "POLICE REPORT\nThe suspect was identified.")
        out = FileExtractor().extract('scanned.pdf', raw, ocr=True, ocr_model='lfm3-vl-2b',
                                      llm_base_url='http://127.0.0.1:1234/v1')
        assert "POLICE REPORT" in out

    def test_ocr_only_for_pdf(self):
        # ocr=True on a txt must NOT use vision
        assert FileExtractor().extract('a.txt', b"hello world", ocr=True) == "hello world"


# ----------------------------------------------------------------------
# truthy toggle + size limit
# ----------------------------------------------------------------------
class TestToggleAndSize:
    @pytest.mark.parametrize("v", [True, 1, '1', 'true', 'yes', 'on', 'scanned'])
    def test_truthy(self, v):
        assert _truthy(v) is True

    @pytest.mark.parametrize("v", [False, 0, '', 'no', 'off', None, 'false'])
    def test_falsy(self, v):
        assert _truthy(v) is False

    def test_max_file_size_100mb(self):
        assert validators.MAX_FILE_SIZE_MB == 100
        assert validators.MAX_FILE_SIZE_MB * 1024 * 1024 == 100 * 1024 * 1024
        # 100MB ok, just over not
        validators.validate_file_size(b'x' * (100 * 1024 * 1024))
        with pytest.raises(validators.ValidationError):
            validators.validate_file_size(b'x' * (100 * 1024 * 1024 + 1))


class TestUploadLifecycle:
    def test_upload_then_delete_removes_from_volume(self, tmp_path, app):
        import io
        c = app.test_client()
        app.config['UPLOAD_FOLDER'] = tmp_path
        r = c.post('/api/uploads', data={'file': (io.BytesIO(b'hello world test file content'), 'sample.txt')},
                   content_type='multipart/form-data')
        assert r.status_code == 200 and r.json['success']
        fid = r.json['file_id']
        base = tmp_path / 'user_uploads' / fid
        assert base.exists()
        d = c.delete(f'/api/uploads/{fid}')
        assert d.status_code == 200 and d.json['success']
        assert not base.exists()

    def test_delete_rejects_bad_id(self, app):
        c = app.test_client()
        assert c.delete('/api/uploads/nope').status_code == 400
        assert c.delete('/api/uploads/../../etc').status_code in (400, 404)


class TestApiOCR:
    def test_api_translate_ocr_flag(self, tmp_path):
        pytest.importorskip("pymupdf")
        raw = _make_scanned_pdf(tmp_path)
        from unittest.mock import patch
        from app import create_app
        app = create_app('testing'); c = app.test_client()
        with patch.object(OCRService, 'ocr_pdf', return_value="POLICE REPORT"):
            with patch('app.services.translation_service.TranslationService._translate_full',
                       return_value='INFORME'):
                r = c.post('/api/translate', json={
                    'type': 'file', 'source_file': {'name': 'scanned.pdf', 'content': base64.b64encode(raw).decode()},
                    'source_lang': 'en', 'target_lang': 'es', 'ocr': True, 'ocr_model': 'lfm3-vl-2b',
                })
        assert r.status_code == 200, r.get_json()
        assert r.json['translation'] == 'INFORME'
