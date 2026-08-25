from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone
from html import escape
from aiogram import Router, F, Bot
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup
from sqlalchemy import select, desc, func, and_
from app.config import settings
from app.db import Order, Payment, User, StarPackage, Gift, Setting, Contest, AuditLog, LedgerEntry
from app.keyboards import admin_home, btn, back_menu, admin_order_actions
from app.states import AdminPrice, AdminGift, AdminCRM, AdminBroadcast, AdminSettings
from app.services.core import stars_price, ledger, add_audit, set_setting, quantize_money
from app.notifications import notify_log, public_feed, notify_admins
from app.receipts import make_receipt
from app.utils.text import money, user_label

router = Router()


def admin_only(event):
    return event.from_user.id in settings.admin_id_list


def admin_guard(event):
    return admin_only(event)


async def setting(session, key, default='—'):
    item = await session.get(Setting, key)
    return item.value if item else default


@router.callback_query(F.data == 'admin:home')
async def admin_home_cb(call, session):
    if not admin_guard(call): return await call.answer('⛔️ Ruxsat yo‘q.', show_alert=True)
    pending_orders = await session.scalar(select(func.count(Order.id)).where(Order.status.in_(['PENDING', 'PROCESSING']))) or 0
    pending_payments = await session.scalar(select(func.count(Payment.id)).where(Payment.status == 'PENDING')) or 0
    text = (
        '<blockquote>🛠 <b>ADMIN PANEL</b></blockquote>\n\n'
        f'📦 Kutilayotgan buyurtmalar: <b>{pending_orders}</b>\n'
        f'💳 Kutilayotgan to‘lovlar: <b>{pending_payments}</b>\n\n'
        '🔐 Barcha moliyaviy va order operatsiyalari auditga yoziladi.'
    )
    await call.message.edit_text(text, parse_mode='HTML', reply_markup=admin_home()); await call.answer()


@router.callback_query(F.data == 'admin:orders')
async def admin_orders(call, session):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    orders = (await session.execute(select(Order).order_by(desc(Order.created_at)).limit(25))).scalars().all()
    rows = []
    filters = [
        btn('🟡 PENDING', 'admin:orders:status:PENDING', 'primary'),
        btn('🔵 PROCESSING', 'admin:orders:status:PROCESSING', 'primary'),
        btn('✅ DONE', 'admin:orders:status:COMPLETED', 'success'),
    ]
    rows.append(filters)
    for order in orders:
        icon = '⭐️' if order.service_type == 'stars' else '🎁'
        rows.append([btn(f'{icon} {order.order_code[-8:]} • {money(order.amount)} • {order.status}', f'admin:order:view:{order.id}', 'primary')])
    rows.append([btn('🛠 Admin panel', 'admin:home', 'primary')])
    await call.message.edit_text('<blockquote>📦 <b>BUYURTMALAR</b></blockquote>\n\nOxirgi 25 ta order:', parse_mode='HTML', reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)); await call.answer()


@router.callback_query(F.data.startswith('admin:orders:status:'))
async def admin_orders_status(call, session):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    status = call.data.split(':')[-1]
    orders = (await session.execute(select(Order).where(Order.status == status).order_by(desc(Order.created_at)).limit(25))).scalars().all()
    rows = []
    for order in orders:
        icon = '⭐️' if order.service_type == 'stars' else '🎁'
        rows.append([btn(f'{icon} {order.order_code[-8:]} • {money(order.amount)}', f'admin:order:view:{order.id}', 'success' if status == 'COMPLETED' else 'primary')])
    rows.append([btn('⬅️ Buyurtmalar', 'admin:orders', 'primary'), btn('🛠 Admin panel', 'admin:home', 'primary')])
    await call.message.edit_text(f'<blockquote>📦 <b>{status}</b></blockquote>\n\nTopildi: <b>{len(orders)}</b>', parse_mode='HTML', reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)); await call.answer()


@router.callback_query(F.data.startswith('admin:order:view:'))
async def admin_order_view(call, session):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    order = await session.get(Order, int(call.data.split(':')[-1]))
    if not order: return await call.answer('❌ Order topilmadi.', show_alert=True)
    user = await session.get(User, order.user_id)
    icon = '⭐️' if order.service_type == 'stars' else '🎁'
    mode = order.delivery_mode or '—'
    text = (
        f'<blockquote>🧾 <b>{order.order_code}</b></blockquote>\n\n'
        f'👤 {user_label(user)}\n'
        f'🆔 ID: <code>{user.id}</code>\n'
        f'{icon} Xizmat: <b>{order.service_type.upper()}</b>\n'
        f'🔢 Miqdor: <b>{order.quantity}</b>\n'
        f'🎯 Target: <b>{escape(order.target_username)}</b>\n'
        f'📮 Delivery: <b>{escape(mode)}</b>\n'
        f'📝 Izoh: {escape(order.comment or "—")}\n'
        f'💰 Summa: <b>{money(order.amount)}</b>\n'
        f'🎟 Promo: {escape(order.promo_code or "—")}\n'
        f'📌 Status: <b>{order.status}</b>\n'
        f'👨‍💼 Assigned: <code>{order.assigned_admin_id or "—"}</code>\n'
        f'🕒 Yaratilgan: {order.created_at:%d.%m.%Y %H:%M}'
    )
    await call.message.edit_text(text, parse_mode='HTML', reply_markup=admin_order_actions(order.id, claimed=bool(order.assigned_admin_id))); await call.answer()


@router.callback_query(F.data.startswith('admin:order:claim:'))
async def order_claim(call, session):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    order = await session.get(Order, int(call.data.split(':')[-1]), with_for_update=True)
    if not order: return await call.answer('❌ Order topilmadi.', show_alert=True)
    if order.status == 'COMPLETED': return await call.answer('✅ Order allaqachon bajarilgan.', show_alert=True)
    if order.assigned_admin_id and order.assigned_admin_id != call.from_user.id:
        return await call.answer('🔒 Bu order boshqa admin tomonidan olingan.', show_alert=True)
    order.assigned_admin_id = call.from_user.id
    order.status = 'PROCESSING'
    await add_audit(session, call.from_user.id, 'ORDER_CLAIM', order.order_code, commit=False)
    await session.commit()
    await call.message.edit_reply_markup(reply_markup=admin_order_actions(order.id, claimed=True))
    await call.answer('🔒 Order sizga biriktirildi.')


@router.callback_query(F.data.startswith('admin:order:complete:ask:'))
async def order_complete_ask(call, session):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    order = await session.get(Order, int(call.data.split(':')[-1]))
    if not order: return await call.answer('❌ Order topilmadi.', show_alert=True)
    if order.status in {'COMPLETED', 'REFUNDED', 'CANCELLED'}:
        return await call.answer('⚠️ Bu order uchun yakuniy status mavjud.', show_alert=True)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [btn('✅ Ha, bajarildi', f'admin:order:complete:{order.id}', 'success'), btn('⬅️ Qaytish', f'admin:order:view:{order.id}', 'primary')],
    ])
    await call.message.edit_text(
        f'<blockquote>⚠️ <b>BUYURTMANI YAKUNLASH</b></blockquote>\n\n'
        f'🧾 {order.order_code}\n💰 {money(order.amount)}\n\n'
        'Admin real Telegram hisobidan Stars/Giftni yuborganini tasdiqlang.',
        parse_mode='HTML', reply_markup=kb
    )
    await call.answer()


@router.callback_query(F.data.startswith('admin:order:complete:') & ~F.data.startswith('admin:order:complete:ask:'))
async def order_complete(call, bot, session):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    order = await session.get(Order, int(call.data.split(':')[-1]), with_for_update=True)
    if not order: return await call.answer('❌ Order topilmadi.', show_alert=True)
    if order.status == 'COMPLETED': return await call.answer('✅ Bu order allaqachon bajarilgan.', show_alert=True)
    if order.status in {'REFUNDED', 'CANCELLED'}: return await call.answer('❌ Refund/cancel qilingan orderni tugatib bo‘lmaydi.', show_alert=True)
    user = await session.get(User, order.user_id, with_for_update=True)
    order.status = 'COMPLETED'
    order.completed_at = datetime.now(timezone.utc)
    order.assigned_admin_id = order.assigned_admin_id or call.from_user.id
    cashback = quantize_money(Decimal(order.amount) * Decimal(str(settings.cashback_percent)) / Decimal('100'))
    if cashback > 0 and Decimal(order.cashback) == 0:
        before = user.cashback_balance
        user.cashback_balance = quantize_money(user.cashback_balance + cashback)
        order.cashback = cashback
        session.add(LedgerEntry(user_id=user.id, entry_type='CASHBACK', amount=cashback,
                                balance_before=user.balance, balance_after=user.balance,
                                reference=order.order_code, reason='Completed order cashback'))
    await add_audit(session, call.from_user.id, 'ORDER_COMPLETE', order.order_code, f'cashback={cashback}', commit=False)
    await session.commit()

    caption = (
        '<blockquote>✅ <b>BUYURTMANGIZ BAJARILDI</b></blockquote>\n\n'
        f'🧾 {order.order_code}\n'
        f'⭐️/🎁 {order.quantity}\n'
        f'🎯 {escape(order.target_username)}\n'
        f'💰 {money(order.amount)}\n'
        f'🎁 Cashback: {money(order.cashback)}\n\n'
        'Rahmat!'
    )
    try:
        path = make_receipt(order, user)
        with open(path, 'rb') as receipt_file:
            await bot.send_photo(user.id, receipt_file, caption=caption, parse_mode='HTML')
    except Exception:
        await bot.send_message(user.id, caption, parse_mode='HTML')

    service_icon = '⭐️' if order.service_type == 'stars' else '🎁'
    feed = (
        '<blockquote>🎉 <b>BUYURTMA BAJARILDI</b></blockquote>\n\n'
        f'🧾 <b>{order.order_code}</b>\n'
        f'{service_icon} {order.quantity}\n'
        f'➡️ {escape(order.target_username)}\n'
        '✅ Muvaffaqiyatli bajarildi.'
    )
    await public_feed(bot, feed)
    await notify_log(bot, feed)
    await call.message.edit_text(f'<blockquote>✅ <b>ORDER YAKUNLANDI</b></blockquote>\n\n{order.order_code}\n\n👤 Userga xabar va elektron chek yuborildi.\n🎁 Cashback: {money(order.cashback)}', parse_mode='HTML', reply_markup=back_menu())
    await call.answer('✅ Buyurtma bajarildi.')


@router.callback_query(F.data.startswith('admin:order:cancel:'))
async def order_cancel(call, bot, session):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    order = await session.get(Order, int(call.data.split(':')[-1]), with_for_update=True)
    if not order: return await call.answer('❌ Order topilmadi.', show_alert=True)
    if order.status in {'COMPLETED', 'REFUNDED', 'CANCELLED'}:
        return await call.answer('⚠️ Bu orderni o‘zgartirib bo‘lmaydi.', show_alert=True)
    user = await session.get(User, order.user_id, with_for_update=True)
    before = quantize_money(user.balance)
    user.balance = quantize_money(before + Decimal(order.amount))
    order.status = 'REFUNDED'
    order.cancel_reason = 'Admin tomonidan bekor qilindi'
    session.add(LedgerEntry(user_id=user.id, entry_type='REFUND', amount=Decimal(order.amount),
                            balance_before=before, balance_after=user.balance,
                            reference=order.order_code, reason=order.cancel_reason))
    await add_audit(session, call.from_user.id, 'ORDER_REFUND', order.order_code, order.cancel_reason, commit=False)
    await session.commit()
    await bot.send_message(user.id,
        f'<blockquote>💰 <b>BUYURTMA BEKOR QILINDI</b></blockquote>\n\n🧾 {order.order_code}\n✅ {money(order.amount)} balansingizga qaytarildi.',
        parse_mode='HTML')
    await notify_log(bot, f'💰 <b>REFUND</b> {order.order_code}\n👤 User: {user.id}\n💰 {money(order.amount)}')
    await call.message.edit_text(f'<blockquote>❌ <b>BUYURTMA BEKOR QILINDI</b></blockquote>\n\n{order.order_code}\n💰 Refund: {money(order.amount)}', parse_mode='HTML', reply_markup=back_menu())
    await call.answer('💰 Refund bajarildi.')


# -------------------- PAYMENTS --------------------

@router.callback_query(F.data == 'admin:payments')
async def payments(call, session):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    payments = (await session.execute(select(Payment).order_by(desc(Payment.created_at)).limit(25))).scalars().all()
    rows = []
    rows.append([btn('🟡 Pending', 'admin:payments:status:PENDING', 'primary'), btn('✅ Approved', 'admin:payments:status:APPROVED', 'success'), btn('❌ Rejected', 'admin:payments:status:REJECTED', 'danger')])
    for p in payments:
        rows.append([btn(f'💳 {p.payment_code[-12:]} • {money(p.amount)} • {p.status}', f'admin:payment:view:{p.id}', 'primary')])
    rows.append([btn('🛠 Admin panel', 'admin:home', 'primary')])
    await call.message.edit_text('<blockquote>💳 <b>TO‘LOVLAR</b></blockquote>\n\nOxirgi 25 ta:', parse_mode='HTML', reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)); await call.answer()


@router.callback_query(F.data.startswith('admin:payments:status:'))
async def payments_status(call, session):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    status = call.data.split(':')[-1]
    payments = (await session.execute(select(Payment).where(Payment.status == status).order_by(desc(Payment.created_at)).limit(25))).scalars().all()
    rows = [[btn(f'💳 {p.payment_code[-12:]} • {money(p.amount)}', f'admin:payment:view:{p.id}', 'success' if status == 'APPROVED' else 'primary')] for p in payments]
    rows.append([btn('⬅️ To‘lovlar', 'admin:payments', 'primary')])
    await call.message.edit_text(f'<blockquote>💳 <b>{status}</b></blockquote>\n\nTopildi: {len(payments)}', parse_mode='HTML', reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)); await call.answer()


@router.callback_query(F.data.startswith('admin:payment:view:'))
async def payment_view(call, session):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    payment = await session.get(Payment, int(call.data.split(':')[-1]))
    if not payment: return await call.answer('❌ Payment topilmadi.', show_alert=True)
    text = (
        f'<blockquote>💳 <b>{payment.payment_code}</b></blockquote>\n\n'
        f'👤 User: <code>{payment.user_id}</code>\n'
        f'💰 Summa: <b>{money(payment.amount)}</b>\n'
        f'📌 Status: <b>{payment.status}</b>\n'
        f'🛡 Risk: <b>{payment.risk_level}</b>\n'
        f'🔎 OCR: {escape(payment.ocr_text or "Hozircha OCR yo‘q")}'
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [btn('✅ Tasdiqlash', f'admin:payment:approve:{payment.id}', 'success'), btn('❌ Rad etish', f'admin:payment:reject:{payment.id}', 'danger')],
        [btn('⬅️ To‘lovlar', 'admin:payments', 'primary')]
    ])
    try:
        if payment.receipt_file_id:
            await call.message.answer_photo(payment.receipt_file_id, caption=text, parse_mode='HTML', reply_markup=kb)
        else:
            await call.message.edit_text(text, parse_mode='HTML', reply_markup=kb)
    except Exception:
        await call.message.answer(text, parse_mode='HTML', reply_markup=kb)
    await call.answer()


@router.callback_query(F.data.startswith('admin:payment:approve:'))
async def payment_approve(call, bot, session):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    payment = await session.get(Payment, int(call.data.split(':')[-1]), with_for_update=True)
    if not payment: return await call.answer('❌ Payment topilmadi.', show_alert=True)
    if payment.status != 'PENDING': return await call.answer('⚠️ Payment allaqachon ko‘rib chiqilgan.', show_alert=True)
    user = await session.get(User, payment.user_id, with_for_update=True)
    before = quantize_money(user.balance)
    user.balance = quantize_money(before + Decimal(payment.amount))
    session.add(LedgerEntry(user_id=user.id, entry_type='TOPUP', amount=Decimal(payment.amount),
                            balance_before=before, balance_after=user.balance,
                            reference=payment.payment_code, reason='Manual payment approved'))
    payment.status = 'APPROVED'; payment.reviewed_by = call.from_user.id; payment.reviewed_at = datetime.now(timezone.utc)
    await add_audit(session, call.from_user.id, 'PAYMENT_APPROVE', payment.payment_code, str(payment.amount), commit=False)
    await session.commit()
    await bot.send_message(user.id, f'<blockquote>✅ <b>TO‘LOV TASDIQLANDI</b></blockquote>\n\n💰 +{money(payment.amount)}\n💳 {payment.payment_code}\n\nJoriy balans: <b>{money(user.balance)}</b>', parse_mode='HTML')
    await notify_log(bot, f'✅ <b>PAYMENT APPROVED</b>\n{payment.payment_code}\n👤 {user.id}\n💰 +{money(payment.amount)}')
    try:
        await call.message.edit_caption(caption=f'<b>✅ TO‘LOV TASDIQLANDI</b>\n\n{payment.payment_code}\n+{money(payment.amount)}', parse_mode='HTML')
    except Exception:
        pass
    await call.answer('✅ Tasdiqlandi.')


@router.callback_query(F.data.startswith('admin:payment:reject:'))
async def payment_reject(call, bot, session):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    payment = await session.get(Payment, int(call.data.split(':')[-1]), with_for_update=True)
    if not payment: return await call.answer('❌ Payment topilmadi.', show_alert=True)
    if payment.status != 'PENDING': return await call.answer('⚠️ Allaqachon ko‘rib chiqilgan.', show_alert=True)
    payment.status = 'REJECTED'; payment.reviewed_by = call.from_user.id; payment.reviewed_at = datetime.now(timezone.utc)
    await add_audit(session, call.from_user.id, 'PAYMENT_REJECT', payment.payment_code, commit=False); await session.commit()
    await bot.send_message(payment.user_id, f'<blockquote>❌ <b>TO‘LOV RAD ETILDI</b></blockquote>\n\n💳 {payment.payment_code}\n\nAgar xato deb hisoblasangiz, supportga murojaat qiling.', parse_mode='HTML')
    try: await call.message.edit_caption(caption=f'<b>❌ TO‘LOV RAD ETILDI</b>\n\n{payment.payment_code}', parse_mode='HTML')
    except Exception: pass
    await call.answer('❌ Rad etildi.')


# -------------------- PRICING / CATALOG --------------------

@router.callback_query(F.data == 'admin:stars')
async def admin_stars(call, state, session):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    price = await stars_price(session)
    await call.message.edit_text(f'<blockquote>⭐️ <b>STARS SOZLAMALARI</b></blockquote>\n\nJoriy narx: <b>{money(price)}</b> / 1 Star\n\nYangi narxni yuboring:', parse_mode='HTML', reply_markup=back_menu())
    await state.set_state(AdminPrice.price); await call.answer()


@router.message(AdminPrice.price)
async def admin_price(message, state, session):
    if not admin_guard(message): return
    try: price = quantize_money(Decimal(message.text.replace(' ', '').replace(',', '.')))
    except InvalidOperation: return await message.answer('❌ Narx noto‘g‘ri.')
    if price <= 0: return await message.answer('❌ Narx 0 dan katta bo‘lishi kerak.')
    old = await stars_price(session); await set_setting(session, 'stars_unit_price', price); await add_audit(session, message.from_user.id, 'CHANGE_STARS_PRICE', 'stars', f'{old}->{price}')
    await state.clear(); await message.answer(f'✅ Yangi narx: <b>{money(price)}</b> / 1 Star', parse_mode='HTML', reply_markup=admin_home())


@router.callback_query(F.data.startswith('admin:gift:toggle:'))
async def admin_gift_toggle(call, session):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    gift = await session.get(Gift, int(call.data.split(':')[-1]))
    if not gift: return await call.answer('❌ Gift topilmadi.', show_alert=True)
    gift.active = not gift.active; await add_audit(session, call.from_user.id, 'GIFT_TOGGLE', str(gift.id), str(gift.active)); await session.commit()
    await call.answer('✅ ON' if gift.active else '⛔️ OFF')
    await admin_gifts(call, session)


@router.callback_query(F.data == 'admin:gifts')
async def admin_gifts(call, session):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    gifts = (await session.execute(select(Gift).order_by(Gift.sort_order, Gift.stars_value, Gift.id))).scalars().all()
    price = await stars_price(session)
    rows = []
    for gift in gifts:
        total = Decimal(gift.stars_value) * price
        status = '🟢' if gift.active else '🔴'
        rows.append([btn(f'{status} {gift.emoji} {gift.name} • {money(total)}', f'admin:gift:toggle:{gift.id}', 'success' if gift.active else 'danger')])
    rows.append([btn('➕ Gift qo‘shish', 'admin:gift:add', 'success')])
    rows.append([btn('🛠 Admin panel', 'admin:home', 'primary')])
    await call.message.edit_text('<blockquote>🎁 <b>GIFT KATALOGI</b></blockquote>\n\nNarx joriy Stars narxidan dinamik hisoblanadi.', parse_mode='HTML', reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)); await call.answer()


@router.callback_query(F.data == 'admin:gift:add')
async def admin_gift_add(call, state):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    await state.clear(); await state.set_state(AdminGift.name)
    await call.message.edit_text('<blockquote>🎁 <b>YANGI GIFT</b></blockquote>\n\nGift nomini yuboring:', parse_mode='HTML', reply_markup=back_menu()); await call.answer()


@router.message(AdminGift.name)
async def gift_name(message, state):
    await state.update_data(name=message.text[:255]); await state.set_state(AdminGift.stars_value); await message.answer('⭐️ Gift nechta Stars qiymatida?')


@router.message(AdminGift.stars_value)
async def gift_stars(message, state):
    try: value = int(message.text.strip())
    except ValueError: return await message.answer('❌ Butun son kiriting.')
    if value <= 0: return await message.answer('❌ 0 dan katta bo‘lsin.')
    await state.update_data(stars_value=value); await state.set_state(AdminGift.emoji); await message.answer('🎨 Emoji yuboring. Masalan: 🎁')


@router.message(AdminGift.emoji)
async def gift_emoji(message, state, session):
    data = await state.get_data(); emoji = (message.text or '🎁')[:8]
    gift = Gift(name=data['name'], stars_value=int(data['stars_value']), emoji=emoji, active=True)
    session.add(gift); await session.commit(); await add_audit(session, message.from_user.id, 'GIFT_CREATE', str(gift.id), gift.name)
    await state.clear(); await message.answer(f'✅ Gift yaratildi: <b>{escape(gift.name)}</b>', parse_mode='HTML', reply_markup=admin_home())


# -------------------- CRM / FINANCE / SETTINGS --------------------

@router.callback_query(F.data == 'admin:crm')
async def crm(call, state):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    await state.clear(); await state.set_state(AdminCRM.search)
    await call.message.edit_text('<blockquote>👥 <b>CRM</b></blockquote>\n\nTelegram ID yoki @username yuboring:', parse_mode='HTML', reply_markup=back_menu()); await call.answer()


@router.message(AdminCRM.search)
async def crm_search(message, state, session):
    query = message.text.strip(); user = None
    if query.lstrip('@').isdigit(): user = await session.get(User, int(query.lstrip('@')))
    else: user = await session.scalar(select(User).where(User.username == query.lstrip('@')))
    await state.clear()
    if not user: return await message.answer('❌ User topilmadi.', reply_markup=admin_home())
    orders = await session.scalar(select(func.count(Order.id)).where(Order.user_id == user.id)) or 0
    payments = await session.scalar(select(func.count(Payment.id)).where(Payment.user_id == user.id)) or 0
    spent = await session.scalar(select(func.coalesce(func.sum(Order.amount), 0)).where(Order.user_id == user.id, Order.status == 'COMPLETED')) or 0
    text = (
        '<blockquote>👥 <b>CRM USER</b></blockquote>\n\n'
        f'🆔 <code>{user.id}</code>\n'
        f'👤 {escape("@" + user.username) if user.username else "—"}\n'
        f'💰 Balance: <b>{money(user.balance)}</b>\n'
        f'🎁 Cashback: <b>{money(user.cashback_balance)}</b>\n'
        f'👥 Referral: <b>{user.referral_count}</b>\n'
        f'📦 Orders: <b>{orders}</b>\n'
        f'💳 Payments: <b>{payments}</b>\n'
        f'💵 Total spent: <b>{money(spent)}</b>\n'
        f'🚫 Blocked: <b>{user.blocked}</b>'
    )
    await message.answer(text, parse_mode='HTML', reply_markup=admin_home())


@router.callback_query(F.data == 'admin:finance')
async def finance(call, session):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    now = datetime.now(timezone.utc); start = datetime(now.year, now.month, now.day, tzinfo=timezone.utc)
    revenue = await session.scalar(select(func.coalesce(func.sum(Order.amount), 0)).where(Order.created_at >= start, Order.status == 'COMPLETED')) or 0
    orders = await session.scalar(select(func.count(Order.id)).where(Order.created_at >= start, Order.status == 'COMPLETED')) or 0
    topup = await session.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.created_at >= start, Payment.status == 'APPROVED')) or 0
    cashback = Decimal(revenue) * Decimal(str(settings.cashback_percent)) / Decimal('100')
    text = (
        '<blockquote>📊 <b>MOLIYA DASHBOARD — BUGUN</b></blockquote>\n\n'
        f'💰 Tushum: <b>{money(revenue)}</b>\n'
        f'📦 Bajarilgan orderlar: <b>{orders}</b>\n'
        f'💳 Tasdiqlangan top-up: <b>{money(topup)}</b>\n'
        f'🎁 Cashback: <b>{money(cashback)}</b>\n\n'
        '<i>Net foyda uchun tannarx/xarajatlarni alohida yuritish kerak.</i>'
    )
    await call.message.edit_text(text, parse_mode='HTML', reply_markup=admin_home()); await call.answer()


@router.callback_query(F.data == 'admin:settings')
async def admin_settings(call, session):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    card = await setting(session, 'payment_card'); owner = await setting(session, 'payment_owner'); note = await setting(session, 'payment_note')
    text = f'<blockquote>⚙️ <b>SOZLAMALAR</b></blockquote>\n\n💳 Karta: <code>{escape(card)}</code>\n👤 Egasi: {escape(owner)}\n📝 Izoh: {escape(note)}'
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [btn('💳 Kartani o‘zgartirish', 'admin:settings:card', 'primary')],
        [btn('👤 Egani o‘zgartirish', 'admin:settings:owner', 'primary')],
        [btn('📝 To‘lov izohi', 'admin:settings:note', 'primary')],
        [btn('🛠 Admin panel', 'admin:home', 'primary')]
    ])
    await call.message.edit_text(text, parse_mode='HTML', reply_markup=kb); await call.answer()

@router.callback_query(F.data == 'admin:settings:card')
async def settings_card(call, state):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    await state.clear(); await state.set_state(AdminSettings.card)
    await call.message.edit_text('<blockquote>💳 <b>KARTA</b></blockquote>\n\nKarta raqamini yuboring:', parse_mode='HTML', reply_markup=back_menu()); await call.answer()


@router.message(AdminSettings.card)
async def settings_card_input(message, state, session):
    if not admin_guard(message): return
    value = (message.text or '').strip()
    if len(value) < 8: return await message.answer('❌ Karta raqami juda qisqa.')
    await set_setting(session, 'payment_card', value); await add_audit(session, message.from_user.id, 'SETTING_CHANGE', 'payment_card', 'updated')
    await state.clear(); await message.answer('✅ Karta yangilandi.', reply_markup=admin_home())


@router.callback_query(F.data == 'admin:settings:owner')
async def settings_owner(call, state):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    await state.clear(); await state.set_state(AdminSettings.owner)
    await call.message.edit_text('<blockquote>👤 <b>KARTA EGASI</b></blockquote>\n\nIsm-familiyani yuboring:', parse_mode='HTML', reply_markup=back_menu()); await call.answer()


@router.message(AdminSettings.owner)
async def settings_owner_input(message, state, session):
    if not admin_guard(message): return
    await set_setting(session, 'payment_owner', (message.text or '')[:255]); await add_audit(session, message.from_user.id, 'SETTING_CHANGE', 'payment_owner', 'updated')
    await state.clear(); await message.answer('✅ Karta egasi yangilandi.', reply_markup=admin_home())


@router.callback_query(F.data == 'admin:settings:note')
async def settings_note(call, state):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    await state.clear(); await state.set_state(AdminSettings.note)
    await call.message.edit_text('<blockquote>📝 <b>TO‘LOV IZOHI</b></blockquote>\n\nFoydalanuvchiga ko‘rsatiladigan izohni yuboring:', parse_mode='HTML', reply_markup=back_menu()); await call.answer()


@router.message(AdminSettings.note)
async def settings_note_input(message, state, session):
    if not admin_guard(message): return
    await set_setting(session, 'payment_note', (message.text or '')[:500]); await add_audit(session, message.from_user.id, 'SETTING_CHANGE', 'payment_note', 'updated')
    await state.clear(); await message.answer('✅ To‘lov izohi yangilandi.', reply_markup=admin_home())


@router.callback_query(F.data == 'admin:fraud')
async def fraud_center(call, session):
    if not admin_guard(call): return await call.answer('⛔️', show_alert=True)
    pending = await session.scalar(select(func.count(Payment.id)).where(Payment.status == 'PENDING')) or 0
    high = await session.scalar(select(func.count(Payment.id)).where(Payment.risk_level == 'HIGH', Payment.status == 'PENDING')) or 0
    duplicate = await session.scalar(select(func.count(Payment.receipt_file_id)).where(Payment.receipt_file_id.isnot(None), Payment.status == 'PENDING')) or 0
    text = (
        '<blockquote>🛡 <b>FRAUD CENTER</b></blockquote>\n\n'
        f'💳 Pending payments: <b>{pending}</b>\n'
        f'🔴 HIGH risk: <b>{high}</b>\n'
        f'📸 Pending receipts: <b>{duplicate}</b>\n\n'
        'OCR/AI signal yakuniy qaror emas — admin tasdig‘i talab qilinadi.'
    )
    await call.message.edit_text(text, parse_mode='HTML', reply_markup=admin_home()); await call.answer()
