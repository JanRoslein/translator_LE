# End-to-End Test Suite for Translation Pro

Comprehensive browser automation tests for the Translation Pro application using Playwright.

## 📋 Overview

This test suite validates all major functionality of the Translation Pro app through real browser interactions:

- **UI Loading & Rendering**: Verifies page loads correctly
- **Theme Toggle**: Tests dark/light mode switching
- **Text Input**: Validates text entry, character limits, and validation
- **File Upload**: Tests file selection, preview, and removal
- **Language Selection**: Verifies dropdown functionality and language swapping
- **Translation Flow**: Tests complete translation workflows
- **Output Actions**: Validates copy and download functionality
- **Error Handling**: Tests error states and retry functionality
- **Responsive Design**: Checks mobile, tablet, and desktop layouts
- **Accessibility**: Validates keyboard navigation and ARIA labels
- **Logo Placeholders**: Tests hover effects and animations

## 🚀 Quick Start

### 1. Install Dependencies

```bash
# Install pytest and playwright
pip install pytest playwright pytest-xdist pytest-timeout

# Install Playwright browsers
playwright install
```

### 2. Start the Application

```bash
# Start the Flask app in one terminal
cd translation_app
python app.py
```

### 3. Run Tests

```bash
# Run all tests (headless mode)
pytest tests/e2e/test_translation_app.py -v

# Run with visible browser
pytest tests/e2e/test_translation_app.py -v --headed

# Run specific test
pytest tests/e2e/test_translation_app.py::TestUILoading::test_page_loads -v

# Run tests in parallel
pytest tests/e2e/test_translation_app.py -v -n 4

# Run with screenshots on failure
pytest tests/e2e/test_translation_app.py -v --screenshot=on_failure

# Run with video recording
pytest tests/e2e/test_translation_app.py -v --video=on

# Run specific test file
pytest tests/e2e/test_translation_app.py -v

# Generate HTML report
pytest tests/e2e/test_translation_app.py -v --html=report.html --self-contained-html
```

## 📁 Project Structure

```
translation_app/
├── tests/
│   └── e2e/
│       ├── test_translation_app.py      # Main test suite
│       ├── pytest.ini                   # Pytest configuration
│       ├── requirements.txt             # Test dependencies
│       ├── run_tests.py                 # Test runner script
│       ├── README.md                    # This file
│       ├── conftest.py                  # Pytest fixtures (optional)
│       │
│       ├── screenshots/                 # Test screenshots
│       │   └── (auto-generated)
│       │
│       └── videos/                      # Test recordings
│           └── (auto-generated)
```

## 🎯 Test Categories

### 1. UI Loading Tests
- `TestUILoading` - Page load, header, footer, main content

### 2. Theme Toggle Tests
- `TestThemeToggle` - Light/dark mode switching, persistence

### 3. Text Input Tests
- `TestTextInputTab` - Text entry, character counter, language selectors

### 4. File Input Tests
- `TestFileInputTab` - File upload, drop zone, file preview, remove file

### 5. Language Selection Tests
- `TestLanguageSelection` - Dropdown options, swap functionality

### 6. Translation Submission Tests
- `TestTranslationSubmission` - Translate button, loading states, validation

### 7. Output Actions Tests
- `TestOutputActions` - Copy to clipboard, download

### 8. Error Handling Tests
- `TestErrorHandling` - Error states, network errors, retry

### 9. Toast Notification Tests
- `TestToastNotifications` - Toast display and auto-dismiss

### 10. Responsive Design Tests
- `TestResponsiveDesign` - Mobile, tablet, desktop layouts

### 11. Accessibility Tests
- `TestAccessibility` - ARIA labels, keyboard navigation, focus states

### 12. Logo Tests
- `TestLogoPlaceholders` - Logo visibility, hover effects, glow animations

### 13. Integration Tests
- `TestIntegration` - Complete workflows, multi-language support

### 14. Performance Tests
- `TestPerformance` - Page load time, interaction response time

## 🛠️ Test Runner Script

Use the automated test runner for easy execution:

```bash
# Basic usage
python tests/e2e/run_tests.py

# Run with visible browser
python tests/e2e/run_tests.py --headed

# Generate HTML report
python tests/e2e/run_tests.py --report

# Run in parallel
python tests/e2e/run_tests.py --parallel

# Run with screenshots
python tests/e2e/run_tests.py --screenshot=on_failure

# Run with video recording
python tests/e2e/run_tests.py --video

# Run specific test
python tests/e2e/run_tests.py "test_page_loads"

# Interactive mode (prompts for app URL, browser installation)
python tests/e2e/run_tests.py
```

## ⚙️ Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `APP_URL` | `http://localhost:5000` | Application URL to test |
| `PLAYWRIGHT_BROWSERS_PATH` | System default | Path to Playwright browsers |

### Pytest Configuration

See `tests/e2e/pytest.ini` for pytest settings including:
- Test paths
- Output formatting
- Parallel execution options
- Timeout settings

### Playwright Configuration

Create `playwright.config.py` for custom Playwright settings:

```python
from playwright.sync_api import Playwright

def test_config(playwright: Playwright):
    browser_type = playwright.chromium
    browser = browser_type.launch(headless=True)
    context = browser.new_context(
        viewport={"width": 1920, "height": 1080}
    )
    yield context
    browser.close()
```

## 🎬 Video Recording

Record test runs for debugging:

```bash
# Record all tests
pytest tests/e2e/test_translation_app.py -v --video=on

# Record only on failure
pytest tests/e2e/test_translation_app.py -v --video=on-failure
```

Videos are saved to `tests/e2e/videos/`.

## 📸 Screenshots

Capture screenshots automatically:

```bash
# Screenshot on failure
pytest tests/e2e/test_translation_app.py -v --screenshot=on-failure

# Screenshot on every step
pytest tests/e2e/test_translation_app.py -v --screenshot=on

# Custom screenshot function (in test)
def test_example(page):
    page.locator("button").click()
    page.screenshot(path="tests/e2e/screenshots/custom.png")
```

Screenshots are saved to `tests/e2e/screenshots/`.

## 🔍 Debugging Tests

### Run with Visible Browser

```bash
pytest tests/e2e/test_translation_app.py -v --headed
```

### Enable Tracing

Tracing provides a complete timeline of test execution:

```bash
pytest tests/e2e/test_translation_app.py -v --trace=on
```

View trace in Playwright Codegen or with:

```bash
playwright show-trace trace.zip
```

### Console Logs

Capture browser console logs:

```python
def test_with_console(page):
    page.on("console", lambda msg: print(f"Console: {msg.text}"))
    # Your test code here
```

### Network Interception

Mock API responses:

```python
def test_with_mock_api(page):
    page.route("**/api/translate", lambda route: route.fulfill({
        "status": 200,
        "contentType": "application/json",
        "body": '{"success": true, "translation": "Mock translation"}'
    }))
    
    page.locator("#translateBtn").click()
    # Continue with test
```

## 📊 Running Tests

### Single Test

```bash
pytest tests/e2e/test_translation_app.py::TestUILoading::test_page_loads -v
```

### Test Class

```bash
pytest tests/e2e/test_translation_app.py::TestThemeToggle -v
```

### Test File

```bash
pytest tests/e2e/test_translation_app.py -v
```

### Parallel Execution

```bash
pytest tests/e2e/test_translation_app.py -v -n 4
```

### With Coverage

```bash
pytest tests/e2e/test_translation_app.py -v --cov=app --cov-report=html
```

### Timeout Tests

```bash
pytest tests/e2e/test_translation_app.py -v --timeout=30
```

## 🌐 Continuous Integration

### GitHub Actions Example

```yaml
name: E2E Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    
    steps:
    - uses: actions/checkout@v3
    
    - name: Set up Python
      uses: actions/setup-python@v4
      with:
        python-version: '3.10'
    
    - name: Install dependencies
      run: |
        pip install -r requirements.txt
        pip install -r tests/e2e/requirements.txt
        playwright install
    
    - name: Start application
      run: |
        python app.py &
        sleep 5
    
    - name: Run tests
      run: |
        pytest tests/e2e/test_translation_app.py -v --html=report.html
    
    - name: Upload test report
      uses: actions/upload-artifact@v3
      with:
        name: test-report
        path: report.html
```

### GitLab CI Example

```yaml
e2e-tests:
  stage: test
  image: python:3.10-slim
  
  before_script:
    - pip install -r requirements.txt
    - pip install -r tests/e2e/requirements.txt
    - playwright install
    
  script:
    - python app.py &
    - sleep 5
    - pytest tests/e2e/test_translation_app.py -v
    
  artifacts:
    reports:
      html: test-report.html
```

## 📝 Writing New Tests

### Basic Test Structure

```python
def test_example(page):
    """Test a specific feature."""
    # Navigate to page
    page.goto("http://localhost:5000")
    
    # Verify element is visible
    expect(page.locator("h1")).to_be_visible()
    
    # Perform action
    page.locator("button").click()
    
    # Verify result
    expect(page.locator(".result")).to_contain_text("Success")
```

### Using Assertions

```python
from playwright.sync_api import expect

# Basic assertions
expect(element).to_be_visible()
expect(element).to_be_enabled()
expect(element).to_have_text("Expected text")
expect(element).to_have_value("Expected value")
expect(element).to_have_count(2)

# Advanced assertions
expect(element).to_contain_class("active")
expect(element).to_be_in_viewport()
expect(page).to_have_title("Page Title")
```

### Helper Functions

Create reusable test utilities:

```python
def wait_for_loading(page):
    """Wait for loading indicators."""
    expect(page.locator(".loading")).to_be_hidden()

def enter_translation(page, text, source_lang, target_lang):
    """Enter text and select languages."""
    page.locator("#sourceText").fill(text)
    page.locator("#sourceLang").select_option(source_lang)
    page.locator("#targetLang").select_option(target_lang)
```

## 🎨 Test Best Practices

### 1. Use Explicit Waits

```python
# ❌ Don't use time.sleep()
time.sleep(2)

# ✅ Use explicit waits
expect(page.locator(".result")).to_be_visible()
```

### 2. Use Stable Selectors

```python
# ✅ Good selectors
page.locator("#submitBtn")
page.locator('button[aria-label="Submit"]')
page.locator('text=Submit')

# ❌ Avoid fragile selectors
page.locator("div > div > div:nth-child(3) > button")
```

### 3. Keep Tests Independent

```python
# ✅ Each test should be standalone
def test_feature_a(page):
    page.goto("/feature-a")
    # Test A
    
def test_feature_b(page):
    page.goto("/feature-b")
    # Test B (doesn't depend on A)
```

### 4. Clean Up After Tests

```python
def test_with_cleanup(page, tmp_path):
    # Setup
    test_file = tmp_path / "test.txt"
    test_file.write_text("Test content")
    
    # Test
    page.locator("#fileInput").set_input_files(str(test_file))
    
    # Cleanup happens automatically (tmp_path is cleaned)
```

### 5. Handle Async Operations

```python
# Wait for async operation
with page.expect_response("**/api/translate") as response_info:
    page.locator("#submitBtn").click()
    
response = response_info.value
expect(response).to_be_ok()
```

## 🐛 Common Issues & Solutions

### Issue: Tests Fail Locally But Pass in CI

**Solution**: Check for environment differences. Ensure same Python version, dependencies, and browser versions.

### Issue: Slow Test Execution

**Solution**: 
- Run tests in parallel: `pytest -n 4`
- Skip slow tests: `pytest -m "not slow"`
- Use `--dist=loadfile` for better load balancing

### Issue: Random Test Failures (Flaky Tests)

**Solution**:
- Add explicit waits
- Use `--reruns 2` to retry failed tests
- Investigate timing issues and add better synchronization

### Issue: Browser Not Opening (Headed Mode)

**Solution**: Ensure display is available. For headless servers, use `--headed` with VNC or Xvfb.

### Issue: Element Not Found

**Solution**:
- Check if element is loaded
- Add wait: `expect(page.locator("selector")).to_be_visible()`
- Use `page.screenshot()` to debug

## 📚 Resources

- [Playwright Documentation](https://playwright.dev)
- [Pytest Documentation](https://docs.pytest.org)
- [Playwright for Python](https://playwright.dev/python/docs/intro)
- [Pytest Playwright](https://playwright.dev/python/docs/test-runners#pytest-playwright)

## 🤝 Contributing

1. Write tests for new features
2. Ensure all tests pass: `pytest tests/e2e/ -v`
3. Add tests to appropriate test class
4. Include helper functions for reusable logic
5. Update documentation if needed

## 📄 License

This test suite is part of the Translation Pro application and follows the same license.

---

**Built with ❤️ using Playwright and Pytest**