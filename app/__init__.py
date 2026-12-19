"""
Flask application factory for the consolidated Translation App.

Builds the Flask app, applies configuration, initializes security
middleware + CSRF, registers the web and API blueprints and installs
error handlers.
"""

import os
import logging
from pathlib import Path
from secrets import token_urlsafe

from flask import Flask, g, jsonify, render_template, request
from flask_wtf.csrf import CSRFProtect

from config import Config, config as config_map
from app.security import init_security_middleware, log_security_event

csrf = CSRFProtect()

logger = logging.getLogger(__name__)


def create_app(config_name: str = None) -> Flask:
    """Application factory.

    Args:
        config_name: 'development', 'testing', 'production' or None to use
            the FLASK_ENV environment variable (default: development).
    """
    if config_name is None:
        config_name = os.environ.get('FLASK_ENV', 'default')
    if config_name not in config_map:
        raise ValueError(f"Unknown config: {config_name}")

    app = Flask(__name__)
    app.config.from_object(config_map[config_name])

    config_map[config_name].init_app(app)

    # Security middleware (headers, content-type checks, audit logging)
    init_security_middleware(app)

    # Expose the per-request CSP nonce to templates (used by the inline
    # theme-init script in base.html; the middleware sets g.csp_nonce).
    @app.context_processor
    def inject_csp_nonce():
        def csp_nonce():
            return getattr(g, 'csp_nonce', None) or token_urlsafe(16)
        return {'csp_nonce': csp_nonce}

    # Blueprints
    from app.routes.web import web_bp
    from app.routes.api import api_bp
    app.register_blueprint(web_bp)
    app.register_blueprint(api_bp, url_prefix='/api')

    # CSRF protection (respects WTF_CSRF_ENABLED, disabled in tests).
    # The JSON API is exempt: it is stateless and uses no session/CSRF token.
    if app.config.get('WTF_CSRF_ENABLED', True):
        csrf.init_app(app)
        csrf.exempt(api_bp)

    # Create necessary directories
    Path(app.config['UPLOAD_FOLDER']).mkdir(parents=True, exist_ok=True)
    Path(app.config['LOG_FOLDER']).mkdir(parents=True, exist_ok=True)

    # Production logging
    if not app.debug and not app.testing:
        setup_logging(app)

    # Error handlers
    _register_error_handlers(app)

    app.logger.info('Translation application created (config=%s)', config_name)
    return app


def setup_logging(app):
    """Configure production file logging."""
    log_dir = Path(app.config['LOG_FOLDER'])
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / 'app.log'
    if not app.logger.handlers:
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(logging.INFO)
        file_handler.setFormatter(logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        ))
        app.logger.addHandler(file_handler)


def _register_error_handlers(app):
    @app.errorhandler(400)
    def bad_request(error):
        return jsonify({'success': False, 'error': 'Neplatný požadavek'}), 400

    @app.errorhandler(404)
    def not_found(error):
        if request.path.startswith('/api/'):
            return jsonify({'success': False, 'error': 'Nenalezeno'}), 404
        log_security_event('not_found', '404 - page not found', path=request.path)
        return render_template('error.html', error_code=404,
                               error_message='Stránka nebyla nalezena'), 404

    @app.errorhandler(405)
    def method_not_allowed(error):
        return jsonify({'success': False, 'error': 'Metoda není povolena'}), 405

    @app.errorhandler(413)
    def request_entity_too_large(error):
        log_security_event('file_size_error', 'Upload exceeded size limit')
        return jsonify({
            'success': False,
            'error': f'Soubor překračuje povolený limit. Maximální povolená velikost: {Config.MAX_FILE_SIZE_MB} MB'
        }), 413

    @app.errorhandler(500)
    def internal_error(error):
        logger.error('Internal server error: %s', error, exc_info=True)
        return jsonify({'success': False, 'error': 'Chyba serveru'}), 500


# Convenience module-level app for `flask run` / gunicorn
app = None


def get_app() -> Flask:
    global app
    if app is None:
        app = create_app()
    return app
