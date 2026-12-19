"""
WSGI entry point.

Production: gunicorn -w 4 -b 0.0.0.0:5000 wsgi:app
Dev:        python run.py  (or `flask --app wsgi run`)
"""

from app import get_app

app = get_app()
