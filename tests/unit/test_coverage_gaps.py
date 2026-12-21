import asyncio
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from uuid import uuid4
from fastapi.testclient import TestClient
from fastapi import HTTPException

from app.main import app, lifespan
from app.auth.jwt import create_token, decode_token, get_current_user
from app.auth.redis import get_redis, add_to_blacklist, is_blacklisted
from app.schemas.token import TokenType

client = TestClient(app)

# -----------------------------------------------------------------------------
# 1. HTML Routes & Forgot Password (Covers main.py lines 48, 53, 59, 65, 271, 283)
# -----------------------------------------------------------------------------
def test_html_routes():
    assert client.get("/").status_code == 200
    assert client.get("/login").status_code == 200
    assert client.get("/register").status_code == 200
    assert client.get("/dashboard").status_code == 200
    assert client.get("/forgot-password").status_code == 200
    
    response = client.post("/auth/forgot-password", data={"email": "test@example.com"})
    assert response.status_code == 200
    assert "password reset link has been sent" in response.json()["message"]

# -----------------------------------------------------------------------------
# 2. Lifespan Execution (Covers main.py lines 28-31)
# -----------------------------------------------------------------------------
def test_lifespan_execution():
    async def run_lifespan():
        async with lifespan(app):
            pass
    asyncio.run(run_lifespan())

# -----------------------------------------------------------------------------
# 3. Invalid UUID Formats & Not Found (Covers main.py lines 210, 230, 256, 263)
# -----------------------------------------------------------------------------
def test_invalid_uuid_and_not_found():
    user_data = {
        "first_name": "T", "last_name": "U", 
        "email": f"uuid{uuid4()}@test.com", 
        "username": f"uuidtest{uuid4()}", 
        "password": "SecurePass123!", 
        "confirm_password": "SecurePass123!"
    }
    client.post("/auth/register", json=user_data)
    login_res = client.post("/auth/login", json={"username": user_data["username"], "password": "SecurePass123!"})
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    
    # Invalid UUID format (triggers ValueError)
    assert client.get("/calculations/invalid-uuid", headers=headers).status_code == 400
    assert client.put("/calculations/invalid-uuid", json={"inputs": [1]}, headers=headers).status_code == 400
    assert client.delete("/calculations/invalid-uuid", headers=headers).status_code == 400
    
    # Valid UUID format, but doesn't exist (triggers 404)
    fake_uuid = str(uuid4())
    assert client.delete(f"/calculations/{fake_uuid}", headers=headers).status_code == 404

# -----------------------------------------------------------------------------
# 4. Calculation Errors (Covers main.py 185, calculation.py, schemas)
# -----------------------------------------------------------------------------
def test_calculation_errors():
    user_data = {
        "first_name": "T", "last_name": "U", 
        "email": f"calcerr{uuid4()}@test.com", 
        "username": f"calcerr{uuid4()}", 
        "password": "SecurePass123!", 
        "confirm_password": "SecurePass123!"
    }
    client.post("/auth/register", json=user_data)
    login_res = client.post("/auth/login", json={"username": user_data["username"], "password": "SecurePass123!"})
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    
    # Invalid operation type (triggers ValueError in Calculation.create)
    res = client.post("/calculations", json={"type": "invalid_op", "inputs": [1, 2]}, headers=headers)
    assert res.status_code == 400
    
    # Division by zero (triggers ValueError in get_result)
    res = client.post("/calculations", json={"type": "division", "inputs": [1, 0]}, headers=headers)
    assert res.status_code == 400

# -----------------------------------------------------------------------------
# 5. User Validation Errors (Covers main.py 115, user.py, schemas)
# -----------------------------------------------------------------------------
def test_user_validation_errors():
    email = f"dup{uuid4()}@test.com"
    user1 = {"first_name": "T", "last_name": "U", "email": email, "username": f"user1{uuid4()}", "password": "SecurePass123!", "confirm_password": "SecurePass123!"}
    client.post("/auth/register", json=user1)
    
    # Duplicate email (triggers ValueError in User.register)
    user2 = {"first_name": "T", "last_name": "U", "email": email, "username": f"user2{uuid4()}", "password": "SecurePass123!", "confirm_password": "SecurePass123!"}
    res = client.post("/auth/register", json=user2)
    assert res.status_code == 400 
    
    # Password mismatch (triggers Pydantic validation error)
    user3 = {"first_name": "T", "last_name": "U", "email": f"mismatch{uuid4()}@test.com", "username": f"user3{uuid4()}", "password": "SecurePass123!", "confirm_password": "DifferentPass!"}
    res = client.post("/auth/register", json=user3)
    assert res.status_code == 422 
    
    # Wrong password login (triggers 401 in login_json)
    res = client.post("/auth/login", json={"username": user1["username"], "password": "WrongPassword!"})
    assert res.status_code == 401

# -----------------------------------------------------------------------------
# 6. JWT and Redis Utilities (Covers jwt.py & redis.py missing lines)
# -----------------------------------------------------------------------------
def test_jwt_refresh_token_creation():
    async def run():
        user_id = uuid4()
        token = create_token(user_id, TokenType.REFRESH)
        assert isinstance(token, str)
    asyncio.run(run())

def test_jwt_decode_invalid_type():
    async def run():
        user_id = str(uuid4())
        token = create_token(user_id, TokenType.ACCESS)
        with pytest.raises(HTTPException) as exc:
            await decode_token(token, TokenType.REFRESH)
        assert exc.value.detail == "Invalid token type"
    asyncio.run(run())

def test_jwt_decode_blacklisted():
    async def run():
        user_id = str(uuid4())
        token = create_token(user_id, TokenType.ACCESS)
        with patch("app.auth.jwt.is_blacklisted", return_value=True):
            with pytest.raises(HTTPException) as exc:
                await decode_token(token, TokenType.ACCESS)
            assert exc.value.detail == "Token has been revoked"
    asyncio.run(run())

def test_get_current_user_not_found():
    async def run():
        token = create_token("non-existent-user-id", TokenType.ACCESS)
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        
        with pytest.raises(HTTPException) as exc:
            await get_current_user(token=token, db=mock_db)
        assert exc.value.detail == "User not found"
    asyncio.run(run())

def test_get_current_user_inactive():
    async def run():
        user_id = str(uuid4())
        token = create_token(user_id, TokenType.ACCESS)
        mock_user = MagicMock()
        mock_user.is_active = False
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_user
        
        with pytest.raises(HTTPException) as exc:
            await get_current_user(token=token, db=mock_db)
        assert exc.value.detail == "Inactive user"
    asyncio.run(run())

def test_redis_functions():
    async def run():
        mock_redis = AsyncMock()
        with patch("app.auth.redis.aioredis.from_url", return_value=mock_redis):
            # Clear cached redis instance if it exists
            if hasattr(get_redis, "redis"):
                delattr(get_redis, "redis")
                
            redis_conn = await get_redis()
            assert redis_conn == mock_redis
            
            await add_to_blacklist("test-jti", 3600)
            mock_redis.set.assert_called_once_with("blacklist:test-jti", "1", ex=3600)
            
            mock_redis.exists.return_value = 1
            assert await is_blacklisted("test-jti") is True
    asyncio.run(run())