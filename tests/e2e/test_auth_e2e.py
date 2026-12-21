import pytest
from playwright.sync_api import Page, expect
import requests

# Assuming you have a base_url fixture in conftest.py. 
# If not, you can temporarily hardcode: base_url = "http://localhost:8000"

@pytest.mark.e2e
def test_register_positive_ui(page: Page, base_url: str):
    """Positive: Register with valid data and confirm success message."""
    page.goto(f"{base_url}/register")
    
    # 1. Locate form fields and type valid data
    page.fill("#username", "e2e_success_user")
    page.fill("#email", "e2e_success@example.com")
    page.fill("#first_name", "E2E")
    page.fill("#last_name", "Success")
    page.fill("#password", "SecurePass123!")
    page.fill("#confirm_password", "SecurePass123!")
    
    # 2. Submit the form
    page.click("button[type='submit']")
    
    # 3. Check resulting UI state: Success alert should be visible
    expect(page.locator("#successAlert")).to_be_visible()
    expect(page.locator("#successMessage")).to_contain_text("Registration successful")


@pytest.mark.e2e
def test_register_negative_short_password(page: Page, base_url: str):
    """Negative: Register with short password -> front-end error, verify UI shows error."""
    page.goto(f"{base_url}/register")
    
    page.fill("#username", "baduser")
    page.fill("#email", "bad@example.com")
    page.fill("#first_name", "Bad")
    page.fill("#last_name", "User")
    page.fill("#password", "short")  # Fails client-side validation (< 8 chars)
    page.fill("#confirm_password", "short")
    
    page.click("button[type='submit']")
    
    # Check resulting UI state: Error alert should be visible with specific message
    expect(page.locator("#errorAlert")).to_be_visible()
    expect(page.locator("#errorMessage")).to_contain_text("Password must be at least 8 characters")


@pytest.mark.e2e
def test_login_positive_and_token_storage(page: Page, base_url: str):
    """Positive: Login with correct credentials, confirm success and token stored."""
    # Pre-requisite: Ensure user exists via API (faster than UI registration in tests)
    user_data = {
        "username": "e2e_login_user",
        "email": "e2e_login@example.com",
        "first_name": "E2E",
        "last_name": "Login",
        "password": "SecurePass123!",
        "confirm_password": "SecurePass123!"
    }
    # Ignore if already exists from a previous test run
    requests.post(f"{base_url}/auth/register", json=user_data)
    
    page.goto(f"{base_url}/login")
    page.fill("#username", "e2e_login_user")
    page.fill("#password", "SecurePass123!")
    page.click("button[type='submit']")
    
    # 1. Check UI state
    expect(page.locator("#successAlert")).to_be_visible()
    
    # 2. Verify JWT is stored in localStorage
    # page.evaluate runs JavaScript inside the browser context
    stored_token = page.evaluate("() => localStorage.getItem('access_token')")
    assert stored_token is not None and len(stored_token) > 50, "JWT was not stored in localStorage"


@pytest.mark.e2e
def test_login_negative_wrong_password(page: Page, base_url: str):
    """Negative: Login with wrong password -> server returns 401, UI shows invalid credentials."""
    page.goto(f"{base_url}/login")
    
    page.fill("#username", "nonexistent_user")
    page.fill("#password", "WrongPassword123!")
    page.click("button[type='submit']")
    
    # Check resulting UI state
    expect(page.locator("#errorAlert")).to_be_visible()
    expect(page.locator("#errorMessage")).to_contain_text("Invalid username or password")