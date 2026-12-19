"""
Central validation module - single source of truth for input validation.

Consolidates validation logic previously scattered across app_services
(input_sanitizer, translation_service) so every layer (routes, tasks,
services) validates consistently.
"""

import re

from config import Config

MAX_TEXT_LENGTH = Config.MAX_TEXT_LENGTH
MAX_FILE_SIZE_MB = Config.MAX_FILE_SIZE_MB
MAX_CONTENT_LENGTH = Config.MAX_CONTENT_LENGTH

SUPPORTED_LANGUAGES = Config.SUPPORTED_LANGUAGES
SUPPORTED_TRANSLATION_TYPES = ('text', 'docx', 'pdf', 'file')

ALLOWED_EXTENSIONS = {
    ext.strip().lstrip('.') for ext in
    (Config.ALLOWED_EXTENSIONS.split(',') if isinstance(Config.ALLOWED_EXTENSIONS, str)
     else Config.ALLOWED_EXTENSIONS)
}

MIME_TYPES = {
    'txt': 'text/plain',
    'md': 'text/markdown',
    'markdown': 'text/markdown',
    'pdf': 'application/pdf',
    'doc': 'application/msword',
    'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
}

# In practice server-side sniffing is more reliable than trusting the header.
# These allow non-standard server-side Content-Type headers too.
STRICT_MIME_TYPES = {
    'application/pdf',
    'application/msword',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'text/plain',
    'text/markdown',
    'application/octet-stream',
}


class ValidationError(ValueError):
    """Raised when user-provided input fails validation."""


def validate_language_code(language_code: str) -> str:
    """Validate and normalize a language code."""
    if not language_code or not isinstance(language_code, str):
        raise ValidationError("Language code is required")
    code = language_code.strip().lower()
    if code not in SUPPORTED_LANGUAGES:
        raise ValidationError(
            f"Unsupported language: {language_code}. "
            f"Supported: {', '.join(sorted(SUPPORTED_LANGUAGES))}"
        )
    return code


def validate_translation_type(translation_type: str) -> str:
    """Validate translation type against supported types."""
    if not translation_type:
        raise ValidationError("Translation type is required")
    value = translation_type.strip().lower()
    if value not in SUPPORTED_TRANSLATION_TYPES:
        raise ValidationError(
            f"Unsupported translation type: {translation_type}. "
            f"Supported: {', '.join(SUPPORTED_TRANSLATION_TYPES)}"
        )
    return value


def validate_character_count(text: str, max_length: int = None) -> str:
    """Validate that text length is within bounds and strip it."""
    if not text or not isinstance(text, str):
        raise ValidationError("Text to translate is required")
    text = text.strip()
    limit = max_length or MAX_TEXT_LENGTH
    if len(text) > limit:
        raise ValidationError(
            f"Text exceeds maximum length of {limit} characters "
            f"(got {len(text)}). Chunk your text or upload as a file."
        )
    return text


def validate_file_size(file_content: bytes, max_size_mb: int = None) -> None:
    """Validate file size is within configured limit."""
    limit_mb = max_size_mb or MAX_FILE_SIZE_MB
    size_mb = len(file_content) / (1024 * 1024)
    if size_mb > limit_mb:
        raise ValidationError(
            f"File exceeds maximum size of {limit_mb} MB (got {size_mb:.2f} MB)"
        )


def validate_file_name(filename: str) -> str:
    """Validate and sanitize a filename."""
    if not filename:
        raise ValidationError("Filename is required")
    clean = filename.strip()
    if len(clean) > 255:
        raise ValidationError("Filename is too long (max 255 characters)")
    if any(ch in clean for ch in ('\x00', '\r', '\n')):
        raise ValidationError("Filename contains invalid characters")
    return clean


def validate_file_type(filename: str) -> str:
    """Validate file extension is allowed; returns normalized extension."""
    from werkzeug.utils import secure_filename

    safe = secure_filename(filename)
    ext = safe.rsplit('.', 1)[-1].lower() if '.' in safe else ''
    if ext not in ALLOWED_EXTENSIONS:
        raise ValidationError(
            f"Unsupported file type '.{ext}'. "
            f"Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
        )
    return ext


def validate_mime_type(filename: str, content_type: str = None, file_content: bytes = None) -> None:
    """Validate the file's declared MIME type against its extension."""
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    expected = MIME_TYPES.get(ext)

    if expected and content_type:
        declared = (content_type or '').split(';')[0].strip().lower()
        if declared in STRICT_MIME_TYPES and declared not in ('application/octet-stream',):
            if declared != expected:
                raise ValidationError(
                    f"MIME type '{declared}' does not match file extension '{ext}' "
                    f"(expected '{expected}')"
                )


_SAFE_NAME_RE = re.compile(r'[^a-zA-Z0-9_-]')


def is_safe_filename(filename: str) -> bool:
    """Check a filename contains no path-traversal or shell metacharacters."""
    if not filename:
        return False
    base = filename.split('/')[-1].split('\\')[-1]
    if base != filename:
        return False
    return not _SAFE_NAME_RE.search(filename.replace('.', ''))


def get_max_text_length() -> int:
    return MAX_TEXT_LENGTH


def get_max_file_size() -> int:
    return MAX_FILE_SIZE_MB
