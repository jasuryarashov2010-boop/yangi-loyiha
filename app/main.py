from fastapi import FastAPI, Request, HTTPException
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import Update
from aiogram.fsm.storage.redis import RedisStorage
from redis.asyncio import Redis
from app.config import settings
from app.db import init_db
from app.redis_client import redis
from app.middlewares import DatabaseMiddleware
from app.handlers import user_router, admin_router, admin_extra_router

bot=Bot(token=settings.bot_token,default=DefaultBotProperties(parse_mode=ParseMode.HTML))
storage=RedisStorage(redis)
dp=Dispatcher(storage=storage)
dp.message.middleware(DatabaseMiddleware())
dp.callback_query.middleware(DatabaseMiddleware())
dp.include_router(user_router); dp.include_router(admin_router); dp.include_router(admin_extra_router)
app=FastAPI(title='Stars & Gifts Commerce Bot')

@app.on_event('startup')
async def startup():
    await init_db()
    base = settings.resolved_webhook_base_url
    if not base:
        raise RuntimeError('WEBHOOK_BASE_URL or RENDER_EXTERNAL_URL is required')
    url=f'{base}/telegram/webhook/{settings.webhook_secret}'
    await bot.set_webhook(url=url,drop_pending_updates=False,allowed_updates=dp.resolve_used_update_types())
    info = await bot.get_webhook_info()
    print(f'[WEBHOOK] url={info.url} pending={info.pending_update_count} last_error={info.last_error_message!r} last_error_date={info.last_error_date}')

@app.on_event('shutdown')
async def shutdown():
    # Keep Telegram webhook configured across Render restarts/deploys.
    await bot.session.close()
    await redis.close()

@app.get('/health')
async def health(): return {'status':'ok'}

@app.get('/')
async def root():
    return {'service': 'stars-gifts-bot', 'status': 'running'}


@app.get('/debug/status')
async def debug_status():
    info = await bot.get_webhook_info()
    return {
        'bot_ok': True,
        'webhook_url_set': bool(info.url),
        'pending_update_count': info.pending_update_count,
        'last_error_message': info.last_error_message,
        'last_error_date': info.last_error_date.isoformat() if info.last_error_date else None,
        'allowed_updates': info.allowed_updates,
    }


@app.get('/debug/webhook')
async def debug_webhook():
    info = await bot.get_webhook_info()
    return {
        'configured_url': info.url.rsplit('/telegram/webhook/', 1)[0] + '/telegram/webhook/<secret>' if '/telegram/webhook/' in info.url else info.url,
        'pending_update_count': info.pending_update_count,
        'last_error_message': info.last_error_message,
        'last_error_date': info.last_error_date.isoformat() if info.last_error_date else None,
        'expected_base_url': settings.resolved_webhook_base_url,
    }

@app.post('/telegram/webhook/{secret}')
async def telegram_webhook(secret: str, request: Request):
    if secret != settings.webhook_secret:
        raise HTTPException(status_code=403, detail='forbidden')
    data = await request.json()
    update = Update.model_validate(data, context={'bot': bot})
    # Telegram may retry the same update. Redis NX makes retries harmless while
    # still allowing a failed update to be retried after the key is removed.
    dedupe_key = f'webhook:update:{update.update_id}'
    first_seen = await redis.set(dedupe_key, '1', ex=120, nx=True)
    if not first_seen:
        return {'ok': True, 'duplicate': True}
    try:
        await dp.feed_update(bot, update)
    except Exception as exc:
        await redis.delete(dedupe_key)
        import traceback
        print(f'[WEBHOOK_ERROR] update_id={update.update_id} error={exc!r}', flush=True)
        traceback.print_exc()
        raise HTTPException(status_code=500, detail='update processing failed') from exc
    return {'ok': True}
