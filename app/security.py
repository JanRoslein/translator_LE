"""
Consolidated security module.

Absorbs the previous `app_security.py` (headers, middleware, session
settings, file-upload checks, rate limiting, security-event logging) and
the validation helpers that lived in `app_services/input_sanitizer.py` /
`app_services/translation_service.py`. App-level validation now delegates
to `app.services.validators` so there is a single source of truth.
"""

import os
import re
import json
import secrets
import logging
from datetime import datetime
from functools import wraps
from typing import Dict, Any
from secrets import token_urlsafe

from flask import request, jsonify, g, make_response

import bleach
from werkzeug.utils import secure_filename

from config import Config
from app.services import validators

security_logger = logging.getLogger('security')
security_logger.setLevel(logging.INFO)

MAX_FILENAME_LENGTH = 255


# ============================================
# Input sanitization
# ============================================
def sanitize_input(text: str, strip_html: bool = True) -> str:
    """Sanitize user input to prevent XSS attacks."""
    if not text:
        return text

    if strip_html:
        sanitized = bleach.clean(
            text,
            tags=[],
            attributes={},
            strip=True,
            strip_comments=True,
        )
    else:
        sanitized = bleach.clean(
            text,
            tags=['br', 'p', 'strong', 'em', 'ul', 'ol', 'li'],
            attributes={},
            strip=False,
        )

    dangerous_patterns = [
        r'javascript:',
        r'vbscript:',
        r'on\w+\s*=',
        r'<\s*script',
        r'<!--.*?-->',
    ]
    for pattern in dangerous_patterns:
        sanitized = re.sub(pattern, '', sanitized, flags=re.IGNORECASE)

    return sanitized.strip()


# ============================================
# Validation (delegates to app.services.validators)
# ============================================
def validate_language_code(code: str) -> bool:
    """Return True if the code is a supported ISO-639 language code."""
    try:
        validators.validate_language_code(code)
        return True
    except validators.ValidationError:
        return False


def validate_translation_type(value: str) -> bool:
    """Return True if the value is a supported translation type."""
    try:
        validators.validate_translation_type(value)
        return True
    except validators.ValidationError:
        return False


def validate_character_count(text: str, max_length: int = None) -> Dict[str, Any]:
    """Validate text character count, returning detailed feedback."""
    limit = max_length or validators.MAX_TEXT_LENGTH
    length = len(text or '')
    return {
        'valid': length <= limit,
        'length': length,
        'max_length': limit,
        'remaining': limit - length,
        'exceeded': length > limit,
    }


def validate_filename(filename: str) -> bool:
    """Check a filename is safe (no traversal, null bytes, within length)."""
    if not filename or not isinstance(filename, str):
        return False
    if len(filename) > MAX_FILENAME_LENGTH:
        return False
    if os.path.sep in filename or '\\' in filename:
        return False
    if '\x00' in filename:
        return False
    return bool(secure_filename(filename))


def validate_file_extension(filename: str) -> bool:
    """Check the file extension is in the allowed list."""
    try:
        validators.validate_file_type(filename)
        return True
    except validators.ValidationError:
        return False


def validate_file_size(file_size: int) -> bool:
    """Check a size in bytes is within the upload limit."""
    max_bytes = validators.MAX_FILE_SIZE_MB * 1024 * 1024
    return 0 < file_size <= max_bytes


# ============================================
# Security decorators
# ============================================
SECURITY_HEADERS = {
    'X-Content-Type-Options': 'nosniff',
    'X-Frame-Options': 'DENY',
    'X-XSS-Protection': '1; mode=block',
    'Referrer-Policy': 'strict-origin-when-cross-origin',
}


def build_csp(nonce: str) -> str:
    """Content-Security-Policy for the current request.

    script-src carries a per-request nonce so the theme-init inline script in
    base.html can run without weakening the policy to 'unsafe-inline'. All
    other scripts are same-origin.
    """
    return (
        f"default-src 'self'; "
        f"script-src 'self' 'nonce-{nonce}'; "
        "style-src 'self' 'unsafe-inline'; "
        "font-src 'self'; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "frame-ancestors 'none';"
    )


def secure_headers(f):
    """Decorator adding security headers to a response."""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        from flask import Response
        response = f(*args, **kwargs)
        if not isinstance(response, Response):
            response = make_response(response)
        for header, value in SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        if request.is_secure:
            response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
        return response

    return decorated_function


def rate_limit(max_requests: int = 100, window_seconds: int = 3600):
    """Simple in-memory rate limiting. Use Redis in production."""

    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            client_ip = request.remote_addr
            endpoint = request.path
            key = f"{client_ip}:{endpoint}"

            if not hasattr(g, 'rate_limit_data'):
                g.rate_limit_data = {}

            now = datetime.now()
            if key not in g.rate_limit_data:
                g.rate_limit_data[key] = {'count': 0, 'window_start': now}
            elif (now - g.rate_limit_data[key]['window_start']).total_seconds() > window_seconds:
                g.rate_limit_data[key] = {'count': 0, 'window_start': now}

            g.rate_limit_data[key]['count'] += 1
            if g.rate_limit_data[key]['count'] > max_requests:
                security_logger.warning("Rate limit exceeded for %s at %s", client_ip, endpoint)
                return jsonify({
                    'success': False,
                    'error': 'Too many requests. Please try again later.'
                }), 429

            return f(*args, **kwargs)

        return decorated_function

    return decorator


# ============================================
# File upload security
# ============================================
class FileUploadSecurity:
    """Security helpers for handling file uploads safely."""

    @staticmethod
    def is_safe_filename(filename: str) -> bool:
        return validate_filename(filename)

    @staticmethod
    def get_secure_filename(filename: str) -> str:
        """Generate a UUID-prefixed secure filename (prevents traversal/collisions)."""
        if not validate_filename(filename):
            raise ValueError("Invalid filename")
        ext = os.path.splitext(filename)[1].lower()
        return f"{secrets.token_hex(8)}{ext}"

    @staticmethod
    def validate_upload(file, max_size: int = None) -> Dict[str, Any]:
        """Validate an uploaded Flask file object."""
        result = {'valid': True, 'errors': [], 'warnings': []}
        if not file or not file.filename:
            return {'valid': False, 'errors': ['No file provided'], 'warnings': []}

        if not validate_filename(file.filename):
            result['valid'] = False
            result['errors'].append('Invalid filename')

        if not validate_file_extension(file.filename):
            result['valid'] = False
            result['errors'].append('File type not allowed')

        file.seek(0, 2)
        size = file.tell()
        file.seek(0)
        if not validate_file_size(size):
            result['valid'] = False
            result['errors'].append(f'File too large (max {validators.MAX_FILE_SIZE_MB}MB)')

        if '\x00' in file.filename:
            result['valid'] = False
            result['errors'].append('Invalid filename: null bytes detected')

        return result


# ============================================
# Audit / logging
# ============================================
def audit_request(req) -> Dict[str, Any]:
    """Create an audit-log entry for a request."""
    return {
        'timestamp': datetime.now().isoformat(),
        'method': req.method,
        'path': req.path,
        'query_string': req.query_string.decode('utf-8', errors='replace'),
        'remote_addr': req.remote_addr,
        'user_agent': req.user_agent.string,
        'content_type': req.content_type,
        'content_length': req.content_length,
    }


def log_security_event(event_type: str, message: str, **kwargs):
    """Log a security event with structured JSON logging."""
    from flask import has_request_context
    if has_request_context():
        path = request.path
        client_ip = request.remote_addr
    else:
        path = kwargs.pop('path', 'celery_task')
        client_ip = kwargs.pop('client_ip', 'async_worker')

    log_data = {
        'event_type': event_type,
        'message': message,
        'timestamp': datetime.now().isoformat(),
        'path': path,
        'client_ip': client_ip,
        **kwargs,
    }
    security_logger.info(json.dumps(log_data))


# ============================================
# Content type validation
# ============================================
ALLOWED_CONTENT_TYPES = {
    'application/json',
    'text/plain',
    'text/html',
    'text/css',
    'application/javascript',
    'multipart/form-data',
}


def validate_content_type(allowed_types: set = None) -> bool:
    """Validate request content type against an allowed set."""
    if allowed_types is None:
        allowed_types = ALLOWED_CONTENT_TYPES
    content_type = request.content_type
    if not content_type:
        return False
    main_type = content_type.split(';')[0].strip()
    return main_type in allowed_types


# ============================================
# Middleware
# ============================================
def init_security_middleware(app):
    """Initialize security middleware and headers on a Flask app."""
    @app.before_request
    def before_request_security():
        g.audit_log = audit_request(request)
        # Per-request CSP nonce (shared with templates via the csp_nonce
        # context processor in create_app).
        g.csp_nonce = token_urlsafe(16)

        # A bodyless DELETE (e.g. remove upload) carries no content-type;
        # only enforce content-type when a body is actually present.
        has_body = bool(request.content_length) or bool(request.content_type)
        needs_type = request.method in ('POST', 'PUT', 'PATCH') or \
            (request.method == 'DELETE' and has_body)
        if needs_type:
            if not validate_content_type():
                security_logger.warning(
                    "Invalid content type for %s request at %s",
                    request.method, request.path,
                )
                return jsonify({'success': False, 'error': 'Invalid content type'}), 400

    @app.after_request
    def add_security_headers(response):
        for header, value in SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        # CSP is built per-request so the nonce matches the rendered page.
        response.headers['Content-Security-Policy'] = build_csp(
            getattr(g, 'csp_nonce', token_urlsafe(16))
        )
        if request.is_secure:
            response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
        return response

    security_logger.info("Security middleware initialized")
