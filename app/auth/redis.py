try:
    import redis.asyncio as aioredis
except ImportError:  # pragma: no cover
    import aioredis  # pragma: no cover

from app.core.config import get_settings

settings = get_settings()

# Module-level variable for testability
_redis_client = None

async def get_redis():
    global _redis_client
    if _redis_client is None:
        _redis_client = await aioredis.from_url(
            settings.REDIS_URL or "redis://localhost"
        )
    return _redis_client

async def set_redis_client(client):
    """Allow tests to inject a mock Redis client"""
    global _redis_client
    _redis_client = client

async def reset_redis_client():
    """Reset the Redis client (useful between tests)"""
    global _redis_client
    _redis_client = None

async def add_to_blacklist(jti: str, exp: int):
    """Add a token's JTI to the blacklist"""
    redis = await get_redis()
    await redis.set(f"blacklist:{jti}", "1", ex=exp)

async def is_blacklisted(jti: str) -> bool:
    """Check if a token's JTI is blacklisted"""
    redis = await get_redis()
    result = await redis.exists(f"blacklist:{jti}")
    return bool(result)  # Converts 1/0 to True/False