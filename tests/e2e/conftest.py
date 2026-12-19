"""
Pytest Configuration and Shared Fixtures for E2E Tests
"""

import pytest
import os
import shutil
from pathlib import Path
from datetime import datetime


# ============================================================================
# Global Configuration
# ============================================================================

@pytest.fixture(scope="session")
def test_config():
    """Global test configuration."""
    return {
        "base_url": os.getenv("APP_URL", "http://localhost:5000"),
        "timeout": int(os.getenv("PLAYWRIGHT_DEFAULT_TIMEOUT", "30000")),
        "video_dir": "tests/e2e/videos",
        "screenshot_dir": "tests/e2e/screenshots",
    }


# ============================================================================
# Directory Setup
# ============================================================================

@pytest.fixture(scope="session", autouse=True)
def test_directories(test_config):
    """Create test directories if they don't exist."""
    video_dir = Path(test_config["video_dir"])
    screenshot_dir = Path(test_config["screenshot_dir"])
    
    video_dir.mkdir(parents=True, exist_ok=True)
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    
    # Cleanup old videos (optional)
    # for video in video_dir.glob("*.webm"):
    #     if video.stat().st_mtime < time.time() - 86400:  # Older than 24h
    #         video.unlink()
    
    yield
    
    # Cleanup (optional)
    # shutil.rmtree(screenshot_dir, ignore_errors=True)
    # video_dir.mkdir(parents=True, exist_ok=True)


# ============================================================================
# Test Helpers
# ============================================================================

@pytest.fixture
def timestamp():
    """Get current timestamp for naming artifacts."""
    return datetime.now().strftime("%Y%m%d_%H%M%S")


@pytest.fixture
def test_name(request):
    """Extract test name for logging/artifacts."""
    return f"{request.module.__name__}.{request.function.__name__}"


# ============================================================================
# Page Objects (Optional Pattern)
# ============================================================================

class TranslationAppPage:
    """Page Object for Translation Pro application."""
    
    def __init__(self, page):
        self.page = page
    
    def navigate(self):
        """Navigate to the app."""
        self.page.goto(os.getenv("APP_URL", "http://localhost:5000"))
    
    def enter_text(self, text):
        """Enter text in the input field."""
        self.page.locator("#sourceText").fill(text)
    
    def select_source_language(self, language):
        """Select source language."""
        self.page.locator("#sourceLang").select_option(language)
    
    def select_target_language(self, language):
        """Select target language."""
        self.page.locator("#targetLang").select_option(language)
    
    def click_translate(self):
        """Click the translate button."""
        self.page.locator("#translateBtn").click()
    
    def wait_for_loading(self):
        """Wait for loading overlay."""
        from playwright.sync_api import expect
        expect(self.page.locator("#loadingOverlay")).to_be_visible()
    
    def wait_for_completion(self):
        """Wait for translation to complete."""
        from playwright.sync_api import expect
        expect(self.page.locator("#loadingOverlay")).to_be_hidden()
    
    def copy_result(self):
        """Copy translation to clipboard."""
        self.page.locator("#copyBtn").click()
    
    def download_result(self):
        """Download translation."""
        return self.page.locator("#downloadBtn")
    
    def switch_to_file_tab(self):
        """Switch to file input tab."""
        self.page.locator("#fileInputTab").click()
    
    def upload_file(self, file_path):
        """Upload a file."""
        self.page.locator("#dropZone").set_input_files(file_path)
    
    def remove_file(self):
        """Remove uploaded file."""
        self.page.locator("#removeFile").click()
    
    def toggle_theme(self):
        """Toggle dark/light theme."""
        self.page.locator("#themeToggle").click()


@pytest.fixture
def app_page(page):
    """Create TranslationAppPage instance."""
    return TranslationAppPage(page)


# ============================================================================
# Custom Assertions
# ============================================================================

def expect_visible(page, selector, timeout=10000):
    """Custom assertion for element visibility."""
    from playwright.sync_api import expect
    expect(page.locator(selector)).to_be_visible(timeout=timeout)


def expect_hidden(page, selector, timeout=10000):
    """Custom assertion for element hidden state."""
    from playwright.sync_api import expect
    expect(page.locator(selector)).to_be_hidden(timeout=timeout)


def expect_text(page, selector, text, timeout=10000):
    """Custom assertion for element text content."""
    from playwright.sync_api import expect
    expect(page.locator(selector)).to_contain_text(text, timeout=timeout)


# ============================================================================
# Test Fixtures
# ============================================================================

@pytest.fixture
def sample_texts():
    """Sample texts for testing."""
    return {
        "greeting": "Hello, how are you?",
        "sentence": "The quick brown fox jumps over the lazy dog.",
        "paragraph": """Lorem ipsum dolor sit amet, consectetur adipiscing elit.
        Sed do eiusmod tempor incididunt ut labore et dolore magna aliqua.""",
        "long_text": "a" * 4000,  # Near limit
    }


@pytest.fixture
def sample_languages():
    """Sample language codes and names."""
    return {
        "en": "English",
        "es": "Spanish",
        "fr": "French",
        "de": "German",
        "it": "Italian",
        "pt": "Portuguese",
        "ru": "Russian",
        "zh": "Chinese",
        "ja": "Japanese",
        "ko": "Korean",
    }


@pytest.fixture
def test_files(tmp_path):
    """Create test files for upload testing."""
    files = {}
    
    # Create text file
    txt_file = tmp_path / "test.txt"
    txt_file.write_text("This is a test file for translation.")
    files["txt"] = str(txt_file)
    
    # Create markdown file
    md_file = tmp_path / "test.md"
    md_file.write_text("# Test Document\n\nThis is a markdown file.")
    files["md"] = str(md_file)
    
    # Create docx file (fake - just for testing upload)
    docx_file = tmp_path / "test.docx"
    docx_file.write_text("This is a fake DOCX file.")
    files["docx"] = str(docx_file)
    
    return files


# ============================================================================
# Hooks
# ============================================================================

def pytest_runtest_logreport(report):
    """Log test results."""
    if report.when == "call" and report.failed:
        print(f"\n❌ Test failed: {report.nodeid}")


def pytest_configure(config):
    """Configure custom markers."""
    config.addinivalue_line(
        "markers", "slow: marks tests as slow (deselect with '-m \"not slow\"')"
    )
    config.addinivalue_line(
        "markers", "regression: marks tests as regression tests"
    )
    config.addinivalue_line(
        "markers", "integration: marks tests as integration tests"
    )


# ============================================================================
# Fixtures for Specific Tests
# ============================================================================

@pytest.fixture
def empty_file(tmp_path):
    """Create an empty file."""
    file = tmp_path / "empty.txt"
    file.write_text("")
    return str(file)


@pytest.fixture
def large_file(tmp_path):
    """Create a large file (near limit)."""
    file = tmp_path / "large.txt"
    # Create file with ~9MB content (just under 10MB limit)
    content = "a" * (9 * 1024 * 1024)
    file.write_text(content)
    return str(file)


@pytest.fixture
def invalid_file(tmp_path):
    """Create an invalid file (executable)."""
    file = tmp_path / "invalid.exe"
    file.write_text("#!/bin/bash\necho 'invalid'")
    return str(file)


# ============================================================================
# Teardown Hooks
# ============================================================================

@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Capture screenshots on test failure."""
    # Execute all other hooks to obtain the report
    outcome = yield
    report = outcome.get_result()
    
    # Get page from test arguments
    if hasattr(item, "callspec"):
        for arg_name, arg_value in item.callspec.params.items():
            if arg_name == "page" and report.failed:
                page = arg_value
                # Take screenshot on failure
                try:
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    screenshot_path = f"tests/e2e/screenshots/{item.name}_{timestamp}.png"
                    page.screenshot(path=screenshot_path)
                    print(f"\n📸 Screenshot saved: {screenshot_path}")
                except Exception as e:
                    print(f"\n⚠️  Failed to take screenshot: {e}")