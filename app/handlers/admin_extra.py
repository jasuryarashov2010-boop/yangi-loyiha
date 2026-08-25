from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
from html import escape
import asyncio
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup
from aiogram.fsm.context import FSMContext
from sqlalchemy import select, desc
from app.config import settings
from app.db import Contest, ContestParticipant, PromoCode, User
from app.states import AdminContest, AdminPromo, AdminBroadcast
from app.keyboards import btn, admin_home
from app.services.core import add_audit
from app.notifications import notify_log

router = Router()


def is_admin(e):
    return e.from_user.id in settings.admin_id_list


@router.callback_query(F.data == 'admin:contest')
async def contest_menu(call, state):
    if not is_admin(call): return await call.answer('⛔️', show_alert=True)
    await state.clear(); await state.set_state(AdminContest.title)
    await call.message.edit_text('<blockquote>🏆 <b>KONKURS YARATISH</b></blockquote>\n\nNomini yuboring:', parse_mode='HTML', reply_markup=admin_home()); await call.answer()


@router.message(AdminContest.title)
async def contest_title(m, state):
    if not is_admin(m): return
    await state.update_data(title=(m.text or '')[:255]); await state.set_state(AdminContest.description); await m.answer('📝 Tavsifni yuboring:')


@router.message(AdminContest.description)
async def contest_description(m, state):
    if not is_admin(m): return
    await state.update_data(description=(m.text or '')[:2000]); await state.set_state(AdminContest.prize); await m.answer('🎁 Sovrinni yuboring:')


@router.message(AdminContest.prize)
async def contest_prize(m, state):
    if not is_admin(m): return
    await state.update_data(prize=(m.text or '')[:1000]); await state.set_state(AdminContest.duration_hours); await m.answer('⏱ Davomiyligi necha soat? Masalan: <code>24</code>', parse_mode='HTML')


@router.message(AdminContest.duration_hours)
async def contest_duration(m, state):
    if not is_admin(m): return
    try: hours = int(m.text.strip())
    except ValueError: return await m.answer('❌ Butun son kiriting.')
    if hours <= 0 or hours > 8760: return await m.answer('❌ 1–8760 oralig‘ida bo‘lsin.')
    await state.update_data(hours=hours); await state.set_state(AdminContest.winners); await m.answer('🏆 G‘oliblar soni?')


@router.message(AdminContest.winners)
async def contest_winners(m, state):
    if not is_admin(m): return
    try: winners = int(m.text.strip())
    except ValueError: return await m.answer('❌ Butun son kiriting.')
    if winners <= 0: return await m.answer('❌ 1 yoki undan katta bo‘lsin.')
    await state.update_data(winners=winners); await state.set_state(AdminContest.image); await m.answer('🖼 Konkurs rasmi bo‘lsa yuboring, bo‘lmasa <code>skip</code> yozing.', parse_mode='HTML')


@router.message(AdminContest.image)
async def contest_image(m, state, session):
    if not is_admin(m): return
    data = await state.get_data()
    file_id = m.photo[-1].file_id if m.photo else None
    if not file_id and (m.text or '').strip().lower() != 'skip':
        return await m.answer('🖼 Rasm yuboring yoki <code>skip</code> yozing.', parse_mode='HTML')
    now = datetime.now(timezone.utc)
    contest = Contest(
        title=data['title'], description=data['description'], prize=data['prize'], image_file_id=file_id,
        starts_at=now, ends_at=now + timedelta(hours=data['hours']), winners_count=data['winners'], active=True
    )
    session.add(contest); await session.commit()
    await add_audit(session, m.from_user.id, 'CONTEST_CREATE', str(contest.id), contest.title)
    await state.clear()
    await m.answer(f'✅ Konkurs yaratildi: <b>#{contest.id}</b>', parse_mode='HTML', reply_markup=admin_home())
    await notify_log(m.bot, f'🏆 Contest #{contest.id} yaratildi. Admin={m.from_user.id}')


@router.callback_query(F.data == 'admin:promo')
async def promo_menu(call, state):
    if not is_admin(call): return await call.answer('⛔️', show_alert=True)
    await state.clear(); await state.set_state(AdminPromo.code)
    await call.message.edit_text('<blockquote>🎟 <b>PROMO YARATISH</b></blockquote>\n\nKodini yuboring:', parse_mode='HTML', reply_markup=admin_home()); await call.answer()


@router.message(AdminPromo.code)
async def promo_code(m, state):
    if not is_admin(m): return
    code = (m.text or '').strip().upper()
    if len(code) < 3 or len(code) > 50: return await m.answer('❌ Promo kod 3–50 belgidan iborat bo‘lsin.')
    await state.update_data(code=code); await state.set_state(AdminPromo.discount_type); await m.answer('🔖 Turi: <code>percent</code> yoki <code>fixed</code>', parse_mode='HTML')


@router.message(AdminPromo.discount_type)
async def promo_type(m, state):
    if not is_admin(m): return
    value = (m.text or '').strip().lower()
    if value not in {'percent', 'fixed'}: return await m.answer('❌ percent yoki fixed')
    await state.update_data(discount_type=value); await state.set_state(AdminPromo.value); await m.answer('💰 Chegirma qiymatini yuboring:')


@router.message(AdminPromo.value)
async def promo_value(m, state):
    if not is_admin(m): return
    try: value = Decimal((m.text or '').replace(',', '.'))
    except InvalidOperation: return await m.answer('❌ Raqam kiriting.')
    if value <= 0: return await m.answer('❌ 0 dan katta bo‘lsin.')
    data = await state.get_data()
    if data['discount_type'] == 'percent' and value > 100: return await m.answer('❌ Foiz 100 dan katta bo‘lmasin.')
    await state.update_data(value=value); await state.set_state(AdminPromo.max_uses); await m.answer('🔢 Maksimal foydalanish soni?')


@router.message(AdminPromo.max_uses)
async def promo_max_uses(m, state, session):
    if not is_admin(m): return
    try: max_uses = int((m.text or '').strip())
    except ValueError: return await m.answer('❌ Butun son kiriting.')
    if max_uses <= 0: return await m.answer('❌ 1 yoki undan katta bo‘lsin.')
    data = await state.get_data()
    existing = await session.scalar(select(PromoCode).where(PromoCode.code == data['code']))
    if existing: return await m.answer('❌ Bu promo kod allaqachon mavjud.')
    promo = PromoCode(code=data['code'], discount_type=data['discount_type'], value=data['value'], max_uses=max_uses, active=True)
    session.add(promo); await session.commit(); await add_audit(session, m.from_user.id, 'PROMO_CREATE', promo.code, f'{promo.discount_type}:{promo.value}')
    await state.clear(); await m.answer(f'✅ Promo yaratildi: <code>{promo.code}</code>', parse_mode='HTML', reply_markup=admin_home())


@router.callback_query(F.data == 'admin:broadcast')
async def broadcast(call, state):
    if not is_admin(call): return await call.answer('⛔️', show_alert=True)
    await state.clear(); await state.set_state(AdminBroadcast.text)
    await call.message.edit_text('<blockquote>📢 <b>BROADCAST</b></blockquote>\n\nYuboriladigan xabar matnini yuboring.', parse_mode='HTML', reply_markup=admin_home()); await call.answer()


@router.message(AdminBroadcast.text)
async def broadcast_send(m, state, session):
    if not is_admin(m): return
    users = (await session.execute(select(User.id).where(User.blocked == False))).scalars().all()
    sent = fail = 0
    for uid in users:
        try:
            await m.bot.send_message(uid, m.text, parse_mode='HTML')
            sent += 1
        except Exception:
            fail += 1
        await asyncio.sleep(0.05)
    await state.clear()
    await m.answer(f'✅ Broadcast tugadi.\n\n📤 Yuborildi: <b>{sent}</b>\n❌ Xato: <b>{fail}</b>', parse_mode='HTML', reply_markup=admin_home())
