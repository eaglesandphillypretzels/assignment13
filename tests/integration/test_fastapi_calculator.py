from datetime import datetime, timezone
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.models.calculation import Calculation

# TestClient runs the app in the same process, allowing pytest-cov to track coverage!
client = TestClient(app)

def _parse_datetime(dt_str: str) -> datetime:
    if dt_str.endswith('Z'):
        dt_str = dt_str.replace('Z', '+00:00')
    return datetime.fromisoformat(dt_str)

def register_and_login(user_data: dict) -> dict:
    reg_response = client.post("/auth/register", json=user_data)
    assert reg_response.status_code == 201, f"User registration failed: {reg_response.text}"

    login_response = client.post(
        "/auth/login",
        json={"username": user_data["username"], "password": user_data["password"]},
    )
    assert login_response.status_code == 200, f"Login failed: {login_response.text}"
    return login_response.json()

def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

def test_user_registration():
    payload = {
        "first_name": "Alice",
        "last_name": "Smith",
        "email": f"alice.smith.{uuid4()}@example.com",
        "username": f"alicesmith_{uuid4()}",
        "password": "SecurePass123!",
        "confirm_password": "SecurePass123!"
    }
    response = client.post("/auth/register", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["username"] == payload["username"]
    assert data["email"] == payload["email"]

def test_user_login():
    test_user = {
        "first_name": "Bob",
        "last_name": "Jones",
        "email": f"bob.jones.{uuid4()}@example.com",
        "username": f"bobjones_{uuid4()}",
        "password": "SecurePass123!",
        "confirm_password": "SecurePass123!"
    }
    client.post("/auth/register", json=test_user)
    
    login_response = client.post("/auth/login", json={"username": test_user["username"], "password": test_user["password"]})
    assert login_response.status_code == 200
    
    login_data = login_response.json()
    assert "access_token" in login_data
    assert login_data["token_type"].lower() == "bearer"

def test_create_calculation_addition():
    user_data = {
        "first_name": "Calc", "last_name": "Adder",
        "email": f"calc.adder{uuid4()}@example.com",
        "username": f"calc_adder_{uuid4()}",
        "password": "SecurePass123!", "confirm_password": "SecurePass123!"
    }
    token_data = register_and_login(user_data)
    headers = {"Authorization": f"Bearer {token_data['access_token']}"}
    
    response = client.post("/calculations", json={"type": "addition", "inputs": [10.5, 3, 2]}, headers=headers)
    assert response.status_code == 201
    assert response.json()["result"] == 15.5

def test_create_calculation_subtraction():
    user_data = {
        "first_name": "Calc", "last_name": "Sub",
        "email": f"calc.sub{uuid4()}@example.com",
        "username": f"calc_sub_{uuid4()}",
        "password": "SecurePass123!", "confirm_password": "SecurePass123!"
    }
    token_data = register_and_login(user_data)
    headers = {"Authorization": f"Bearer {token_data['access_token']}"}
    
    response = client.post("/calculations", json={"type": "subtraction", "inputs": [10, 3, 2]}, headers=headers)
    assert response.status_code == 201
    assert response.json()["result"] == 5

def test_create_calculation_multiplication():
    user_data = {
        "first_name": "Calc", "last_name": "Mult",
        "email": f"calc.mult{uuid4()}@example.com",
        "username": f"calc_mult_{uuid4()}",
        "password": "SecurePass123!", "confirm_password": "SecurePass123!"
    }
    token_data = register_and_login(user_data)
    headers = {"Authorization": f"Bearer {token_data['access_token']}"}
    
    response = client.post("/calculations", json={"type": "multiplication", "inputs": [2, 3, 4]}, headers=headers)
    assert response.status_code == 201
    assert response.json()["result"] == 24

def test_create_calculation_division():
    user_data = {
        "first_name": "Calc", "last_name": "Div",
        "email": f"calc.div{uuid4()}@example.com",
        "username": f"calc_div_{uuid4()}",
        "password": "SecurePass123!", "confirm_password": "SecurePass123!"
    }
    token_data = register_and_login(user_data)
    headers = {"Authorization": f"Bearer {token_data['access_token']}"}
    
    response = client.post("/calculations", json={"type": "division", "inputs": [100, 2, 5]}, headers=headers)
    assert response.status_code == 201
    assert response.json()["result"] == 10

def test_list_get_update_delete_calculation():
    user_data = {
        "first_name": "Calc", "last_name": "CRUD",
        "email": f"calc.crud{uuid4()}@example.com",
        "username": f"calc_crud_{uuid4()}",
        "password": "SecurePass123!", "confirm_password": "SecurePass123!"
    }
    token_data = register_and_login(user_data)
    headers = {"Authorization": f"Bearer {token_data['access_token']}"}
    
    # Create
    create_res = client.post("/calculations", json={"type": "multiplication", "inputs": [3, 4]}, headers=headers)
    assert create_res.status_code == 201
    calc_id = create_res.json()["id"]
    
    # List
    list_res = client.get("/calculations", headers=headers)
    assert list_res.status_code == 200
    assert any(c["id"] == calc_id for c in list_res.json())
    
    # Get
    get_res = client.get(f"/calculations/{calc_id}", headers=headers)
    assert get_res.status_code == 200
    
    # Update
    update_res = client.put(f"/calculations/{calc_id}", json={"inputs": [5, 6]}, headers=headers)
    assert update_res.status_code == 200
    assert update_res.json()["result"] == 30
    
    # Delete
    delete_res = client.delete(f"/calculations/{calc_id}", headers=headers)
    assert delete_res.status_code == 204
    
    # Verify Delete
    get_res_after = client.get(f"/calculations/{calc_id}", headers=headers)
    assert get_res_after.status_code == 404

# Direct Model Tests
def test_model_addition():
    calc = Calculation.create("addition", uuid4(), [1, 2, 3])
    assert calc.get_result() == 6

def test_model_subtraction():
    calc = Calculation.create("subtraction", uuid4(), [10, 3, 2])
    assert calc.get_result() == 5

def test_model_multiplication():
    calc = Calculation.create("multiplication", uuid4(), [2, 3, 4])
    assert calc.get_result() == 24

def test_model_division():
    calc = Calculation.create("division", uuid4(), [100, 2, 5])
    assert calc.get_result() == 10
    
    with pytest.raises(ValueError):
        calc_zero = Calculation.create("division", uuid4(), [100, 0])
        calc_zero.get_result()