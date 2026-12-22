import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

# Test HTML routes
def test_html_routes():
    assert client.get("/").status_code == 200
    assert client.get("/login").status_code == 200
    assert client.get("/register").status_code == 200
    assert client.get("/dashboard").status_code == 200
    assert client.get("/forgot-password").status_code == 200
    
    response = client.post("/auth/forgot-password", data={"email": "test@example.com"})
    assert response.status_code == 200

# Test error paths
def test_register_duplicate_email():
    email = "duplicate_100@test.com"
    payload = {
        "first_name": "Test", "last_name": "User",
        "email": email,
        "username": "testuser_1",
        "password": "SecurePass123!", "confirm_password": "SecurePass123!"
    }
    client.post("/auth/register", json=payload)
    
    payload["username"] = "testuser_2"
    res = client.post("/auth/register", json=payload)
    assert res.status_code in [400, 422]

def test_login_wrong_password():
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
    res = client.get("/calculations")
    assert res.status_code in [401, 403]

def test_protected_route_invalid_token():
    headers = {"Authorization": "Bearer invalid_token_string"}
    res = client.get("/calculations", headers=headers)
    assert res.status_code in [401, 403]

def test_calculation_invalid_operation():
    payload = {"first_name": "T", "last_name": "U", "email": "calc_inv@test.com", "username": "calc_inv", "password": "SecurePass123!", "confirm_password": "SecurePass123!"}
    client.post("/auth/register", json=payload)
    login_res = client.post("/auth/login", json={"username": "calc_inv", "password": "SecurePass123!"})
    token = login_res.json().get("access_token")
    
    headers = {"Authorization": f"Bearer {token}"}
    res = client.post("/calculations", json={"type": "invalid_operation", "inputs": [1, 2]}, headers=headers)
    assert res.status_code in [400, 422]

def test_calculation_division_by_zero():
    payload = {"first_name": "T", "last_name": "U", "email": "calc_div@test.com", "username": "calc_div", "password": "SecurePass123!", "confirm_password": "SecurePass123!"}
    client.post("/auth/register", json=payload)
    login_res = client.post("/auth/login", json={"username": "calc_div", "password": "SecurePass123!"})
    token = login_res.json().get("access_token")
    
    headers = {"Authorization": f"Bearer {token}"}
    res = client.post("/calculations", json={"type": "division", "inputs": [1, 0]}, headers=headers)
    assert res.status_code in [400, 422]