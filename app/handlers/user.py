from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone
from html import escape
from aiogram import Router, F, Bot
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup
from sqlalchemy import select, desc, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import (
    User, StarPackage, Gift, Order, Payment, PromoCode, PromoUse,
    Contest, ContestParticipant, Referral, LedgerEntry, Ticket
)
from app.keyboards import (
    btn, main_kb, join_kb, back_menu, stars_kb, stars_target_kb,
    gift_kb, gift_mode_kb, gift_comment_kb, confirm_kb, cancel_flow,
    profile_kb, contest_menu_kb, promo_kb
)
from app.subscription import subscription_required
from app.services.core import stars_price, dynamic_stars_price, create_order, get_setting, calculate_promo
from app.config import settings
from app.states import StarOrder, GiftOrder, TopUp, Support, Promo
from app.notifications import notify_admins, notify_log, public_feed
from app.utils.text import money, user_label
from app.ui import home_text, stars_text, gift_text, safe_edit

router = Router()


def valid_username(value: str) -> bool:
    value = value.strip()
    if not value.startswith('@') or len(value) < 4 or len(value) > 33:
        return False
    return all(ch.isalnum() or ch == '_' or (i == 1 and ch == '_') for i, ch in enumerate(value[1:], start=1))


async def ensure_access(event, bot: Bot, session: AsyncSession) -> bool:
    ok, channels = await subscription_required(bot, session, event.from_user.id)
    if ok:
        return True
    text = (
        '<b>🔒 Majburiy obuna</b>\n\n'
        'Bot xizmatlaridan foydalanish uchun quyidagi kanallarga obuna bo‘ling.\n\n'
        'Obuna bo‘lgach <b>✅ Obunani tekshirish</b>ni bosing.'
    )
    if isinstance(event, CallbackQuery):
        await safe_edit(event.message, text, join_kb(channels))
        await event.answer('❌ Avval barcha majburiy kanallarga obuna bo‘ling.', show_alert=True)
    else:
        await event.answer(text, parse_mode='HTML', reply_markup=join_kb(channels))
    return False


async def show_home(message: Message, session: AsyncSession, is_edit: bool = False):
    user = await session.get(User, message.from_user.id)
    text = home_text(user)
    kb = main_kb(user.id in settings.admin_id_list)
    if is_edit:
        await safe_edit(message, text, kb)
    else:
        await message.answer(text, parse_mode='HTML', reply_markup=kb)


async def notify_order_created(bot: Bot, order: Order, user: User, extra: str = ''):
    service_icon = '⭐️' if order.service_type == 'stars' else '🎁'
    text = (
        f'<b>🆕 YANGI BUYURTMA</b>\n\n'
        f'🧾 <b>{order.order_code}</b>\n'
        f'👤 {user_label(user)}\n'
        f'🆔 <code>{user.id}</code>\n'
        f'{service_icon} <b>{order.quantity}</b>\n'
        f'🎯 {escape(order.target_username)}\n'
        f'💰 <b>{money(order.amount)}</b>\n'
        f'📌 <b>{order.status}</b>'
        f'{extra}'
    )
    from app.keyboards import admin_order_actions
    await notify_admins(bot, text, admin_order_actions(order.id))
    await notify_log(bot, text)


@router.message(CommandStart())
async def start(message: Message, bot: Bot, session: AsyncSession, state: FSMContext):
    await state.clear()
    args = message.text.split(maxsplit=1)[1] if len(message.text.split(maxsplit=1)) > 1 else ''

    if args.startswith('ref_'):
        try:
            ref_id = int(args[4:])
            if ref_id != message.from_user.id:
                already = await session.scalar(select(Referral).where(Referral.referred_id == message.from_user.id))
                if not already and await session.get(User, ref_id):
                    session.add(Referral(referrer_id=ref_id, referred_id=message.from_user.id, referral_type='contest'))
                    ref_user = await session.get(User, ref_id, with_for_update=True)
                    ref_user.referral_count += 1
                    active = await session.scalar(select(Contest).where(
                        Contest.active == True,
                        Contest.starts_at <= datetime.now(timezone.utc),
                        Contest.ends_at >= datetime.now(timezone.utc)
                    ).order_by(desc(Contest.created_at)).limit(1))
                    if active:
                        participant = await session.scalar(select(ContestParticipant).where(
                            ContestParticipant.contest_id == active.id,
                            ContestParticipant.user_id == ref_id
                        ))
                        if participant:
                            participant.referral_count += 1
                    await session.commit()
        except Exception:
            await session.rollback()

    ok, channels = await subscription_required(bot, session, message.from_user.id)
    if not ok:
        await message.answer(
            '<b>🔒 Xush kelibsiz!</b>\n\nBotdan foydalanish uchun majburiy kanallarga obuna bo‘ling:',
            parse_mode='HTML', reply_markup=join_kb(channels)
        )
        return

    if settings.start_animation_file_id:
        try:
            await message.answer_animation(
                settings.start_animation_file_id,
                caption=f'<b>🎉 Xush kelibsiz!</b>\n\n{escape(settings.bot_name)}',
                parse_mode='HTML'
            )
        except Exception:
            pass
    await show_home(message, session)


@router.callback_query(F.data == 'sub:check')
async def sub_check(call: CallbackQuery, bot: Bot, session: AsyncSession, state: FSMContext):
    await state.clear()
    ok, channels = await subscription_required(bot, session, call.from_user.id)
    if not ok:
        await call.answer('❌ Hali barcha kanallarga obuna bo‘lmagansiz.', show_alert=True)
        return
    await call.answer('✅ Obuna tasdiqlandi!')
    await show_home(call.message, session, is_edit=True)


@router.callback_query(F.data == 'flow:cancel')
async def cancel_flow_cb(call: CallbackQuery, state: FSMContext, session: AsyncSession):
    await state.clear()
    await call.answer('❌ Amal bekor qilindi.')
    await show_home(call.message, session, is_edit=True)


@router.callback_query(F.data == 'menu:home')
async def home(call: CallbackQuery, bot: Bot, session: AsyncSession, state: FSMContext):
    if not await ensure_access(call, bot, session):
        return
    await state.clear()
    await call.answer()
    await show_home(call.message, session, is_edit=True)


# -------------------- STARS --------------------

@router.callback_query(F.data == 'menu:stars')
async def stars_menu(call: CallbackQuery, bot: Bot, session: AsyncSession, state: FSMContext):
    if not await ensure_access(call, bot, session):
        return
    await state.clear()
    packages = (await session.execute(
        select(StarPackage).where(StarPackage.active == True).order_by(StarPackage.quantity)
    )).scalars().all()
    price = await stars_price(session)
    for package in packages:
        package.display_price = money(Decimal(package.quantity) * price).replace(' so‘m', ' so‘m')
    text = stars_text(price)
    kb = stars_kb(packages, await get_setting(session, 'stars_post_url', ''))
    if settings.stars_animation_file_id:
        try:
            await call.message.answer_animation(settings.stars_animation_file_id, caption=text, parse_mode='HTML', reply_markup=kb)
        except Exception:
            await safe_edit(call.message, text, kb)
    else:
        await safe_edit(call.message, text, kb)
    await call.answer()


@router.callback_query(F.data.startswith('star:p:'))
async def star_package(call: CallbackQuery, bot: Bot, session: AsyncSession, state: FSMContext):
    if not await ensure_access(call, bot, session):
        return
    package = await session.get(StarPackage, int(call.data.split(':')[-1]))
    if not package or not package.active:
        return await call.answer('❌ Ushbu paket hozir mavjud emas.', show_alert=True)
    await state.clear()
    await state.update_data(quantity=package.quantity, promo_code=None)
    await state.set_state(StarOrder.target)
    text = (
        f'<blockquote>⭐️ <b>{package.quantity} Stars</b></blockquote>\n\n'
        '🎯 Stars kimga yuboriladi?\n\n'
        '<b>@username</b> ko‘rinishida yuboring.\n\n'
        'Masalan: <code>@username</code>'
    )
    await safe_edit(call.message, text, stars_target_kb())
    await call.answer()


@router.callback_query(F.data == 'star:custom')
async def star_custom(call: CallbackQuery, bot: Bot, session: AsyncSession, state: FSMContext):
    if not await ensure_access(call, bot, session):
        return
    await state.clear()
    await state.set_state(StarOrder.quantity)
    text = (
        '<blockquote>⭐️ <b>Boshqa miqdor</b></blockquote>\n\n'
        f'Minimal: <b>{settings.min_stars}</b> Stars\n'
        'Masalan: <code>350</code>\n\n'
        'Faqat butun son kiriting.'
    )
    await safe_edit(call.message, text, cancel_flow('menu:stars'))
    await call.answer()


@router.message(StarOrder.quantity)
async def star_quantity(message: Message, state: FSMContext):
    try:
        quantity = int(message.text.strip())
    except (TypeError, ValueError):
        return await message.answer('❌ Faqat butun son kiriting. Masalan: <code>350</code>', parse_mode='HTML')
    if quantity < settings.min_stars:
        return await message.answer(f'❌ Minimal miqdor: <b>{settings.min_stars}</b> Stars', parse_mode='HTML')
    await state.update_data(quantity=quantity, promo_code=None)
    await state.set_state(StarOrder.target)
    await message.answer(
        f'<blockquote>⭐️ <b>{quantity} Stars</b></blockquote>\n\n🎯 Kimga yuboriladi? <b>@username</b> yuboring.',
        parse_mode='HTML'
    )


@router.callback_query(F.data == 'star:back:target')
async def star_back_target(call, state):
    await state.set_state(StarOrder.target)
    await call.message.answer('🎯 Username-ni <b>@username</b> ko‘rinishida yuboring.', parse_mode='HTML', reply_markup=stars_target_kb())
    await call.answer()


@router.message(StarOrder.target)
async def star_target(message: Message, state: FSMContext, session: AsyncSession):
    target = message.text.strip() if message.text else ''
    if not valid_username(target):
        return await message.answer('❌ Username <b>@username</b> ko‘rinishida bo‘lishi kerak.', parse_mode='HTML')
    data = await state.get_data()
    quantity = int(data['quantity'])
    base = await dynamic_stars_price(session, quantity)
    user = await session.get(User, message.from_user.id)
    await state.update_data(target=target, base_amount=str(base), promo_discount='0', amount=str(base))
    text = (
        '<blockquote>📋 <b>BUYURTMA PREVIEW</b></blockquote>\n\n'
        f'⭐️ <b>Stars:</b> {quantity}\n'
        f'🎯 <b>Kimga:</b> {escape(target)}\n'
        f'💰 <b>Narx:</b> {money(base)}\n'
        f'💳 <b>Balans:</b> {money(user.balance)}\n'
        '🎟 <b>Promo:</b> —\n\n'
        'Hammasi to‘g‘ri bo‘lsa tasdiqlang.'
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [btn('✅ Tasdiqlash', 'star:confirm', 'success'), btn('🎟 Promo-kod', 'star:promo', 'primary')],
        [btn('⬅️ Username', 'star:back:target', 'primary'), btn('❌ Bekor qilish', 'flow:cancel', 'danger')],
        [btn('🏠 Bosh menyu', 'menu:home', 'primary')]
    ])
    await state.set_state(StarOrder.preview)
    await message.answer(text, parse_mode='HTML', reply_markup=kb)


@router.callback_query(F.data == 'star:promo')
async def star_promo(call, state):
    await state.set_state(StarOrder.promo)
    await call.message.edit_text(
        '<blockquote>🎟 <b>Promo-kod</b></blockquote>\n\nPromo-kodni yuboring yoki <b>0</b> deb yozib o‘tkazib yuboring.',
        parse_mode='HTML', reply_markup=cancel_flow('star:back:preview')
    )
    await call.answer()


@router.callback_query(F.data == 'star:back:preview')
async def star_back_preview(call, state, session):
    data = await state.get_data()
    if not data.get('target'):
        return await call.answer('❌ Preview topilmadi.', show_alert=True)
    await state.set_state(StarOrder.preview)
    user = await session.get(User, call.from_user.id)
    base = Decimal(data['base_amount'])
    discount = Decimal(data.get('promo_discount', '0'))
    amount = max(Decimal('0'), base - discount)
    await state.update_data(amount=str(amount))
    text = (
        '<blockquote>📋 <b>BUYURTMA PREVIEW</b></blockquote>\n\n'
        f'⭐️ <b>Stars:</b> {data["quantity"]}\n'
        f'🎯 <b>Kimga:</b> {escape(data["target"])}\n'
        f'💰 <b>Narx:</b> {money(amount)}\n'
        f'💳 <b>Balans:</b> {money(user.balance)}\n'
        f'🎟 <b>Promo:</b> {escape(data.get("promo_code") or "—")}'
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [btn('✅ Tasdiqlash', 'star:confirm', 'success'), btn('🎟 Promo-kod', 'star:promo', 'primary')],
        [btn('⬅️ Username', 'star:back:target', 'primary'), btn('❌ Bekor qilish', 'flow:cancel', 'danger')],
    ])
    await safe_edit(call.message, text, kb)
    await call.answer()


@router.message(StarOrder.promo)
async def star_promo_input(message: Message, state: FSMContext, session: AsyncSession):
    code = message.text.strip().upper()
    if code == '0':
        await state.update_data(promo_code=None, promo_discount='0')
        await message.answer('✅ Promo o‘tkazib yuborildi.', parse_mode='HTML')
        return await state.set_state(StarOrder.preview)
    data = await state.get_data()
    try:
        discount, promo = await calculate_promo(session, message.from_user.id, Decimal(data['base_amount']), code)
    except ValueError as exc:
        msg = {
            'PROMO_INVALID': '❌ Promo-kod yaroqsiz, muddati tugagan yoki limiti to‘lgan.',
            'PROMO_USED': '❌ Siz bu promo-koddan avval foydalangansiz.'
        }.get(str(exc), '❌ Promo-kodni tekshirib qayta urinib ko‘ring.')
        return await message.answer(msg)
    await state.update_data(promo_code=promo.code, promo_discount=str(discount), amount=str(Decimal(data['base_amount']) - discount))
    await state.set_state(StarOrder.preview)
    await message.answer(f'✅ Promo qo‘llandi: <b>-{money(discount)}</b>', parse_mode='HTML')


@router.callback_query(F.data == 'star:confirm')
async def star_confirm(call: CallbackQuery, bot: Bot, session: AsyncSession, state: FSMContext):
    if not await ensure_access(call, bot, session):
        return
    data = await state.get_data()
    if not data.get('target'):
        return await call.answer('❌ Buyurtma ma’lumotlari eskirgan. Qaytadan boshlang.', show_alert=True)
    quantity = int(data['quantity'])
    base = await dynamic_stars_price(session, quantity)
    promo_code = data.get('promo_code')
    discount = Decimal('0')
    if promo_code:
        try:
            discount, _ = await calculate_promo(session, call.from_user.id, base, promo_code)
        except ValueError:
            await state.update_data(promo_code=None, promo_discount='0', amount=str(base))
            return await call.answer('⚠️ Promo-kod endi ishlamaydi. Preview yangilandi.', show_alert=True)
    amount = max(Decimal('0'), base - discount)
    user = await session.get(User, call.from_user.id)
    if user.balance < amount:
        await state.clear()
        await safe_edit(call.message,
            f'<b>❌ Hisobda yetarli mablag‘ yo‘q.</b>\n\nKerak: {money(amount)}\nBalans: {money(user.balance)}',
            InlineKeyboardMarkup(inline_keyboard=[[btn('💳 Hisobni to‘ldirish', 'menu:topup', 'success')], [btn('🏠 Bosh menyu', 'menu:home', 'primary')]])
        )
        return await call.answer('❌ Balans yetarli emas.', show_alert=True)
    try:
        order = await create_order(
            session, user_id=user.id, service_type='stars', quantity=quantity,
            target_username=data['target'], amount=amount, unit_price=await stars_price(session),
            promo_discount=discount, promo_code=promo_code, idempotency_key=f'stars:{user.id}:{call.message.message_id}:{quantity}:{data["target"]}'
        )
    except RuntimeError:
        return await call.answer('⏳ Operatsiya davom etmoqda. Bir necha soniya kuting.', show_alert=True)
    except ValueError as exc:
        if str(exc) == 'INSUFFICIENT_BALANCE':
            return await call.answer('❌ Balans yetarli emas.', show_alert=True)
        raise
    await state.clear()
    await notify_order_created(bot, order, user, f'\n🎟 Promo: {escape(promo_code or "—")}')
    await safe_edit(call.message,
        f'<blockquote>✅ <b>BUYURTMA QABUL QILINDI</b></blockquote>\n\n'
        f'🧾 <b>{order.order_code}</b>\n'
        f'⭐️ <b>{order.quantity} Stars</b>\n'
        f'🎯 {escape(order.target_username)}\n'
        f'💰 <b>{money(order.amount)}</b>\n\n'
        '🔵 <b>Admin tomonidan bajarilishi kutilmoqda.</b>\n'
        '📩 Bajarilgach elektron chek yuboriladi.',
        back_menu()
    )
    await call.answer('✅ Buyurtma yaratildi!')


# -------------------- GIFTS --------------------

async def load_gifts(session: AsyncSession):
    gifts = (await session.execute(select(Gift).where(Gift.active == True).order_by(Gift.sort_order, Gift.stars_value, Gift.id))).scalars().all()
    price = await stars_price(session)
    for gift in gifts:
        gift.display_price = money(Decimal(gift.stars_value) * price)
    return gifts


@router.callback_query(F.data == 'menu:gifts')
async def gifts(call: CallbackQuery, bot: Bot, session: AsyncSession, state: FSMContext):
    if not await ensure_access(call, bot, session):
        return
    await state.clear()
    gift_items = await load_gifts(session)
    if not gift_items:
        return await safe_edit(call.message, '<b>🎁 Hozircha giftlar mavjud emas.</b>', back_menu())
    text = gift_text()
    kb = gift_kb(gift_items, page=0, page_size=20, has_next=len(gift_items) > 20)
    if settings.gift_animation_file_id:
        try:
            await call.message.answer_animation(settings.gift_animation_file_id, caption=text, parse_mode='HTML', reply_markup=kb)
        except Exception:
            await safe_edit(call.message, text, kb)
    else:
        await safe_edit(call.message, text, kb)
    await call.answer()


@router.callback_query(F.data.startswith('gift:page:'))
async def gift_page(call, bot: Bot, session: AsyncSession):
    if not await ensure_access(call, bot, session):
        return
    page = max(0, int(call.data.split(':')[-1]))
    gift_items = await load_gifts(session)
    pages = max(1, (len(gift_items) + 19) // 20)
    page = min(page, pages - 1)
    await safe_edit(call.message, gift_text(), gift_kb(gift_items, page=page, page_size=20, has_prev=page > 0, has_next=page < pages - 1))
    await call.answer()


@router.callback_query(F.data.startswith('gift:p:'))
async def gift_pick(call: CallbackQuery, bot: Bot, session: AsyncSession, state: FSMContext):
    if not await ensure_access(call, bot, session):
        return
    gift = await session.get(Gift, int(call.data.split(':')[-1]))
    if not gift or not gift.active:
        return await call.answer('❌ Bu gift hozir mavjud emas.', show_alert=True)
    price = await stars_price(session)
    total = Decimal(gift.stars_value) * price
    await state.clear()
    await state.update_data(gift_id=gift.id, gift_name=gift.name, gift_stars=gift.stars_value, promo_code=None, base_amount=str(total))
    await state.set_state(GiftOrder.target)
    text = (
        f'<blockquote>{gift.emoji} <b>{escape(gift.name)}</b> • {gift.stars_value} Stars • {money(total)}</blockquote>\n\n'
        '🎯 <b>Kimga yuboriladi?</b>\n\n@username ko‘rinishida yuboring.'
    )
    await safe_edit(call.message, text, cancel_flow('menu:gifts'))
    await call.answer()


@router.message(GiftOrder.target)
async def gift_target(message: Message, state: FSMContext):
    target = message.text.strip() if message.text else ''
    if not valid_username(target):
        return await message.answer('❌ Username <b>@username</b> ko‘rinishida bo‘lishi kerak.', parse_mode='HTML')
    await state.update_data(target=target)
    await state.set_state(GiftOrder.delivery_mode)
    await message.answer('<blockquote>🎁 <b>Qanday yuborilsin?</b></blockquote>\n\nUsulni tanlang:', parse_mode='HTML', reply_markup=gift_mode_kb())


@router.callback_query(F.data == 'gift:back:target')
async def gift_back_target(call, state):
    await state.set_state(GiftOrder.target)
    await call.message.answer('🎯 @username yuboring:', reply_markup=cancel_flow('menu:gifts'))
    await call.answer()


@router.callback_query(F.data == 'gift:m:anonymous')
async def gift_mode_anon(call, state):
    await state.update_data(delivery_mode='anonymous')
    await state.set_state(GiftOrder.comment)
    await call.message.edit_text('<blockquote>🕶 <b>Anonim yuborish</b></blockquote>\n\n📝 Giftga izoh yozing yoki izohsiz yuboring.', parse_mode='HTML', reply_markup=gift_comment_kb())
    await call.answer('🕶 Anonim')


@router.callback_query(F.data == 'gift:m:profile')
async def gift_mode_profile(call, state):
    await state.update_data(delivery_mode='profile')
    await state.set_state(GiftOrder.comment)
    await call.message.edit_text('<blockquote>👤 <b>Profil bilan yuborish</b></blockquote>\n\n📝 Giftga izoh yozing yoki izohsiz yuboring.', parse_mode='HTML', reply_markup=gift_comment_kb())
    await call.answer('👤 Profil bilan')


@router.callback_query(F.data == 'gift:back:mode')
async def gift_back_mode(call, state):
    await state.set_state(GiftOrder.delivery_mode)
    await call.message.edit_text('<blockquote>🎁 <b>Qanday yuborilsin?</b></blockquote>', parse_mode='HTML', reply_markup=gift_mode_kb())
    await call.answer()


async def send_gift_preview(event, bot, session, state):
    data = await state.get_data()
    user = await session.get(User, event.from_user.id)
    price = await stars_price(session)
    base = Decimal(data['gift_stars']) * price
    discount = Decimal(data.get('promo_discount', '0'))
    amount = max(Decimal('0'), base - discount)
    await state.update_data(base_amount=str(base), amount=str(amount), unit_price=str(price))
    await state.set_state(GiftOrder.preview)
    mode = '🕶 Anonim' if data['delivery_mode'] == 'anonymous' else '👤 Profil bilan'
    text = (
        '<blockquote>📋 <b>GIFT BUYURTMA</b></blockquote>\n\n'
        f'{data["gift_name"]} • <b>{data["gift_stars"]} Stars</b>\n'
        f'🎯 <b>Kimga:</b> {escape(data["target"])}\n'
        f'📮 <b>Usul:</b> {mode}\n'
        f'📝 <b>Izoh:</b> {escape(data.get("comment") or "Izohsiz")}\n'
        f'💰 <b>Narx:</b> {money(amount)}\n'
        f'💳 <b>Balans:</b> {money(user.balance)}\n'
        f'🎟 <b>Promo:</b> {escape(data.get("promo_code") or "—")}\n'
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [btn('✅ Tasdiqlash', 'gift:confirm', 'success'), btn('🎟 Promo-kod', 'gift:promo', 'primary')],
        [btn('⬅️ Tahrirlash', 'gift:back:mode', 'primary'), btn('❌ Bekor qilish', 'flow:cancel', 'danger')],
        [btn('🏠 Bosh menyu', 'menu:home', 'primary')]
    ])
    if isinstance(event, CallbackQuery):
        await safe_edit(event.message, text, kb)
        await event.answer()
    else:
        await event.answer(text, parse_mode='HTML', reply_markup=kb)


@router.callback_query(F.data == 'gift:no_comment')
async def gift_no_comment(call, bot, session, state):
    await state.update_data(comment='')
    await send_gift_preview(call, bot, session, state)


@router.message(GiftOrder.comment)
async def gift_comment(message: Message, bot: Bot, session: AsyncSession, state: FSMContext):
    comment = (message.text or '').strip()
    if len(comment) > 500:
        return await message.answer('❌ Izoh 500 belgidan oshmasin.')
    await state.update_data(comment=comment)
    await send_gift_preview(message, bot, session, state)


@router.callback_query(F.data == 'gift:promo')
async def gift_promo(call, state):
    await state.set_state(GiftOrder.promo)
    await call.message.edit_text('<blockquote>🎟 <b>Promo-kod</b></blockquote>\n\nPromo-kodni yuboring yoki <b>0</b> deb yozing.', parse_mode='HTML', reply_markup=cancel_flow('gift:back:preview'))
    await call.answer()


@router.callback_query(F.data == 'gift:back:preview')
async def gift_back_preview(call, bot, session, state):
    await send_gift_preview(call, bot, session, state)


@router.message(GiftOrder.promo)
async def gift_promo_input(message: Message, state: FSMContext, session: AsyncSession):
    code = message.text.strip().upper()
    if code == '0':
        await state.update_data(promo_code=None, promo_discount='0')
        await state.set_state(GiftOrder.preview)
        return await message.answer('✅ Promo o‘tkazib yuborildi.')
    data = await state.get_data()
    try:
        discount, promo = await calculate_promo(session, message.from_user.id, Decimal(data['base_amount']), code)
    except ValueError as exc:
        msg = '❌ Promo-kod yaroqsiz.' if str(exc) == 'PROMO_INVALID' else '❌ Bu promo-koddan avval foydalangansiz.'
        return await message.answer(msg)
    await state.update_data(promo_code=promo.code, promo_discount=str(discount), amount=str(Decimal(data['base_amount']) - discount))
    await state.set_state(GiftOrder.preview)
    await message.answer(f'✅ Promo qo‘llandi: <b>-{money(discount)}</b>', parse_mode='HTML')


@router.callback_query(F.data == 'gift:confirm')
async def gift_confirm(call: CallbackQuery, bot: Bot, session: AsyncSession, state: FSMContext):
    if not await ensure_access(call, bot, session):
        return
    data = await state.get_data()
    if not data.get('gift_id') or not data.get('target'):
        return await call.answer('❌ Buyurtma eskirgan. Qaytadan boshlang.', show_alert=True)
    price = await stars_price(session)
    base = Decimal(data['gift_stars']) * price
    discount = Decimal('0')
    promo_code = data.get('promo_code')
    if promo_code:
        try:
            discount, _ = await calculate_promo(session, call.from_user.id, base, promo_code)
        except ValueError:
            await state.update_data(promo_code=None, promo_discount='0', amount=str(base))
            return await call.answer('⚠️ Promo-kod endi ishlamaydi. Preview yangilandi.', show_alert=True)
    amount = max(Decimal('0'), base - discount)
    user = await session.get(User, call.from_user.id)
    if user.balance < amount:
        await state.clear()
        await safe_edit(call.message, f'<b>❌ Mablag‘ yetarli emas.</b>\n\nKerak: {money(amount)}\nBalans: {money(user.balance)}', InlineKeyboardMarkup(inline_keyboard=[[btn('💳 Hisobni to‘ldirish', 'menu:topup', 'success')], [btn('🏠 Bosh menyu', 'menu:home', 'primary')]]))
        return await call.answer('❌ Balans yetarli emas.', show_alert=True)
    try:
        order = await create_order(
            session, user_id=user.id, service_type='gift', quantity=int(data['gift_stars']),
            target_username=data['target'], amount=amount, unit_price=price,
            gift_id=int(data['gift_id']), promo_discount=discount, promo_code=promo_code,
            delivery_mode=data.get('delivery_mode'), comment=data.get('comment'),
            idempotency_key=f'gift:{user.id}:{call.message.message_id}:{data["gift_id"]}:{data["target"]}'
        )
    except RuntimeError:
        return await call.answer('⏳ Operatsiya davom etmoqda. Bir necha soniya kuting.', show_alert=True)
    except ValueError as exc:
        if str(exc) == 'INSUFFICIENT_BALANCE':
            return await call.answer('❌ Balans yetarli emas.', show_alert=True)
        raise
    await state.clear()
    extra = f'\n🎁 <b>Gift:</b> {escape(data["gift_name"])}\n📮 <b>Usul:</b> {escape(data.get("delivery_mode") or "—")}'
    await notify_order_created(bot, order, user, extra)
    await safe_edit(call.message,
        f'<blockquote>✅ <b>GIFT BUYURTMANGIZ QABUL QILINDI</b></blockquote>\n\n'
        f'🧾 <b>{order.order_code}</b>\n'
        f'🎁 {escape(data["gift_name"])}\n'
        f'🎯 {escape(order.target_username)}\n'
        f'💰 <b>{money(order.amount)}</b>\n\n'
        '🔵 <b>Admin tomonidan bajarilishi kutilmoqda.</b>', back_menu())
    await call.answer('✅ Gift buyurtmasi yaratildi!')


# -------------------- TOP UP --------------------

@router.callback_query(F.data == 'menu:topup')
async def topup(call: CallbackQuery, bot: Bot, session: AsyncSession, state: FSMContext):
    if not await ensure_access(call, bot, session):
        return
    await state.clear()
    await state.set_state(TopUp.amount)
    text = (
        '<blockquote>💳 <b>Hisob to‘ldirish</b></blockquote>\n\n'
        f'📉 Minimal: <b>{money(settings.min_topup)}</b>\n'
        f'📈 Maksimal: <b>{money(settings.max_topup)}</b>\n\n'
        'To‘ldirmoqchi bo‘lgan summangizni kiriting.'
    )
    await safe_edit(call.message, text, cancel_flow('menu:home'))
    await call.answer()


@router.message(TopUp.amount)
async def topup_amount(message: Message, state: FSMContext, session: AsyncSession):
    try:
        amount = Decimal(message.text.replace(' ', '').replace(',', '.')).quantize(Decimal('0.01'))
    except (InvalidOperation, AttributeError):
        return await message.answer('❌ Summani to‘g‘ri kiriting. Masalan: <code>100000</code>', parse_mode='HTML')
    if amount < Decimal(settings.min_topup) or amount > Decimal(settings.max_topup):
        return await message.answer(f'❌ Ruxsat etilgan oraliq: {money(settings.min_topup)} — {money(settings.max_topup)}')
    card = await get_setting(session, 'payment_card', 'Karta sozlanmagan')
    owner = await get_setting(session, 'payment_owner', '—')
    note = await get_setting(session, 'payment_note', '—')
    await state.update_data(amount=str(amount))
    await state.set_state(TopUp.receipt)
    text = (
        '<blockquote>💳 <b>TO‘LOV MA’LUMOTLARI</b></blockquote>\n\n'
        f'💰 <b>Summa:</b> {money(amount)}\n'
        f'💳 <b>Karta:</b> <code>{escape(card)}</code>\n'
        f'👤 <b>Egasi:</b> {escape(owner)}\n'
        f'📝 <b>Izoh:</b> {escape(note)}\n\n'
        '1️⃣ To‘lovni amalga oshiring.\n'
        '2️⃣ Chek rasmini yuboring.\n'
        '3️⃣ Admin tekshiradi.\n\n'
        '⚠️ Soxta yoki takroriy cheklar qabul qilinmaydi.'
    )
    await message.answer(text, parse_mode='HTML', reply_markup=cancel_flow('menu:topup'))


@router.message(TopUp.receipt, F.photo)
async def topup_receipt(message: Message, state: FSMContext, session: AsyncSession, bot: Bot):
    data = await state.get_data()
    amount = Decimal(data['amount'])
    file_id = message.photo[-1].file_id
    duplicate = await session.scalar(select(Payment).where(Payment.receipt_file_id == file_id))
    if duplicate:
        return await message.answer('⚠️ Bu chek allaqachon tizimga yuborilgan yoki ko‘rib chiqilmoqda.')
    now = datetime.now(timezone.utc)
    code = f'PAY-{now:%Y%m%d}-{now:%H%M%S}-{message.from_user.id % 10000:04d}'
    payment = Payment(payment_code=code, user_id=message.from_user.id, amount=amount, receipt_file_id=file_id, risk_level='LOW')
    session.add(payment)
    await session.commit()
    await session.refresh(payment)
    await state.clear()
    text = (
        '<b>🆕 YANGI TO‘LOV</b>\n\n'
        f'💳 <b>{payment.payment_code}</b>\n'
        f'👤 User ID: <code>{message.from_user.id}</code>\n'
        f'💰 Summa: <b>{money(amount)}</b>\n'
        '🟢 Risk: <b>LOW</b>\n\n'
        '🔎 Admin tekshirishi kutilmoqda.'
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [btn('👁 Ko‘rish', f'admin:payment:view:{payment.id}', 'primary')],
        [btn('✅ Tasdiqlash', f'admin:payment:approve:{payment.id}', 'success'), btn('❌ Rad etish', f'admin:payment:reject:{payment.id}', 'danger')]
    ])
    await notify_admins(bot, text, kb, file_id)
    await notify_log(bot, text)
    await message.answer(
        f'<blockquote>✅ <b>Chek qabul qilindi</b></blockquote>\n\n'
        f'💳 {payment.payment_code}\n💰 {money(amount)}\n\n🔎 Admin tekshirishi kutilmoqda.',
        parse_mode='HTML', reply_markup=back_menu()
    )


@router.message(TopUp.receipt)
async def topup_receipt_invalid(message: Message):
    await message.answer('📸 Chekni <b>rasm</b> qilib yuboring.', parse_mode='HTML')


# -------------------- PROFILE --------------------

@router.callback_query(F.data == 'menu:profile')
async def profile(call: CallbackQuery, bot: Bot, session: AsyncSession):
    if not await ensure_access(call, bot, session):
        return
    user = await session.get(User, call.from_user.id)
    count = await session.scalar(select(func.count(Order.id)).where(Order.user_id == user.id)) or 0
    text = (
        '<blockquote>👤 <b>PROFILIM</b></blockquote>\n\n'
        f'🆔 ID: <code>{user.id}</code>\n'
        f'👤 Username: {escape("@" + user.username) if user.username else "—"}\n'
        f'🧑 Ism: {escape(user.first_name or "—")}\n'
        f'💰 Balans: <b>{money(user.balance)}</b>\n'
        f'🎁 Cashback: <b>{money(user.cashback_balance)}</b>\n'
        f'👥 Referral: <b>{user.referral_count}</b>\n'
        f'📦 Buyurtmalar: <b>{count}</b>\n'
        f'📅 Ro‘yxatdan o‘tgan: {user.created_at:%d.%m.%Y}\n'
        f'🕒 Faollik: {user.last_active_at:%d.%m.%Y %H:%M}'
    )
    await safe_edit(call.message, text, profile_kb())
    await call.answer()


@router.callback_query(F.data == 'profile:balance')
async def profile_balance(call, bot, session):
    if not await ensure_access(call, bot, session): return
    user = await session.get(User, call.from_user.id)
    text = f'<blockquote>💰 <b>HISOBIM</b></blockquote>\n\n💰 Asosiy balans: <b>{money(user.balance)}</b>\n🎁 Cashback: <b>{money(user.cashback_balance)}</b>'
    await safe_edit(call.message, text, back_menu()); await call.answer()


@router.callback_query(F.data == 'profile:orders')
async def profile_orders(call, bot, session):
    if not await ensure_access(call, bot, session): return
    orders = (await session.execute(select(Order).where(Order.user_id == call.from_user.id).order_by(desc(Order.created_at)).limit(10))).scalars().all()
    rows = []
    for order in orders:
        icon = '⭐️' if order.service_type == 'stars' else '🎁'
        rows.append([btn(f'{icon} {order.order_code[-8:]} • {money(order.amount)}', f'user:order:{order.id}', 'primary')])
    if not rows:
        text = '<blockquote>📦 <b>BUYURTMALARIM</b></blockquote>\n\nHozircha buyurtma yo‘q.'
        kb = back_menu()
    else:
        text = '<blockquote>📦 <b>BUYURTMALARIM</b></blockquote>\n\nOxirgi 10 ta buyurtma:'
        rows.append([btn('🏠 Bosh menyu', 'menu:home', 'primary')])
        kb = InlineKeyboardMarkup(inline_keyboard=rows)
    await safe_edit(call.message, text, kb); await call.answer()


@router.callback_query(F.data.startswith('user:order:'))
async def user_order_detail(call, bot, session):
    if not await ensure_access(call, bot, session): return
    order = await session.get(Order, int(call.data.split(':')[-1]))
    if not order or order.user_id != call.from_user.id:
        return await call.answer('❌ Buyurtma topilmadi.', show_alert=True)
    icon = '⭐️' if order.service_type == 'stars' else '🎁'
    text = (
        f'<blockquote>🧾 <b>{order.order_code}</b></blockquote>\n\n'
        f'{icon} Xizmat: <b>{order.service_type.upper()}</b>\n'
        f'🔢 Miqdor: <b>{order.quantity}</b>\n'
        f'🎯 Target: <b>{escape(order.target_username)}</b>\n'
        f'💰 Summa: <b>{money(order.amount)}</b>\n'
        f'📌 Status: <b>{order.status}</b>\n'
        f'🕒 Sana: {order.created_at:%d.%m.%Y %H:%M}'
    )
    await safe_edit(call.message, text, InlineKeyboardMarkup(inline_keyboard=[[btn('⬅️ Buyurtmalarim', 'profile:orders', 'primary')], [btn('🏠 Bosh menyu', 'menu:home', 'primary')]]))
    await call.answer()


@router.callback_query(F.data == 'profile:cashback')
async def profile_cashback(call, bot, session):
    if not await ensure_access(call, bot, session): return
    user = await session.get(User, call.from_user.id)
    rows = (await session.execute(select(LedgerEntry).where(
        LedgerEntry.user_id == user.id, LedgerEntry.entry_type == 'CASHBACK'
    ).order_by(desc(LedgerEntry.created_at)).limit(10))).scalars().all()
    history = '\n'.join([f'➕ {money(x.amount)} • {x.created_at:%d.%m.%Y}' for x in rows]) or 'Hali cashback tarixi yo‘q.'
    await safe_edit(call.message, f'<blockquote>🎁 <b>CASHBACK</b></blockquote>\n\nMavjud: <b>{money(user.cashback_balance)}</b>\n\n{history}', back_menu())
    await call.answer()


@router.callback_query(F.data == 'profile:referral')
async def profile_referral(call, bot, session):
    if not await ensure_access(call, bot, session): return
    user = await session.get(User, call.from_user.id)
    link = f'https://t.me/{settings.public_bot_username}?start=ref_{user.id}' if settings.public_bot_username else 'PUBLIC_BOT_USERNAME sozlanmagan'
    text = (
        '<blockquote>👥 <b>REFERRAL</b></blockquote>\n\n'
        f'Taklif qilganlar: <b>{user.referral_count}</b>\n'
        f'🎁 Referral bonusi: <b>{money(settings.referral_bonus)}</b>\n\n'
        f'🔗 <code>{escape(link)}</code>'
    )
    await safe_edit(call.message, text, back_menu()); await call.answer()


# -------------------- PROMO --------------------

@router.callback_query(F.data == 'menu:promo')
async def promo_start(call: CallbackQuery, bot: Bot, session: AsyncSession, state: FSMContext):
    if not await ensure_access(call, bot, session): return
    await state.clear(); await state.set_state(Promo.code)
    await safe_edit(call.message, '<blockquote>🎟 <b>PROMO-KOD</b></blockquote>\n\nPromo-kodni yuboring:', promo_kb())
    await call.answer()


@router.message(Promo.code)
async def promo_apply(message: Message, state: FSMContext, session: AsyncSession):
    code = message.text.strip().upper()
    promo = await session.scalar(select(PromoCode).where(PromoCode.code == code, PromoCode.active == True))
    if not promo or promo.uses >= promo.max_uses:
        return await message.answer('❌ Promo-kod yaroqsiz yoki limiti tugagan.')
    used = await session.scalar(select(PromoUse).where(PromoUse.promo_id == promo.id, PromoUse.user_id == message.from_user.id))
    if used:
        return await message.answer('❌ Bu promo-koddan oldin foydalangansiz.')
    await state.clear()
    discount_text = f'{promo.value}%' if promo.discount_type == 'percent' else money(promo.value)
    await message.answer(f'✅ <b>{escape(code)}</b> faol. Chegirma: <b>{discount_text}</b>\n\nEndi Stars yoki Gift buyurtmasida promo-kodni qo‘llashingiz mumkin.', parse_mode='HTML', reply_markup=back_menu())


# -------------------- CONTEST --------------------

async def active_contest(session: AsyncSession):
    now = datetime.now(timezone.utc)
    return await session.scalar(select(Contest).where(
        Contest.active == True, Contest.starts_at <= now, Contest.ends_at >= now
    ).order_by(desc(Contest.created_at)).limit(1))


@router.callback_query(F.data == 'menu:contest')
async def contest_menu(call, bot, session):
    if not await ensure_access(call, bot, session): return
    contest = await active_contest(session)
    if not contest:
        return await safe_edit(call.message, '<blockquote>🏆 <b>KONKURS</b></blockquote>\n\nHozircha aktiv konkurs mavjud emas.', contest_menu_kb(False))
    remaining = contest.ends_at - datetime.now(timezone.utc)
    hours = max(0, int(remaining.total_seconds() // 3600))
    text = (
        f'<blockquote>🏆 <b>{escape(contest.title)}</b></blockquote>\n\n'
        f'📝 {escape(contest.description)}\n\n'
        f'🎁 <b>Sovrin:</b> {escape(contest.prize)}\n'
        f'⏳ <b>Qolgan vaqt:</b> {hours} soat\n'
        f'👑 <b>G‘oliblar:</b> {contest.winners_count}'
    )
    await safe_edit(call.message, text, contest_menu_kb(True)); await call.answer()


@router.callback_query(F.data == 'contest:join')
async def contest_join(call, bot, session):
    if not await ensure_access(call, bot, session): return
    contest = await active_contest(session)
    if not contest:
        return await call.answer('❌ Aktiv konkurs yo‘q.', show_alert=True)
    participant = await session.scalar(select(ContestParticipant).where(
        ContestParticipant.contest_id == contest.id, ContestParticipant.user_id == call.from_user.id
    ))
    if not participant:
        participant = ContestParticipant(contest_id=contest.id, user_id=call.from_user.id, referral_count=0)
        session.add(participant); await session.commit()
    link = f'https://t.me/{settings.public_bot_username}?start=ref_{call.from_user.id}' if settings.public_bot_username else 'Bot username sozlanmagan'
    text = (
        f'<blockquote>🏆 <b>{escape(contest.title)}</b></blockquote>\n\n'
        f'✅ Siz konkurs ishtirokchisisiz.\n'
        f'👥 Siz olib kelganlar: <b>{participant.referral_count}</b>\n\n'
        f'🔗 <code>{escape(link)}</code>\n\n'
        '🔔 Kim shu havola orqali kirsa, valid referral sifatida hisoblanadi.'
    )
    await safe_edit(call.message, text, contest_menu_kb(True)); await call.answer('🏆 Konkursga qo‘shildingiz!')


@router.callback_query(F.data == 'contest:leaders')
async def contest_leaders(call, bot, session):
    if not await ensure_access(call, bot, session): return
    contest = await active_contest(session)
    if not contest:
        return await call.answer('❌ Aktiv konkurs yo‘q.', show_alert=True)
    rows = (await session.execute(select(ContestParticipant).where(
        ContestParticipant.contest_id == contest.id
    ).order_by(desc(ContestParticipant.referral_count), ContestParticipant.joined_at).limit(20))).scalars().all()
    lines = [f'<blockquote>🏆 <b>{escape(contest.title)} — TOP 20</b></blockquote>', '']
    for index, participant in enumerate(rows, 1):
        user = await session.get(User, participant.user_id)
        name = f'@{user.username}' if user and user.username else str(participant.user_id)
        medal = '🥇' if index == 1 else '🥈' if index == 2 else '🥉' if index == 3 else f'{index}.'
        lines.append(f'{medal} {escape(name)} — <b>{participant.referral_count}</b>')
    await safe_edit(call.message, '\n'.join(lines), contest_menu_kb(True)); await call.answer()


# -------------------- SUPPORT --------------------

@router.callback_query(F.data == 'menu:support')
async def support(call, bot, session, state):
    if not await ensure_access(call, bot, session): return
    await state.clear(); await state.set_state(Support.message)
    await safe_edit(call.message, '<blockquote>💬 <b>ADAMGA HABAR</b></blockquote>\n\nSavol yoki muammoingizni yozing. Ticket avtomatik ochiladi.', cancel_flow('menu:home'))
    await call.answer()


@router.message(Support.message)
async def support_message(message: Message, state: FSMContext, session: AsyncSession, bot: Bot):
    text_input = (message.text or message.caption or '').strip()
    if not text_input:
        return await message.answer('✍️ Habar matnini yuboring.')
    code = f'TKT-{datetime.now(timezone.utc):%Y%m%d}-{message.from_user.id % 100000:05d}'
    existing = await session.scalar(select(Ticket).where(Ticket.user_id == message.from_user.id, Ticket.status.in_(['OPEN', 'WAITING'])))
    if existing:
        existing.subject = text_input[:255]
        ticket = existing
    else:
        ticket = Ticket(ticket_code=code, user_id=message.from_user.id, subject=text_input[:255], status='OPEN')
        session.add(ticket)
    await session.commit(); await state.clear()
    admin_text = f'<blockquote>💬 <b>YANGI TICKET</b></blockquote>\n\n🧾 <code>{ticket.ticket_code}</code>\n👤 User: <code>{message.from_user.id}</code>\n\n{escape(text_input[:3000])}'
    await notify_admins(bot, admin_text)
    await notify_log(bot, admin_text)
    await message.answer(f'✅ Ticket qabul qilindi: <code>{ticket.ticket_code}</code>\n\nAdmin javobi kutilmoqda.', parse_mode='HTML', reply_markup=back_menu())
