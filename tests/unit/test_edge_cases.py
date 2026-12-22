import asyncio
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from uuid import uuid4
from fastapi.testclient import TestClient
from fastapi import HTTPException
from jose import ExpiredSignatureError

from app.main import app, lifespan
from app.auth.jwt import create_token, decode_token, get_current_user
from app.auth.redis import add_to_blacklist, is_blacklisted
from app.schemas.token import TokenType

client = TestClient(app)

def test_html_routes():
    assert client.get("/").status_code == 200
    assert client.get("/login").status_code == 200
    assert client.get("/register").status_code == 200
    assert client.get("/dashboard").status_code == 200
    assert client.get("/forgot-password").status_code == 200
    
    response = client.post("/auth/forgot-password", data={"email": "test@example.com"})
    assert response.status_code == 200
    assert "password reset link has been sent" in response.json()["message"]

def test_lifespan_execution():
    async def run_lifespan():
        async with lifespan(app):
            pass
    asyncio.run(run_lifespan())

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

def test_calculation_and_uuid_errors():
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
    
    # Test invalid UUID format (FastAPI may return 400 from our ValueError or 422 from path validation)
    # Both are valid covered error paths.
    assert client.get("/calculations/invalid-uuid", headers=headers).status_code in [400, 422]
    assert client.put("/calculations/invalid-uuid", json={"inputs": [1]}, headers=headers).status_code in [400, 422]
    assert client.delete("/calculations/invalid-uuid", headers=headers).status_code in [400, 422]
    
    # Test 404 for valid UUID format but not found
    fake_uuid = str(uuid4())
    assert client.get(f"/calculations/{fake_uuid}", headers=headers).status_code == 404
    assert client.put(f"/calculations/{fake_uuid}", json={"inputs": [1]}, headers=headers).status_code == 404
    assert client.delete(f"/calculations/{fake_uuid}", headers=headers).status_code == 404
    
    # Test division by zero (triggers ValueError in Calculation.get_result)
    res = client.post("/calculations", json={"type": "division", "inputs": [1, 0]}, headers=headers)
    assert res.status_code in [400, 422]

def test_jwt_utilities():
    async def run():
        user_id = str(uuid4())
        
        # Cover line 46 (default access token expiration)
        token = create_token(user_id, TokenType.ACCESS)
        assert isinstance(token, str)
        
        # Cover line 76-77 (create_token exception)
        with patch("app.auth.jwt.jwt.encode", side_effect=Exception("Mock encode error")):
            with pytest.raises(HTTPException) as exc:
                create_token(user_id, TokenType.ACCESS)
            assert "Could not create token" in exc.value.detail

        # Cover line 121 (JWTError / Could not validate credentials)
        with pytest.raises(HTTPException) as exc:
            await decode_token("invalid.garbage.token", TokenType.ACCESS)
        assert "Could not validate credentials" in exc.value.detail
        
        # Cover line 118 (ExpiredSignatureError)
        with patch("app.auth.jwt.jwt.decode", side_effect=ExpiredSignatureError):
            with pytest.raises(HTTPException) as exc:
                await decode_token("sometoken", TokenType.ACCESS)
            assert "Token has expired" in exc.value.detail

        # Cover line 105 (Invalid token type)
        with patch("app.auth.jwt.jwt.decode", return_value={"type": "refresh", "jti": "123"}):
            with patch("app.auth.jwt.is_blacklisted", return_value=False):
                with pytest.raises(HTTPException) as exc:
                    await decode_token("sometoken", TokenType.ACCESS)
                assert "Invalid token type" in exc.value.detail

        # Cover lines 143-158 (get_current_user errors)
        mock_db = MagicMock()
        
        # User not found
        mock_db.query.return_value.filter.return_value.first.return_value = None
        with patch("app.auth.jwt.decode_token", return_value={"sub": user_id, "jti": "123"}):
            with patch("app.auth.jwt.is_blacklisted", return_value=False): # Prevents Redis connection!
                with pytest.raises(HTTPException) as exc:
                    await get_current_user(token="fake_token", db=mock_db)
                assert "not found" in str(exc.value.detail).lower()
            
        # Inactive user
        mock_user = MagicMock()
        mock_user.is_active = False
        mock_db.query.return_value.filter.return_value.first.return_value = mock_user
        with patch("app.auth.jwt.decode_token", return_value={"sub": user_id, "jti": "123"}):
            with patch("app.auth.jwt.is_blacklisted", return_value=False): # Prevents Redis connection!
                with pytest.raises(HTTPException) as exc:
                    await get_current_user(token="fake_token", db=mock_db)
                assert "inactive" in str(exc.value.detail).lower()

    asyncio.run(run())

def test_redis_utilities():
    async def run():
        mock_redis = AsyncMock()
        mock_redis.set = AsyncMock()
        mock_redis.exists = AsyncMock(return_value=1)
        
        # Patch get_redis directly to avoid real Redis connection attempts
        with patch("app.auth.redis.get_redis", return_value=mock_redis):
            await add_to_blacklist("test-jti", 3600)
            mock_redis.set.assert_called_once_with("blacklist:test-jti", "1", ex=3600)
            
            result = await is_blacklisted("test-jti")
            assert result is True
            mock_redis.exists.assert_called_once_with("blacklist:test-jti")
            
    asyncio.run(run())