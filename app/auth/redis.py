# app/auth/redis.py
try:
    # aioredis was merged into redis-py in redis-py's async API.
    import redis.asyncio as aioredis
except ImportError: # pragma: no cover
    # Keep compatibility for environments that still provide aioredis.
    import aioredis # pragma: no cover

from app.core.config import get_settings

settings = get_settings()

async def add_to_blacklist(jti: str, exp: int):
    """Add a token's JTI to the blacklist"""
    redis = await get_redis()
    await redis.set(f"blacklist:{jti}", "1", ex=exp)

async def is_blacklisted(jti: str) -> bool:
    """Check if a token's JTI is blacklisted"""
    redis = await get_redis()
    return await redis.exists(f"blacklist:{jti}")

_redis_client = None

async def get_redis():
    global _redis_client
    if _redis_client is None:
        _redis_client = await aioredis.from_url(settings.REDIS_URL or "redis://localhost")
    return _redis_client

async def set_redis_client(client):  # For testing
    global _redis_client
    _redis_client = client