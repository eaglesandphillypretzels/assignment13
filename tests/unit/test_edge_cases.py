import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.models.user import User
from uuid import uuid4

client = TestClient(app)

def test_register_duplicate_email():
    """Covers the ValueError path in User.register for duplicate emails."""
    payload = {
        "first_name": "Test", "last_name": "User",
        "email": "duplicate@example.com",
        "username": "testuser1",
        "password": "SecurePass123!", "confirm_password": "SecurePass123!"
    }
    # First registration should succeed
    assert client.post("/auth/register", json=payload).status_code == 201
    
    # Second registration with same email should fail (400)
    payload["username"] = "testuser2"
    response = client.post("/auth/register", json=payload)
    assert response.status_code == 400
    assert "email" in response.json()["detail"].lower() or "exists" in response.json()["detail"].lower()

def test_login_wrong_password():
    """Covers the authentication failure path in User.authenticate."""
    test_user = {
        "first_name": "Test", "last_name": "User",
        "email": "wrongpass@example.com",
        "username": "wrongpassuser",
        "password": "SecurePass123!", "confirm_password": "SecurePass123!"
    }
    client.post("/auth/register", json=test_user)
    
    # Try to login with wrong password
    response = client.post("/auth/login", json={"username": test_user["username"], "password": "WrongPassword!"})
    assert response.status_code == 401
    assert "Invalid username or password" in response.json()["detail"]

def test_access_protected_route_without_token():
    """Covers the HTTPException path in get_current_active_user dependency."""
    response = client.get("/calculations")
    assert response.status_code == 401 # Or 403 depending on your dependency implementation

def test_access_protected_route_with_invalid_token():
    """Covers the JWT validation failure path."""
    headers = {"Authorization": "Bearer invalid_token_string"}
    response = client.get("/calculations", headers=headers)
    assert response.status_code == 401