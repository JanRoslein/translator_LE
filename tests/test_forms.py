"""
Tests for Translation Forms.
"""

import pytest
from werkzeug.datastructures import MultiDict


class _FakeFile:
    """Minimal file-like object used to exercise file upload validation."""

    def __init__(self, filename='test.pdf', size=100):
        self.filename = filename
        self._size = size
        self._pos = 0

    def seek(self, pos, whence=0):
        if whence == 2:
            self._pos = self._size
        else:
            self._pos = pos

    def tell(self):
        return self._pos

    def read(self, *args):
        return b'x' * self._size


class TestTranslationForm:
    """Tests for TranslationForm."""

    @pytest.fixture
    def app(self):
        """Create test application."""
        from app import create_app
        app = create_app('testing')
        app.config['TESTING'] = True
        app.config['UPLOAD_FOLDER'] = '/tmp/test_uploads'
        return app

    def _make_form(self, app, formdata):
        with app.app_context():
            from app.forms import TranslationForm
            return TranslationForm(formdata=formdata)

    def test_form_with_text_only(self, app):
        form = self._make_form(app, MultiDict([
            ('text_input', 'Hello world'),
            ('source_language', 'en'),
            ('target_language', 'es'),
        ]))
        assert form.validate() is True
        assert 'file_input' not in form.errors

    def test_form_with_file_only(self, app):
        form = self._make_form(app, MultiDict([
            ('file_input', _FakeFile('test.pdf')),
            ('source_language', 'en'),
            ('target_language', 'es'),
        ]))
        assert form.validate() is True

    def test_form_with_both_inputs(self, app):
        form = self._make_form(app, MultiDict([
            ('text_input', 'Hello world'),
            ('file_input', _FakeFile('test.pdf')),
            ('source_language', 'en'),
            ('target_language', 'es'),
        ]))
        assert form.validate() is True

    def test_form_with_no_inputs(self, app):
        form = self._make_form(app, MultiDict([
            ('source_language', 'en'),
            ('target_language', 'es'),
        ]))
        assert form.validate() is False
        assert len(form.errors) > 0

    def test_form_text_length_validation(self, app):
        large_text = 'x' * 500001  # Exceeds 500k limit
        form = self._make_form(app, MultiDict([
            ('text_input', large_text),
            ('source_language', 'en'),
            ('target_language', 'es'),
        ]))
        assert form.validate() is False
        assert 'text_input' in form.errors

    def test_form_empty_text_with_file(self, app):
        form = self._make_form(app, MultiDict([
            ('text_input', ''),
            ('file_input', _FakeFile('test.pdf')),
            ('source_language', 'en'),
            ('target_language', 'es'),
        ]))
        assert form.validate() is True

    def test_form_language_selection(self, app):
        form = self._make_form(app, MultiDict([
            ('text_input', 'Test'),
            ('source_language', 'auto'),
            ('target_language', 'en'),
        ]))
        assert form.validate() is True

    def test_form_get_text_data_with_text(self, app):
        form = self._make_form(app, MultiDict([
            ('text_input', 'Hello world'),
            ('source_language', 'en'),
            ('target_language', 'es'),
        ]))
        form.validate()
        text, source = form.get_text_data()
        assert text == 'Hello world'
        assert source == 'text'

    def test_form_get_text_data_with_file(self, app):
        fake = _FakeFile()
        form = self._make_form(app, MultiDict([
            ('file_input', fake),
            ('source_language', 'en'),
            ('target_language', 'es'),
        ]))
        form.validate()
        text, source = form.get_text_data()
        assert text is fake
        assert source == 'file'
