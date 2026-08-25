from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup
from app.config import settings
from app.utils.text import money
from app.keyboards import btn

def admin_ids(): return settings.admin_id_list

async def notify_admins(bot: Bot, text: str, reply_markup=None, photo_file_id=None):
    for aid in admin_ids():
        try:
            if photo_file_id:
                await bot.send_photo(aid, photo_file_id, caption=text, parse_mode='HTML', reply_markup=reply_markup)
            else:
                await bot.send_message(aid, text, parse_mode='HTML', reply_markup=reply_markup)
        except Exception:
            pass

async def notify_log(bot: Bot, text: str):
    if settings.log_chat_id:
        try: await bot.send_message(settings.log_chat_id, text, parse_mode='HTML')
        except Exception: pass

async def public_feed(bot: Bot, text: str):
    if settings.public_feed_chat_id:
        try: await bot.send_message(settings.public_feed_chat_id, text, parse_mode='HTML')
        except Exception: pass
