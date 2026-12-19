"""
Web interface routes: index page, health, languages, statistics.
"""

import logging

from flask import Blueprint, jsonify, render_template, request, redirect, url_for, make_response, g

from config import Config
from app.services.translation_service import TranslationService
from app.security import secure_headers, log_security_event
from app import i18n

logger = logging.getLogger(__name__)

web_bp = Blueprint('web', __name__)


def _resolve_ui_lang() -> str:
    # query param overrides cookie (and sets cookie in response via after_request handler)
    lang = request.args.get('lang') or request.cookies.get('ui_lang')
    return i18n.normalize_ui_lang(lang)


@web_bp.before_app_request
def _set_ui_lang():
    g.ui_lang = _resolve_ui_lang()


@web_bp.app_context_processor
def _inject_i18n():
    lang = getattr(g, 'ui_lang', i18n.DEFAULT_UI_LANG)
    def _t(key):
        return i18n.t(key, lang)
    return {
        'ui_lang': lang,
        'ui_languages': i18n.UI_LANGUAGES,
        't': _t,
        'ui_strings': i18n.get_js_strings(lang),
    }


@web_bp.route('/set-language/<code>')
def set_language(code):
    """Set UI language cookie and redirect back."""
    lang = i18n.normalize_ui_lang(code)
    ref = request.referrer
    # Only redirect back to same host to avoid open redirect.
    target = url_for('web.index')
    if ref:
        # basic same-origin check
        from urllib.parse import urlparse
        r = urlparse(ref)
        if not r.netloc or r.netloc == request.host:
            target = ref.split('#')[0]
    resp = make_response(redirect(target))
    resp.set_cookie('ui_lang', lang, max_age=60*60*24*365, samesite='Lax')
    return resp


@web_bp.route('/')
@secure_headers
def index():
    """Render the main translation interface."""
    log_security_event('page_view', 'Index page accessed', method='GET', path='/')
    lang = getattr(g, 'ui_lang', i18n.DEFAULT_UI_LANG)
    try:
        from app.services.llm_client import get_llm_client
        llm_defaults = get_llm_client().describe()
        resp = make_response(render_template(
            'index.html',
            llm_defaults=llm_defaults,
            languages=dict(Config.SUPPORTED_LANGUAGES),
        ))
        # Persist lang from query param if provided
        if request.args.get('lang'):
            resp.set_cookie('ui_lang', lang, max_age=60*60*24*365, samesite='Lax')
        return resp
    except Exception as e:
        logger.error("Error rendering index: %s", e)
        return render_template('error.html', error_code=500,
                               error_message=i18n.t('error_load_page', lang)), 500


@web_bp.route('/health')
@web_bp.route('/api/health')
@secure_headers
def health_check():
    """Health check endpoint for monitoring."""
    redis_connected = False
    workers_available = 0
    try:
        from celery_config import get_celery_app
        celery_app = get_celery_app()
        with celery_app.connection() as conn:
            conn.ensure_connection(timeout=2)
            redis_connected = True
        try:
            workers = celery_app.control.inspect().active()
            workers_available = len(workers) if workers else 0
        except Exception:
            workers_available = 0
    except Exception as e:
        logger.warning("Health check could not reach Redis/Celery: %s", e)

    return jsonify({
        'status': 'healthy' if redis_connected else 'degraded',
        'service': 'translation-app',
        'redis_connected': redis_connected,
        'workers_available': workers_available,
        'llm_base_url': Config.LLM_BASE_URL,
        'llm_model': Config.LLM_MODEL,
    }), 200 if redis_connected else 503


@web_bp.route('/api/languages')
@secure_headers
def api_languages():
    """List supported languages."""
    try:
        service = TranslationService()
        return jsonify({
            'languages': [
                {'code': code, 'name': TranslationService.get_language_names().get(code, code)}
                for code in service.get_available_languages()
            ],
            'count': len(service.get_available_languages()),
        })
    except Exception as e:
        logger.error("Error getting languages: %s", e)
        return jsonify({'languages': [], 'count': 0, 'error': 'Nepodařilo se načíst jazyky'}), 500


@web_bp.route('/api/stats')
@secure_headers
def api_stats():
    """Translation service statistics."""
    from app.services.cache_manager import get_cache_manager
    try:
        stats = {
            'supported_languages': len(TranslationService.get_available_languages()),
            'max_text_length': Config.MAX_TEXT_LENGTH,
            'max_file_size_mb': Config.MAX_FILE_SIZE_MB,
            'cache': get_cache_manager().get_stats(),
        }
        return jsonify({'statistics': stats})
    except Exception as e:
        logger.error("Error getting stats: %s", e)
        return jsonify({'statistics': {}, 'error': 'Nepodařilo se načíst statistiky'}), 500
