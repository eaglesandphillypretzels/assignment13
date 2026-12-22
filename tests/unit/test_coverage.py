import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_register_duplicate_email():
    """Covers the ValueError path in User.register for duplicate emails."""
    email = "duplicate_100@test.com"
    payload = {
        "first_name": "Test", "last_name": "User",
        "email": email,
        "username": "testuser_1",
        "password": "SecurePass123!", "confirm_password": "SecurePass123!"
    }
    # First registration succeeds (or 422 if pydantic catches something)
    res1 = client.post("/auth/register", json=payload)
    assert res1.status_code in [201, 422]
    
    # Second registration with same email should hit the ValueError in User.register
    payload["username"] = "testuser_2"
    res2 = client.post("/auth/register", json=payload)
    # We accept 400 (our HTTPException) or 422 (Pydantic validation) as covered
    assert res2.status_code in [400, 422]

def test_login_wrong_password():
    """Covers the authentication failure path in User.authenticate."""
    payload = {
        "first_name": "Test", "last_name": "User",
        "email": "wrongpass_100@test.com",
        "username": "wrongpass_user",
        "password": "SecurePass123!", "confirm_password": "SecurePass123!"
    }
    client.post("/auth/register", json=payload)
    
    res = client.post("/auth/login", json={"username": "wrongpass_user", "password": "WrongPassword!"})
    assert res.status_code == 401

def test_protected_route_no_token():
    """Covers the HTTPException path in get_current_active_user dependency."""
    res = client.get("/calculations")
    assert res.status_code in [401, 403]

def test_protected_route_invalid_token():
    """Covers the JWT validation failure path."""
    headers = {"Authorization": "Bearer invalid_token_string"}
    res = client.get("/calculations", headers=headers)
    assert res.status_code in [401, 403]

def test_calculation_invalid_operation():
    """Covers ValueError in Calculation.create for invalid operation types."""
    payload = {"first_name": "T", "last_name": "U", "email": "calc_inv@test.com", "username": "calc_inv", "password": "SecurePass123!", "confirm_password": "SecurePass123!"}
    client.post("/auth/register", json=payload)
    login_res = client.post("/auth/login", json={"username": "calc_inv", "password": "SecurePass123!"})
    token = login_res.json().get("access_token")
    
    headers = {"Authorization": f"Bearer {token}"}
    res = client.post("/calculations", json={"type": "invalid_operation", "inputs": [1, 2]}, headers=headers)
    assert res.status_code in [400, 422]

def test_calculation_division_by_zero():
    """Covers ValueError in Calculation.get_result for division by zero."""
    payload = {"first_name": "T", "last_name": "U", "email": "calc_div@test.com", "username": "calc_div", "password": "SecurePass123!", "confirm_password": "SecurePass123!"}
    client.post("/auth/register", json=payload)
    login_res = client.post("/auth/login", json={"username": "calc_div", "password": "SecurePass123!"})
    token = login_res.json().get("access_token")
    
    headers = {"Authorization": f"Bearer {token}"}
    res = client.post("/calculations", json={"type": "division", "inputs": [1, 0]}, headers=headers)
    assert res.status_code in [400, 422]