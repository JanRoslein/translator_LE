"""
Tests for the consolidated web and API routes.

Translation calls and Celery submission are mocked so no network or
Redis connection is required.
"""

import base64
import json
from io import BytesIO

import pytest
from unittest.mock import MagicMock, patch

from app import create_app


@pytest.fixture
def app():
    app = create_app('testing')
    app.config['TESTING'] = True
    app.config['UPLOAD_FOLDER'] = '/tmp/test_uploads'
    return app


@pytest.fixture
def client(app):
    return app.test_client()


# ============================================
# Basic endpoints
# ============================================
class TestBasicEndpoints:
    def test_index_renders(self, client):
        resp = client.get('/')
        assert resp.status_code == 200
        assert b'<!DOCTYPE html>' in resp.data or b'<html' in resp.data.lower()

    def test_health(self, client):
        resp = client.get('/health')
        assert resp.status_code in (200, 503)
        assert resp.json['service'] == 'translation-app'

    def test_api_health(self, client):
        resp = client.get('/api/health')
        assert resp.status_code in (200, 503)

    def test_languages(self, client):
        resp = client.get('/api/languages')
        assert resp.status_code == 200
        codes = {lang['code'] for lang in resp.json['languages']}
        assert 'en' in codes and 'es' in codes

    def test_stats(self, client):
        resp = client.get('/api/stats')
        assert resp.status_code == 200
        assert resp.json['statistics']['supported_languages'] >= 2


# ============================================
# Sync fast-path /api/translate
# ============================================
class TestSyncTranslate:
    def test_text_success(self, client):
        with patch('app.services.translation_service.TranslationService.translate_text',
                   return_value='hola') as mock_translate:
            resp = client.post('/api/translate', json={
                'type': 'text',
                'source_text': 'hello',
                'source_lang': 'en',
                'target_lang': 'es',
            })
        assert resp.status_code == 200
        assert resp.json['success'] is True
        assert resp.json['translation'] == 'hola'
        mock_translate.assert_called_once()

    def test_requires_json_content_type(self, client):
        resp = client.post('/api/translate', data='type=text',
                           content_type='application/x-www-form-urlencoded')
        assert resp.status_code == 400
        assert 'content type' in resp.json['error'].lower()

    def test_missing_source_text(self, client):
        resp = client.post('/api/translate', json={
            'type': 'text', 'source_lang': 'en', 'target_lang': 'es',
        })
        assert resp.status_code == 400

    def test_unknown_language(self, client):
        resp = client.post('/api/translate', json={
            'type': 'text', 'source_text': 'hi', 'source_lang': 'en', 'target_lang': 'xx',
        })
        assert resp.status_code == 400
        assert 'language' in resp.json['error'].lower()

    def test_same_language(self, client):
        resp = client.post('/api/translate', json={
            'type': 'text', 'source_text': 'hi', 'source_lang': 'en', 'target_lang': 'en',
        })
        assert resp.status_code == 400

    def test_invalid_type(self, client):
        resp = client.post('/api/translate', json={
            'type': 'video', 'source_text': 'hi', 'source_lang': 'en', 'target_lang': 'es',
        })
        assert resp.status_code == 400

    def test_text_too_long(self, client):
        resp = client.post('/api/translate', json={
            'type': 'text', 'source_text': 'x' * 6000,
            'source_lang': 'en', 'target_lang': 'es',
        })
        assert resp.status_code == 400
        assert 'exceeds maximum' in resp.json['error']

    def test_file_success(self, client):
        content = base64.b64encode(b'hello world').decode('utf-8')
        with patch('app.services.translation_service.TranslationService.translate_file',
                   return_value='hola mundo'):
            resp = client.post('/api/translate', json={
                'type': 'file',
                'source_file': {'name': 'doc.txt', 'content': content},
                'source_lang': 'en',
                'target_lang': 'es',
            })
        assert resp.status_code == 200
        assert resp.json['translation'] == 'hola mundo'

    def test_file_unsupported_extension(self, client):
        resp = client.post('/api/translate', json={
            'type': 'file',
            'source_file': {'name': 'evil.exe', 'content': 'x'},
            'source_lang': 'en',
            'target_lang': 'es',
        })
        assert resp.status_code == 400


# ============================================
# Async submission + task endpoints
# ============================================
class TestAsyncEndpoints:
    def test_translate_text_submission(self, client):
        with patch('app_worker.tasks.translate_text_task') as mock_task:
            resp = client.post('/api/translate/text', json={
                'source_text': 'hello',
                'source_lang': 'en',
                'target_lang': 'es',
            })
        assert resp.status_code == 200
        assert resp.json['success'] is True
        assert resp.json['task_id']
        mock_task.apply_async.assert_called_once()
        kwargs = mock_task.apply_async.call_args.kwargs
        assert kwargs['task_id'] == resp.json['task_id']

    def test_translate_text_submission_validation(self, client):
        resp = client.post('/api/translate/text', json={
            'source_text': '', 'source_lang': 'en', 'target_lang': 'es',
        })
        assert resp.status_code == 400

    def test_docx_submission_requires_file(self, client):
        resp = client.post('/api/translate/docx')
        assert resp.status_code == 400

    def test_pdf_submission_rejects_wrong_extension(self, client):
        data = {'source_file': (BytesIO(b'x' * 10), 'doc.txt'),
                'source_lang': 'en', 'target_lang': 'es'}
        resp = client.post('/api/translate/pdf', data=data,
                           content_type='multipart/form-data')
        assert resp.status_code == 400
        assert 'PDF' in resp.json['error']

    def test_docx_submission(self, client):
        fake_file = (BytesIO(b'PK\x03\x04fake-content'), 'doc.docx')
        with patch('app_worker.tasks.process_document_task') as mock_task:
            resp = client.post(
                '/api/translate/docx',
                data={'source_file': fake_file, 'source_lang': 'en', 'target_lang': 'es'},
                content_type='multipart/form-data',
            )
        assert resp.status_code == 200
        assert resp.json['task_id']
        mock_task.apply_async.assert_called_once()

    def test_task_status_ready(self, client):
        fake_result = MagicMock()
        fake_result.ready.return_value = True
        fake_result.successful.return_value = True
        fake_result.get.return_value = {
            'translation': 'hola', 'source_lang': 'en', 'target_lang': 'es',
        }
        with patch('app.routes.api._async_result', return_value=fake_result):
            resp = client.get('/api/task/abc/status')
        assert resp.status_code == 200
        assert resp.json['status'] == 'completed'
        assert resp.json['translation'] == 'hola'

    def test_task_status_pending(self, client):
        fake_result = MagicMock()
        fake_result.ready.return_value = False
        fake_result.state = 'PENDING'
        with patch('app.routes.api._async_result', return_value=fake_result):
            resp = client.get('/api/task/abc/status')
        assert resp.status_code == 200
        assert resp.json['status'] == 'pending'

    def test_task_status_failed(self, client):
        fake_result = MagicMock()
        fake_result.ready.return_value = True
        fake_result.successful.return_value = False
        fake_result.get.return_value = 'boom'
        with patch('app.routes.api._async_result', return_value=fake_result):
            resp = client.get('/api/task/abc/status')
        assert resp.status_code == 200
        assert resp.json['status'] == 'failed'

    def test_task_download_not_ready(self, client):
        fake_result = MagicMock()
        fake_result.ready.return_value = False
        with patch('app.routes.api._async_result', return_value=fake_result):
            resp = client.get('/api/task/abc/download')
        assert resp.status_code == 400


# ============================================
# Security headers
# ============================================
class TestSecurityHeaders:
    def test_security_headers_present(self, client):
        resp = client.get('/api/languages')
        assert resp.headers.get('X-Content-Type-Options') == 'nosniff'
        assert resp.headers.get('X-Frame-Options') == 'DENY'
        assert 'Content-Security-Policy' in resp.headers
