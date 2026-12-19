"""
Input sanitizer for user-provided content.

Consolidated from the previous `app_services/input_sanitizer.py`.
"""

import bleach
import re

# Tags allowed through sanitization (default: none - plain text output).
ALLOWED_TAGS: list[str] = []
ALLOWED_ATTRIBUTES: dict = {}
ALLOWED_PROTOCOLS: list[str] = ['http', 'https', 'mailto']

# https://www.owasp.org/index.php/Cross_Site_Scripting_Prevention_Cheat_Sheet
XSS_PATTERN = re.compile(r'<[^>]*>|javascript:|vbscript:|on\w+\s*=')

DANGEROUS_PATTERNS = [
    re.compile(r'<script', re.IGNORECASE),
    re.compile(r'javascript:', re.IGNORECASE),
    re.compile(r'vbscript:', re.IGNORECASE),
    re.compile(r'onerror\s*=', re.IGNORECASE),
    re.compile(r'onload\s*=', re.IGNORECASE),
    re.compile(r'data:text/html', re.IGNORECASE),
]


class InputSanitizer:
    """Sanitize and validate user-supplied text and content."""

    @staticmethod
    def sanitize(text: str) -> str:
        """Remove HTML/script tags and control characters from text."""
        if text is None:
            return ''
        text = str(text)
        # Remove control characters (except newline, tab, CR)
        text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)
        # Remove known dangerous patterns first
        for pattern in DANGEROUS_PATTERNS:
            text = pattern.sub('', text)
        # Strip HTML tags
        text = bleach.clean(
            text,
            tags=ALLOWED_TAGS,
            attributes=ALLOWED_ATTRIBUTES,
            protocols=ALLOWED_PROTOCOLS,
            strip=True,
        )
        return text.strip()

    @staticmethod
    def clean_language(language: str) -> str:
        """Normalize a language code to lowercase, letters-only."""
        if not language:
            return ''
        return re.sub(r'[^a-zA-Z]', '', language).strip().lower()

    @staticmethod
    def contains_dangerous_content(text: str) -> bool:
        """Heuristic check for XSS / injection attempts in input."""
        if not text:
            return False
        return bool(XSS_PATTERN.search(text))

    @staticmethod
    def is_valid_translation(text: str, min_length: int = 1) -> bool:
        """Return whether a translation result looks valid."""
        return bool(text) and len(text.strip()) >= min_length
