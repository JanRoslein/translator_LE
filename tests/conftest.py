"""Pytest configuration for form tests."""
import sys
from pathlib import Path

# Add the app directory to the path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from app import create_app

@pytest.fixture
def app():
    """Create test application."""
    app = create_app('testing')
    app.config['TESTING'] = True
    app.config['UPLOAD_FOLDER'] = '/tmp/test_uploads'
    return app

@pytest.fixture
def client(app):
    """Create test client."""
    return app.test_client()
