#!/usr/bin/env python3
"""
Translation Application Entry Point.

Usage:
    python run.py                                # default: 0.0.0.0:5000
    python run.py --host 127.0.0.1 --port 8080
    python run.py --env production
    python run.py --llm-base-url http://192.168.1.10:8080/v1 \\
                  --llm-model gemma4-27B-A4B \\
                  --llm-api-key sk-...
    python run.py --worker                       # start a Celery worker instead
"""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from app import create_app  # noqa: E402


_SAMPLING_ENV = {
    'temperature': 'TEMPERATURE', 'top_p': 'TOP_P', 'top_k': 'TOP_K',
    'min_p': 'MIN_P', 'repetition_penalty': 'REPETITION_PENALTY',
    'frequency_penalty': 'FREQUENCY_PENALTY', 'presence_penalty': 'PRESENCE_PENALTY',
    'max_tokens': 'LLM_MAX_TOKENS', 'seed': 'LLM_SEED',
}


def _apply_llm_overrides(args) -> dict:
    """Apply LLM overrides to the environment (picked up by config) and return them."""
    overrides = {}
    if args.llm_base_url:
        os.environ['LLM_BASE_URL'] = args.llm_base_url
        overrides['base_url'] = args.llm_base_url
    if args.llm_model:
        os.environ['LLM_MODEL'] = args.llm_model
        overrides['model'] = args.llm_model
    if args.llm_api_key:
        os.environ['LLM_API_KEY'] = args.llm_api_key
        overrides['api_key'] = args.llm_api_key
    for key, env_name in _SAMPLING_ENV.items():
        value = getattr(args, key, None)
        if value is not None:
            os.environ[env_name] = str(value)
            overrides[key] = value
    return overrides


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(description='Translation Application')
    parser.add_argument('--env', default=os.environ.get('FLASK_ENV', 'development'),
                        choices=['development', 'testing', 'production'],
                        help='Configuration environment')
    parser.add_argument('--host', default=None, help='Bind host (default: FLASK_HOST or 0.0.0.0)')
    parser.add_argument('--port', type=int, default=None, help='Bind port (default: FLASK_PORT or 5000)')
    parser.add_argument('--debug', action='store_true', help='Enable debug mode')
    parser.add_argument('--no-debug', action='store_true', help='Disable debug mode')
    parser.add_argument('--worker', action='store_true',
                        help='Start a Celery worker instead of the web server')
    parser.add_argument('--beat', action='store_true', help='Also start Celery beat (with --worker)')
    parser.add_argument('--concurrency', type=int, default=None,
                        help='Celery worker concurrency')
    # LLM endpoint overrides (user requirement)
    parser.add_argument('--llm-base-url', default=None,
                        help='OpenAI-compatible LLM base URL, e.g. http://127.0.0.1:1234/v1')
    parser.add_argument('--llm-model', default=None,
                        help='LLM model name, e.g. gemma4-27B-A4B')
    parser.add_argument('--llm-api-key', default=None,
                        help='Optional LLM API key')
    # Sampling overrides (predefined defaults; also editable in the UI)
    parser.add_argument('--temperature', type=float, default=None, help='Sampling temperature (default 0.25)')
    parser.add_argument('--top-p', type=float, default=None, help='top_p nucleus sampling (default 0.9)')
    parser.add_argument('--top-k', type=int, default=None, help='top_k sampling (default 40)')
    parser.add_argument('--min-p', type=float, default=None, help='min_p sampling (default 0.05)')
    parser.add_argument('--repetition-penalty', type=float, default=None,
                        help='repetition penalty (default 1.05)')
    parser.add_argument('--frequency-penalty', type=float, default=None, help='frequency penalty (default 0.0)')
    parser.add_argument('--presence-penalty', type=float, default=None, help='presence penalty (default 0.0)')
    parser.add_argument('--max-tokens', type=int, default=None, help='max output tokens (default 2048)')
    parser.add_argument('--seed', type=int, default=None, help='sampling seed')
    return parser.parse_args(argv)


def run_worker(args):
    """Start the Celery worker (and optional beat)."""
    import sys
    from celery_config import celery_app

    if args.llm_base_url:
        os.environ['LLM_BASE_URL'] = args.llm_base_url
    if args.llm_model:
        os.environ['LLM_MODEL'] = args.llm_model
    if args.llm_api_key:
        os.environ['LLM_API_KEY'] = args.llm_api_key
    for key, env_name in _SAMPLING_ENV.items():
        value = getattr(args, key, None)
        if value is not None:
            os.environ[env_name] = str(value)

    argv = ['celery', '-A', 'celery_config.celery_app',
            'worker', '-Q', 'text_translations,file_translations,document_processing',
            '--loglevel', 'INFO']
    if args.beat:
        argv.append('--beat')
    if args.concurrency:
        argv += ['--concurrency', str(args.concurrency)]

    sys.argv = argv
    from celery.bin.celery import main as celery_main
    sys.exit(celery_main())


def main():
    args = _parse_args()

    if args.worker:
        run_worker(args)
        return

    overrides = _apply_llm_overrides(args)

    app = create_app(args.env)

    # Inject LLM overrides into the service's client so runtime flags apply
    if overrides:
        from app.services.llm_client import get_llm_client
        from app.services.translation_service import get_translation_service
        get_llm_client(**overrides)
        get_translation_service(llm_client=get_llm_client())

    host = args.host or os.environ.get('FLASK_HOST', app.config.get('HOST', '0.0.0.0'))
    port = args.port or int(os.environ.get('FLASK_PORT', app.config.get('PORT', 5000)))
    debug = app.config.get('DEBUG', False)
    if args.debug:
        debug = True
    if args.no_debug:
        debug = False

    print(f"""
=================================================
  TRANSLATION SERVICE
  Environment : {args.env}
  Server      : http://{host}:{port}
  Debug       : {'Enabled' if debug else 'Disabled'}
  LLM         : {app.config['LLM_MODEL']} @ {app.config['LLM_BASE_URL']}
=================================================
""")

    app.run(host=host, port=port, debug=debug, threaded=True)


if __name__ == '__main__':
    main()
