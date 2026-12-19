#!/usr/bin/env python3
"""
Test Runner Script for Translation Pro E2E Tests

Usage:
    python tests/e2e/run_tests.py                  # Run all tests
    python tests/e2e/run_tests.py --headed         # See browser
    python tests/e2e/run_tests.py --slow           # Run slow tests only
    python tests/e2e/run_tests.py -k "test_login"  # Run specific test
    python tests/e2e/run_tests.py --report         # Generate HTML report
    python tests/e2e/run_tests.py --parallel       # Run in parallel
"""

import subprocess
import sys
import argparse
import os
from pathlib import Path


def print_header(text):
    """Print a formatted header."""
    print("\n" + "=" * 80)
    print(f"  {text}")
    print("=" * 80 + "\n")


def print_footer(text):
    """Print a formatted footer."""
    print("\n" + "=" * 80)
    print(f"  {text}")
    print("=" * 80 + "\n")


def install_playwright_browsers():
    """Install Playwright browsers if not already installed."""
    print_header("Installing Playwright Browsers")
    
    try:
        result = subprocess.run(
            ["playwright", "install"],
            check=True,
            capture_output=False
        )
        print_footer("Playwright browsers installed successfully")
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Error installing Playwright browsers: {e}")
        return False
    except FileNotFoundError:
        print("❌ Playwright not installed. Run: pip install playwright")
        return False


def run_pytest(args=None, capture=True):
    """Run pytest with given arguments."""
    base_cmd = [
        sys.executable, "-m", "pytest",
        "tests/e2e",
        "-v",
        "--tb=short",
        "--color=yes"
    ]
    
    if args:
        base_cmd.extend(args)
    
    print(f"Running: {' '.join(base_cmd)}\n")
    
    try:
        result = subprocess.run(
            base_cmd,
            capture_output=capture,
            check=False
        )
        
        return result.returncode == 0
    
    except Exception as e:
        print(f"❌ Error running tests: {e}")
        return False


def generate_html_report():
    """Generate HTML test report."""
    print_header("Generating HTML Report")
    
    cmd = [
        sys.executable, "-m", "pytest",
        "tests/e2e",
        "--html=tests/e2e/test-report.html",
        "--self-contained-html",
        "-v"
    ]
    
    try:
        subprocess.run(cmd, check=True)
        print("✅ HTML report generated: tests/e2e/test-report.html")
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Error generating report: {e}")
        return False


def main():
    """Main test runner."""
    parser = argparse.ArgumentParser(description="Run Translation Pro E2E Tests")
    
    parser.add_argument(
        "--headed",
        action="store_true",
        help="Run tests with visible browser"
    )
    
    parser.add_argument(
        "--headed",
        action="store_true",
        help="Run tests with visible browser"
    )
    
    parser.add_argument(
        "--slow",
        action="store_true",
        help="Run slow tests only"
    )
    
    parser.add_argument(
        "--report",
        action="store_true",
        help="Generate HTML test report"
    )
    
    parser.add_argument(
        "--parallel",
        action="store_true",
        help="Run tests in parallel (4 workers)"
    )
    
    parser.add_argument(
        "--screenshot",
        choices=["on_failure", "always"],
        help="Take screenshots"
    )
    
    parser.add_argument(
        "--video",
        action="store_true",
        help="Record test videos"
    )
    
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Run in debug mode"
    )
    
    parser.add_argument(
        "test_filter",
        nargs="?",
        help="Filter tests by name or path"
    )
    
    args = parser.parse_args()
    
    # Print Python and pytest versions
    print_header("Translation Pro E2E Test Runner")
    print(f"Python: {sys.version}")
    
    try:
        import pytest
        print(f"Pytest: {pytest.__version__}")
    except ImportError:
        print("Pytest not installed. Run: pip install pytest")
        sys.exit(1)
    
    # Check if app is running
    print("\n📋 Pre-flight Checks:")
    
    # Check if pytest-playwright is installed
    try:
        import playwright
        print("✅ Playwright installed")
    except ImportError:
        print("❌ Playwright not installed. Run: pip install playwright")
        sys.exit(1)
    
    # Install browsers if needed
    browsers_installed = input("\n🌐 Install Playwright browsers? (y/N): ").strip().lower()
    if browsers_installed == 'y':
        if not install_playwright_browsers():
            sys.exit(1)
    
    # Ask for app URL
    app_url = input("\n🔗 Application URL (default: http://localhost:5000): ").strip()
    if not app_url:
        app_url = "http://localhost:5000"
    
    # Verify app is running
    import urllib.request
    try:
        urllib.request.urlopen(app_url, timeout=5)
        print(f"✅ Application running at {app_url}")
    except Exception as e:
        print(f"⚠️  Application may not be running at {app_url}")
        print("   You can still run tests if the app will be started separately.")
        continue_tests = input("Continue anyway? (y/N): ").strip().lower()
        if continue_tests != 'y':
            sys.exit(0)
    
    # Set environment variable
    os.environ["APP_URL"] = app_url
    
    # Build pytest arguments
    pytest_args = []
    
    if args.headed:
        pytest_args.extend(["--headed"])
        print("\n👁️  Running with visible browser")
    
    if args.slow:
        pytest_args.extend(["-m", "slow"])
        print("\n⏱️  Running slow tests only")
    
    if args.parallel:
        pytest_args.extend(["-n", "4"])
        print("\n⚡ Running tests in parallel (4 workers)")
    
    if args.screenshot == "on_failure":
        pytest_args.extend(["--screenshot=on_failure"])
        print("\n📸 Taking screenshots on test failure")
    elif args.screenshot == "always":
        pytest_args.extend(["--screenshot=always"])
        print("\n📸 Taking screenshots on every test")
    
    if args.video:
        pytest_args.extend(["--video=on"])
        print("\n🎥 Recording test videos")
    
    if args.report:
        print("\n📊 Generating HTML report...")
        generate_html_report()
    
    if args.debug:
        pytest_args.extend(["--capture=no"])
        print("\n🔍 Running in debug mode (no output capture)")
    
    if args.test_filter:
        pytest_args.extend(["-k", args.test_filter])
        print(f"\n🔍 Filtering tests: {args.test_filter}")
    
    # Run tests
    print_header("Running Tests")
    
    success = run_pytest(pytest_args)
    
    if success:
        print_footer("✅ All tests passed!")
        
        # Show artifacts location
        print("\n📁 Test Artifacts:")
        print("  - Screenshots: tests/e2e/screenshots/")
        print("  - Videos: tests/e2e/videos/")
        print("  - Reports: tests/e2e/test-report.html")
    else:
        print_footer("❌ Some tests failed")
        print("\n💡 Tips for debugging:")
        print("  - Run with --headed to see browser")
        print("  - Check screenshots in tests/e2e/screenshots/")
        print("  - View test report: tests/e2e/test-report.html")
        print("  - Run specific test: pytest tests/e2e/test_translation_app.py::TestName::test_name")
    
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()