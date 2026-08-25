from aiogram import Bot
from aiogram.enums import ChatMemberStatus
from sqlalchemy import select
from app.db import MandatoryChannel

async def get_channels(session):
    return (await session.execute(select(MandatoryChannel).where(MandatoryChannel.active==True))).scalars().all()

async def is_subscribed(bot: Bot, user_id: int, channel) -> bool:
    try:
        m=await bot.get_chat_member(channel.chat_id,user_id)
        return m.status in {ChatMemberStatus.MEMBER,ChatMemberStatus.ADMINISTRATOR,ChatMemberStatus.CREATOR}
    except Exception:
        return False

async def subscription_required(bot, session, user_id):
    channels=await get_channels(session)
    for c in channels:
        if not await is_subscribed(bot,user_id,c): return False, channels
    return True, channels
