import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from datetime import timedelta
from fastapi import HTTPException

from app.auth.jwt import create_token, decode_token, verify_password, get_password_hash, get_current_user
from app.auth.redis import add_to_blacklist, is_blacklisted, set_redis_client, reset_redis_client
from app.schemas.token import TokenType
from app.models.user import User


# Configure pytest-asyncio
pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
async def mock_redis_client():
    """Give every test a fresh fake Redis with an empty blacklist"""
    client = AsyncMock()
    client.exists.return_value = 0
    await set_redis_client(client)
    yield client
    await reset_redis_client()


# =============================================================================
# Redis Tests
# =============================================================================
class TestRedis:
    """Test Redis blacklist functions with mocked Redis client"""
    
    async def test_add_to_blacklist(self):
        """Test adding a token JTI to the blacklist"""
        mock_redis = AsyncMock()
        mock_redis.set = AsyncMock()
        await set_redis_client(mock_redis)
        
        jti = "test-jti-123"
        exp = 3600
        
        await add_to_blacklist(jti, exp)
        
        mock_redis.set.assert_called_once_with(f"blacklist:{jti}", "1", ex=exp)
    
    async def test_is_blacklisted_returns_true(self):
        """Test checking if a blacklisted token exists"""
        mock_redis = AsyncMock()
        mock_redis.exists = AsyncMock(return_value=1)
        await set_redis_client(mock_redis)
        
        jti = "blacklisted-jti"
        result = await is_blacklisted(jti)
        
        assert result is True
        mock_redis.exists.assert_called_once_with(f"blacklist:{jti}")
    
    async def test_is_blacklisted_returns_false(self):
        """Test checking if a non-blacklisted token exists"""
        mock_redis = AsyncMock()
        mock_redis.exists = AsyncMock(return_value=0)
        await set_redis_client(mock_redis)
        
        jti = "valid-jti"
        result = await is_blacklisted(jti)
        
        assert result is False
        mock_redis.exists.assert_called_once_with(f"blacklist:{jti}")


# =============================================================================
# JWT Tests
# =============================================================================
class TestJWT:
    """Test JWT token creation and validation"""
    
    async def test_create_access_token(self):
        """Test creating an access token"""
        user_id = str(uuid4())
        token = create_token(user_id, TokenType.ACCESS)
        
        assert isinstance(token, str)
        assert len(token) > 0
    
    async def test_create_refresh_token(self):
        """Test creating a refresh token"""
        user_id = str(uuid4())
        token = create_token(user_id, TokenType.REFRESH)
        
        assert isinstance(token, str)
        assert len(token) > 0
    
    async def test_create_token_with_custom_expiry(self):
        """Test creating a token with custom expiration"""
        user_id = str(uuid4())
        custom_expiry = timedelta(hours=2)
        token = create_token(user_id, TokenType.ACCESS, expires_delta=custom_expiry)
        
        assert isinstance(token, str)
    
    async def test_create_token_with_uuid_user_id(self):
        """Test creating a token with UUID user_id (not string)"""
        user_id = uuid4()  # UUID object, not string
        token = create_token(user_id, TokenType.ACCESS)
        
        assert isinstance(token, str)
    
    async def test_decode_access_token(self):
        """Test decoding a valid access token"""
        user_id = str(uuid4())
        token = create_token(user_id, TokenType.ACCESS)
        
        payload = await decode_token(token, TokenType.ACCESS)
        
        assert payload["sub"] == user_id
        assert payload["type"] == "access"
        assert "exp" in payload
        assert "iat" in payload
        assert "jti" in payload
    
    async def test_decode_refresh_token(self):
        """Test decoding a valid refresh token"""
        user_id = str(uuid4())
        token = create_token(user_id, TokenType.REFRESH)
        
        payload = await decode_token(token, TokenType.REFRESH)
        
        assert payload["sub"] == user_id
        assert payload["type"] == "refresh"
    
    async def test_decode_token_wrong_type(self):
        """Test decoding a token with wrong type raises error"""
        user_id = str(uuid4())
        token = create_token(user_id, TokenType.ACCESS)
        
        # Mock jwt.decode to bypass the signature check (which would fail 
        # because ACCESS and REFRESH use different secrets) and return a 
        # payload with the wrong type.
        with patch("app.auth.jwt.jwt.decode") as mock_decode:
            mock_decode.return_value = {"type": "access", "jti": "123", "sub": user_id}
            
            # Also mock is_blacklisted so it doesn't try to connect to real Redis
            with patch("app.auth.jwt.is_blacklisted", return_value=False):
                with pytest.raises(HTTPException) as exc:
                    await decode_token(token, TokenType.REFRESH)
                
                assert exc.value.status_code == 401
                assert "Invalid token type" in exc.value.detail
    
    async def test_decode_invalid_token(self):
        """Test decoding an invalid token raises error"""
        with pytest.raises(HTTPException) as exc:
            await decode_token("invalid.token.here", TokenType.ACCESS)
        
        assert exc.value.status_code == 401
    
    async def test_decode_blacklisted_token(self):
        """Test decoding a blacklisted token raises error"""
        user_id = str(uuid4())
        token = create_token(user_id, TokenType.ACCESS)
        
        # Mock is_blacklisted to return True
        with patch("app.auth.jwt.is_blacklisted", return_value=True):
            with pytest.raises(HTTPException) as exc:
                await decode_token(token, TokenType.ACCESS)
            
            assert exc.value.status_code == 401
            assert "revoked" in exc.value.detail.lower()


# =============================================================================
# Password Hashing Tests
# =============================================================================
class TestPasswordHashing:
    """Test password hashing and verification"""
    
    def test_verify_password_correct(self):
        """Test verifying a correct password"""
        password = "SecurePass123!"
        hashed = get_password_hash(password)
        
        assert verify_password(password, hashed) is True
    
    def test_verify_password_incorrect(self):
        """Test verifying an incorrect password"""
        password = "SecurePass123!"
        hashed = get_password_hash(password)
        
        assert verify_password("WrongPassword!", hashed) is False
    
    def test_get_password_hash(self):
        """Test password hashing produces different hashes"""
        password = "SecurePass123!"
        hash1 = get_password_hash(password)
        hash2 = get_password_hash(password)
        
        # Bcrypt generates different hashes each time (due to salt)
        assert hash1 != hash2
        # But both should verify correctly
        assert verify_password(password, hash1) is True
        assert verify_password(password, hash2) is True


# =============================================================================
# Authentication Dependency Tests
# =============================================================================
class TestAuthenticationDependencies:
    """Test authentication dependencies"""
    
    async def test_get_current_user_success(self):
        """Test getting current user with valid token"""
        user_id = str(uuid4())
        token = create_token(user_id, TokenType.ACCESS)
        
        # Mock database
        mock_user = MagicMock()
        mock_user.id = user_id
        mock_user.is_active = True
        
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_user
        
        # Mock is_blacklisted to return False
        with patch("app.auth.jwt.is_blacklisted", return_value=False):
            user = await get_current_user(token=token, db=mock_db)
            
            assert user == mock_user
            assert user.id == user_id
    
    async def test_get_current_user_not_found(self):
        """Test getting current user when user doesn't exist"""
        user_id = str(uuid4())
        token = create_token(user_id, TokenType.ACCESS)
        
        # Mock database to return None (user not found)
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        
        with patch("app.auth.jwt.is_blacklisted", return_value=False):
            with pytest.raises(HTTPException) as exc:
                await get_current_user(token=token, db=mock_db)
            
            assert exc.value.status_code == 404
            assert "not found" in exc.value.detail.lower()
    
    async def test_get_current_user_inactive(self):
        """Test getting current user when user is inactive"""
        user_id = str(uuid4())
        token = create_token(user_id, TokenType.ACCESS)
        
        # Mock inactive user
        mock_user = MagicMock()
        mock_user.id = user_id
        mock_user.is_active = False
        
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_user
        
        with patch("app.auth.jwt.is_blacklisted", return_value=False):
            with pytest.raises(HTTPException) as exc:
                await get_current_user(token=token, db=mock_db)
            
            assert exc.value.status_code == 400
            assert "inactive" in exc.value.detail.lower()
    
    async def test_get_current_user_blacklisted_token(self):
        """Test getting current user with blacklisted token"""
        user_id = str(uuid4())
        token = create_token(user_id, TokenType.ACCESS)
        
        mock_db = MagicMock()
        
        # Mock is_blacklisted to return True
        with patch("app.auth.jwt.is_blacklisted", return_value=True):
            with pytest.raises(HTTPException) as exc:
                await get_current_user(token=token, db=mock_db)
            
            assert exc.value.status_code == 401