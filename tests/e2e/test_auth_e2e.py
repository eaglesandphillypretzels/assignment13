import pytest
from playwright.sync_api import Page, expect
import requests


@pytest.fixture(scope="session")
def server_url(fastapi_server):
    """Start the app via the fastapi_server fixture in conftest.py and return its URL."""
    return fastapi_server.rstrip("/")


@pytest.mark.e2e
def test_register_positive_ui(page: Page, server_url: str):
    page.goto(f"{server_url}/register")
    
    page.fill("#username", "e2e_success_user")
    page.fill("#email", "e2e_success@example.com")
    page.fill("#first_name", "E2E")
    page.fill("#last_name", "Success")
    page.fill("#password", "SecurePass123!")
    page.fill("#confirm_password", "SecurePass123!")
    
    page.click("button[type='submit']")
    
    expect(page.locator("#successAlert")).to_be_visible()
    expect(page.locator("#successMessage")).to_contain_text("Registration successful")


@pytest.mark.e2e
def test_register_negative_short_password(page: Page, server_url: str):
    page.goto(f"{server_url}/register")
    
    page.fill("#username", "baduser")
    page.fill("#email", "bad@example.com")
    page.fill("#first_name", "Bad")
    page.fill("#last_name", "User")
    page.fill("#password", "short")
    page.fill("#confirm_password", "short")
    
    page.click("button[type='submit']")
    
    expect(page.locator("#errorAlert")).to_be_visible()
    expect(page.locator("#errorMessage")).to_contain_text("Password must be at least 8 characters")


@pytest.mark.e2e
def test_login_positive_and_token_storage(page: Page, server_url: str):
    # Pre-requisite: Ensure user exists via API
    user_data = {
        "username": "e2e_login_user",
        "email": "e2e_login@example.com",
        "first_name": "E2E",
        "last_name": "Login",
        "password": "SecurePass123!",
        "confirm_password": "SecurePass123!"
    }
    # Ignore if already exists (400 Bad Request is fine here)
    requests.post(f"{server_url}/auth/register", json=user_data)
    
    page.goto(f"{server_url}/login")
    page.fill("#username", "e2e_login_user")
    page.fill("#password", "SecurePass123!")
    page.click("button[type='submit']")
    
    expect(page.locator("#successAlert")).to_be_visible()
    
    stored_token = page.evaluate("() => localStorage.getItem('access_token')")
    assert stored_token is not None and len(stored_token) > 50, "JWT was not stored in localStorage"


@pytest.mark.e2e
def test_login_negative_wrong_password(page: Page, server_url: str):
    page.goto(f"{server_url}/login")
    
    page.fill("#username", "nonexistent_user_xyz")
    page.fill("#password", "WrongPassword123!")
    page.click("button[type='submit']")
    
    expect(page.locator("#errorAlert")).to_be_visible()
    expect(page.locator("#errorMessage")).to_contain_text("Invalid username or password")

@pytest.mark.e2e
def test_forgot_password_flow(page: Page, server_url: str):
    """Test the forgot password flow displays success message."""
    page.goto(f"{server_url}/login")
    
    # Click the forgot password link
    page.click("a[href='/forgot-password']")
    
    # Verify we're on the forgot password page
    expect(page.locator("h2")).to_contain_text("Reset Password")
    
    # Enter email and submit
    page.fill("#email", "test@example.com")
    page.click("button[type='submit']")
    
    # Verify success message appears
    expect(page.locator("#successAlert")).to_be_visible()
    expect(page.locator("#successMessage")).to_contain_text("password reset link has been sent")