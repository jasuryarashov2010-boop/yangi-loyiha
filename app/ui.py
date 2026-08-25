from html import escape
from decimal import Decimal
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup
from app.utils.text import money
from app.config import settings


def h(text: str) -> str:
    return escape(str(text))


def home_text(user) -> str:
    return (
        f"<b>✨ {h(settings.bot_name)}</b>\n\n"
        f"<b>Eng tezkor va ishonchli xizmatlardan foydalaning</b> ⚡️\n\n"
        f"🆔 <b>ID:</b> <code>{user.id}</code>\n"
        f"💰 <b>Balans:</b> {money(user.balance)}\n"
        f"🎁 <b>Cashback:</b> {money(user.cashback_balance)}\n"
        f"👥 <b>Referral:</b> {user.referral_count}\n\n"
        f"<i>⭐️ Stars va 🎁 Gift buyurtmalarini tez va qulay bering.</i>"
    )


def stars_text(price: Decimal) -> str:
    return (
        "<blockquote>⭐️ <b>Qancha stars olasiz?</b></blockquote>\n\n"
        "<blockquote>⚡️ Stars 1 minut ichida o'tkaziladi tez va 100% ishonchli xizmat 📞/7 aloqada ✅\n"
        f"Min: <b>{settings.min_stars}</b> stars\n"
        "Max: <b>♾️</b></blockquote>\n\n"
        "<b>Kerakli miqdorni tanlang</b> 🛩\n"
    )


def gift_text() -> str:
    return (
        "<blockquote>🎁 <b>Giftlarni starsga almashtirish mumkin bo'ladi va anonim qilib va profiladan yuboriladi</b></blockquote>\n\n"
        "<blockquote><b>Qanday gift olmoqchisiz tanlang</b> 👉</blockquote>\n"
    )


async def safe_edit(target: Message, text: str, reply_markup: InlineKeyboardMarkup | None = None):
    try:
        await target.edit_text(text, parse_mode='HTML', reply_markup=reply_markup)
    except Exception:
        await target.answer(text, parse_mode='HTML', reply_markup=reply_markup)


async def safe_answer(target: Message, text: str, reply_markup: InlineKeyboardMarkup | None = None):
    await target.answer(text, parse_mode='HTML', reply_markup=reply_markup)
