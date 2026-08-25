from redis.asyncio import Redis
from app.config import settings
redis = Redis.from_url(settings.redis_url, decode_responses=True)

async def rate_limit(key: str, seconds: int = 2) -> bool:
    return bool(await redis.set(f'rl:{key}', '1', ex=seconds, nx=True))

async def lock(key: str, seconds: int = 10):
    return bool(await redis.set(f'lock:{key}', '1', ex=seconds, nx=True))

async def unlock(key: str):
    await redis.delete(f'lock:{key}')
