"""
Configuration module for the consolidated Translation Application.

Single source of truth for all settings. Values are loaded from environment
variables (and the .env file) with sensible defaults. The LLM endpoint, model
and optional API key can be overridden at runtime by the CLI (run.py) or by
container environment variables.

Key overrides for the LLM inference server:
    LLM_BASE_URL  (default http://127.0.0.1:1234/v1)
    LLM_MODEL     (default gemma4-27B-A4B)
    LLM_API_KEY   (optional, e.g. for OpenAI-compatible gateways)
"""

import os
import logging
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()


def _env_bool(name: str, default: bool = False) -> bool:
    """Parse an environment variable as a boolean."""
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in ('1', 'true', 'yes', 'on')


class Config:
    """Base configuration with all application settings."""

    # ============================================
    # Flask
    # ============================================
    SECRET_KEY = os.environ.get(
        'SECRET_KEY', 'dev-secret-key-change-in-production-DO-NOT-USE'
    )
    DEBUG = _env_bool('FLASK_DEBUG', False)
    ENV = os.environ.get('FLASK_ENV', 'development')
    HOST = os.environ.get('FLASK_HOST', '0.0.0.0')
    PORT = int(os.environ.get('FLASK_PORT', '5000'))

    # ============================================
    # Session / CSRF security
    # ============================================
    SESSION_COOKIE_SECURE = _env_bool('SESSION_COOKIE_SECURE', False)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    PERMANENT_SESSION_LIFETIME = int(os.environ.get('SESSION_LIFETIME', 86400))
    WTF_CSRF_ENABLED = _env_bool('WTF_CSRF_ENABLED', True)
    WTF_CSRF_TIME_LIMIT = int(os.environ.get('WTF_CSRF_TIME_LIMIT', 3600))

    # ============================================
    # LLM inference endpoint (OpenAI-compatible)
    # ============================================
    LLM_BASE_URL = os.environ.get('LLM_BASE_URL', 'http://127.0.0.1:1234/v1')
    LLM_MODEL = os.environ.get('LLM_MODEL', 'gemma4-27B-A4B')
    LLM_API_KEY = os.environ.get('LLM_API_KEY') or 'not-needed'
    # Sampling parameters (predefined defaults; all user-overridable per
    # request / in the UI). Local OpenAI-compatible servers accept extended
    # keys (top_k / min_p / repetition_penalty); see LLM_EXTENDED_SAMPLING.
    TEMPERATURE = float(os.environ.get('TEMPERATURE', '0.25'))
    TOP_P = float(os.environ.get('TOP_P', '0.9'))
    TOP_K = int(os.environ.get('TOP_K', '40'))
    MIN_P = float(os.environ.get('MIN_P', '0.05'))
    REPETITION_PENALTY = float(os.environ.get('REPETITION_PENALTY', '1.05'))
    FREQUENCY_PENALTY = float(os.environ.get('FREQUENCY_PENALTY', '0.0'))
    PRESENCE_PENALTY = float(os.environ.get('PRESENCE_PENALTY', '0.0'))
    LLM_SEED = (int(os.environ['LLM_SEED']) if os.environ.get('LLM_SEED', '').strip() else None)
    # comma-separated stop sequences
    LLM_STOP = ([s.strip() for s in os.environ.get('LLM_STOP', '').split(',') if s.strip()]
                or None)
    # Send non-OpenAI-standard sampling keys (top_k/min_p/repetition_penalty)
    # in extra_body. Disable for strict OpenAI endpoints.
    LLM_EXTENDED_SAMPLING = _env_bool('LLM_EXTENDED_SAMPLING', True)
    # OCR (scanned PDFs): separate vision model; provider reuses LLM base/key.
    OCR_MODEL = os.environ.get('OCR_MODEL', 'gemma4-27B-A4B')
    OCR_BASE_URL = os.environ.get('OCR_BASE_URL') or None  # default: LLM_BASE_URL
    OCR_API_KEY = os.environ.get('OCR_API_KEY') or None    # default: LLM_API_KEY
    OCR_DPI = int(os.environ.get('OCR_DPI', '200'))
    OCR_MAX_PAGES = (int(os.environ['OCR_MAX_PAGES'])
                     if os.environ.get('OCR_MAX_PAGES', '').strip() else None)
    LLM_TIMEOUT = float(os.environ.get('LLM_TIMEOUT', '1000'))
    LLM_MAX_TOKENS = int(os.environ.get('LLM_MAX_TOKENS', '32768'))
    LLM_MAX_RETRIES = int(os.environ.get('LLM_MAX_RETRIES', '3'))

    # ============================================
    # Translation settings
    # ============================================
    MAX_TEXT_LENGTH = int(os.environ.get('MAX_TEXT_LENGTH', '5000'))
    MAX_FILE_SIZE_MB = int(os.environ.get('MAX_FILE_SIZE_MB', '100'))
    MAX_CONTENT_LENGTH = MAX_FILE_SIZE_MB * 1024 * 1024
    CHUNK_TOKEN_LIMIT = int(os.environ.get('CHUNK_TOKEN_LIMIT', '4096'))
    WORDS_PER_TOKEN = float(os.environ.get('WORDS_PER_TOKEN', '0.75'))

    # ============================================
    # File upload settings
    # ============================================
    UPLOAD_FOLDER = Path(
        os.environ.get('UPLOAD_FOLDER', Path.home() / '.hermes' / 'translation_uploads')
    )
    # Resolve relative paths against the project root so worker/web processes
    # (and Flask's send_file, which joins relative paths with app.root_path)
    # always agree on where files live regardless of process CWD.
    if not UPLOAD_FOLDER.is_absolute():
        UPLOAD_FOLDER = (Path(__file__).resolve().parent / UPLOAD_FOLDER).resolve()
    ALLOWED_EXTENSIONS = {'txt', 'pdf', 'doc', 'docx', 'md', 'markdown'}
    ALLOWED_MIME_TYPES = {
        'text/plain': ['.txt', '.md', '.markdown'],
        'application/pdf': ['.pdf'],
        'application/msword': ['.doc'],
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
    }

    # ============================================
    # Redis / Celery
    # ============================================
    REDIS_URL = os.environ.get('REDIS_URL', 'redis://localhost:6379/0')
    CELERY_BROKER_URL = os.environ.get('CELERY_BROKER_URL', REDIS_URL)
    CELERY_RESULT_BACKEND = os.environ.get('CELERY_RESULT_BACKEND', REDIS_URL)
    CELERY_TASK_TIME_LIMIT = int(os.environ.get('CELERY_TASK_TIME_LIMIT', 1800))
    CELERY_TASK_SOFT_TIME_LIMIT = int(os.environ.get('CELERY_TASK_SOFT_TIME_LIMIT', 1500))
    CELERY_RESULT_EXPIRES = int(os.environ.get('CELERY_RESULT_EXPIRES', 3600))
    CELERY_TASK_MAX_RETRIES = int(os.environ.get('CELERY_TASK_MAX_RETRIES', 3))
    CELERY_WORKER_CONCURRENCY = int(os.environ.get('CELERY_WORKER_CONCURRENCY', 2))

    # ============================================
    # Logging
    # ============================================
    LOG_LEVEL = os.environ.get('LOG_LEVEL', 'INFO')
    LOG_FOLDER = Path(os.environ.get('LOG_FOLDER', 'logs'))
    if not LOG_FOLDER.is_absolute():
        LOG_FOLDER = (Path(__file__).resolve().parent / LOG_FOLDER).resolve()

    # Supported languages (ISO 639-1 code -> Czech display name).
    # Broad set of languages a typical modern LLM can translate. The same
    # table also feeds `_PROMPT_LANGUAGE_NAMES` in the LLM client.
    SUPPORTED_LANGUAGES = {
        'cs': 'Čeština',
        'en': 'Angličtina',
        'es': 'Španělština',
        'fr': 'Francouzština',
        'de': 'Němčina',
        'it': 'Italština',
        'pt': 'Portugalština',
        'ru': 'Ruština',
        'zh': 'Čínština',
        'ja': 'Japonština',
        'ko': 'Korejština',
        # --- expanded set ---
        'sk': 'Slovenština',
        'pl': 'Polština',
        'uk': 'Ukrajinština',
        'be': 'Běloruština',
        'bg': 'Bulharština',
        'sr': 'Srbština',
        'hr': 'Chorvatština',
        'bs': 'Bosenština',
        'sl': 'Slovinština',
        'mk': 'Makedonština',
        'ro': 'Rumunština',
        'mo': 'Moldavština',
        'hu': 'Maďarština',
        'el': 'Řečtina',
        'sq': 'Albánština',
        'nl': 'Holandština',
        'da': 'Dánština',
        'sv': 'Švédština',
        'no': 'Norština',
        'nb': 'Norština (bokmål)',
        'nn': 'Norština (nynorsk)',
        'fi': 'Finština',
        'et': 'Estonština',
        'lv': 'Lotyština',
        'lt': 'Litevština',
        'is': 'Islandština',
        'ga': 'Irština',
        'gd': 'Skotská gaelština',
        'cy': 'Velština',
        'mt': 'Maltština',
        'eu': 'Baskičtina',
        'ca': 'Katalánština',
        'gl': 'Galicijština',
        'oc': 'Okcitánština',
        'rm': 'Rétorománština',
        'lb': 'Lucemburština',
        'fy': 'Fríština',
        'af': 'Afrikánština',
        'hy': 'Arménština',
        'ka': 'Gruzínština',
        'az': 'Ázerbájdžánština',
        'kk': 'Kazaština',
        'ky': 'Kyrgyzština',
        'uz': 'Uzbečtina',
        'tk': 'Turkmenština',
        'tt': 'Tatarština',
        'ba': 'Baškirština',
        'mn': 'Mongolština',
        'tr': 'Turečtina',
        'fa': 'Perština',
        'ps': 'Paštština',
        'ku': 'Kurdština',
        'ckb': 'Kurdština (sorani)',
        'he': 'Hebrejština',
        'yi': 'Jidiš',
        'ar': 'Arabština',
        'hi': 'Hindština',
        'bn': 'Bengálština',
        'pa': 'Paňdžábština',
        'gu': 'Gudžarátština',
        'mr': 'Maráthština',
        'ta': 'Tamilština',
        'te': 'Telugština',
        'kn': 'Kannadština',
        'ml': 'Malajálamština',
        'or': 'Urijština',
        'as': 'Ásámština',
        'ne': 'Nepálština',
        'si': 'Sinhálština',
        'ur': 'Urdština',
        'sd': 'Sindhština',
        'th': 'Thajština',
        'lo': 'Laoština',
        'my': 'Barmština',
        'km': 'Khmerština',
        'vi': 'Vietnamština',
        'id': 'Indonéština',
        'ms': 'Malajština',
        'jv': 'Jávština',
        'su': 'Sundština',
        'tl': 'Tagalog',
        'sw': 'Svahilština',
        'am': 'Amharština',
        'ha': 'Hauština',
        'yo': 'Jorubština',
        'ig': 'Igboština',
        'zu': 'Zuluština',
        'xh': 'Xhoština',
        'st': 'Sotština',
        'sn': 'Šonština',
        'rw': 'Rwandština',
        'so': 'Somálština',
        'om': 'Oromština',
        'mg': 'Malgaština',
        'eo': 'Esperanto',
        'la': 'Latina',
    }

    @staticmethod
    def init_app(app):
        """Apply runtime configuration to the Flask app.

        `from_object` already copies every Config attribute (including
        WTF_CSRF_ENABLED, MAX_CONTENT_LENGTH, session settings) into
        app.config, so this only performs side effects (directories, logging).
        """
        Config.UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
        Config.LOG_FOLDER.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(
            level=getattr(logging, Config.LOG_LEVEL, logging.INFO),
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        )
        app.logger.setLevel(getattr(logging, Config.LOG_LEVEL, logging.INFO))


class DevelopmentConfig(Config):
    """Development configuration."""
    DEBUG = True
    ENV = 'development'
    SESSION_COOKIE_SECURE = False


class TestingConfig(Config):
    """Testing configuration."""
    TESTING = True
    DEBUG = True
    ENV = 'testing'
    SECRET_KEY = 'testing-secret-key-for-unit-tests-only'
    SESSION_COOKIE_SECURE = False
    WTF_CSRF_ENABLED = False
    UPLOAD_FOLDER = Path('test_uploads')
    LOG_FOLDER = Path('test_logs')


class ProductionConfig(Config):
    """Production configuration with stricter security."""
    DEBUG = False
    ENV = 'production'
    SESSION_COOKIE_SECURE = True
    SECRET_KEY = os.environ.get('SECRET_KEY', '')
    LOG_LEVEL = os.environ.get('LOG_LEVEL', 'WARNING')

    @staticmethod
    def init_app(app):
        super(ProductionConfig, ProductionConfig).init_app(app)
        if not app.config.get('SECRET_KEY'):
            raise ValueError('SECRET_KEY must be set in production')


config = {
    'development': DevelopmentConfig,
    'testing': TestingConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig,
}
