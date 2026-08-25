from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.db import User, LedgerEntry, AuditLog, Setting, StarPackage, Gift, Order
from app.redis_client import lock, unlock

MONEY_Q = Decimal('0.01')


def quantize_money(value) -> Decimal:
    return Decimal(value).quantize(MONEY_Q, rounding=ROUND_HALF_UP)


async def get_or_create_user(session: AsyncSession, tg_user) -> User:
    user = await session.get(User, tg_user.id)
    now = datetime.now(timezone.utc)
    if not user:
        user = User(
            id=tg_user.id,
            username=tg_user.username,
            first_name=tg_user.first_name,
            last_name=tg_user.last_name,
            balance=Decimal('0'),
            cashback_balance=Decimal('0'),
            last_active_at=now,
        )
        session.add(user)
        await session.flush()
    else:
        user.username = tg_user.username
        user.first_name = tg_user.first_name
        user.last_name = tg_user.last_name
        user.last_active_at = now
    await session.commit()
    await session.refresh(user)
    return user


async def ledger(session: AsyncSession, user_id: int, delta: Decimal, entry_type: str,
                 reference: str | None = None, reason: str | None = None, *, commit=True):
    user = await session.get(User, user_id, with_for_update=True)
    if not user:
        raise ValueError('User not found')
    delta = quantize_money(delta)
    before = quantize_money(user.balance)
    after = quantize_money(before + delta)
    if after < 0:
        raise ValueError('Insufficient balance')
    user.balance = after
    session.add(LedgerEntry(
        user_id=user_id,
        entry_type=entry_type,
        amount=delta,
        balance_before=before,
        balance_after=after,
        reference=reference,
        reason=reason,
    ))
    if commit:
        await session.commit()
    return after


async def add_audit(session, admin_id, action, target=None, details=None, *, commit=True):
    session.add(AuditLog(admin_id=admin_id, action=action, target=target, details=details))
    if commit:
        await session.commit()


async def get_setting(session, key, default=None):
    item = await session.get(Setting, key)
    return item.value if item else default


async def set_setting(session, key, value):
    item = await session.get(Setting, key)
    if not item:
        session.add(Setting(key=key, value=str(value)))
    else:
        item.value = str(value)
    await session.commit()


async def stars_price(session):
    return Decimal(await get_setting(session, 'stars_unit_price', '200'))


async def dynamic_stars_price(session, qty: int):
    return quantize_money(Decimal(qty) * await stars_price(session))


async def calculate_promo(session, user_id: int, base_amount: Decimal, code: str | None):
    from app.db import PromoCode, PromoUse
    base_amount = quantize_money(base_amount)
    if not code:
        return Decimal('0'), None
    promo = await session.scalar(select(PromoCode).where(PromoCode.code == code.upper(), PromoCode.active == True))
    if not promo or promo.uses >= promo.max_uses:
        raise ValueError('PROMO_INVALID')
    used = await session.scalar(select(PromoUse).where(PromoUse.promo_id == promo.id, PromoUse.user_id == user_id))
    if used:
        raise ValueError('PROMO_USED')
    if promo.discount_type == 'percent':
        discount = base_amount * promo.value / Decimal('100')
    else:
        discount = promo.value
    discount = min(quantize_money(discount), base_amount)
    return discount, promo


async def create_order(session: AsyncSession, *, user_id: int, service_type: str, quantity: int,
                       target_username: str, amount: Decimal, unit_price: Decimal,
                       gift_id: int | None = None, promo_discount: Decimal = Decimal('0'),
                       promo_code: str | None = None, delivery_mode: str | None = None,
                       comment: str | None = None, idempotency_key: str | None = None):
    lock_key = f'order:{user_id}'
    if not await lock(lock_key, seconds=20):
        raise RuntimeError('operation_locked')
    try:
        if idempotency_key:
            existing = await session.scalar(select(Order).where(Order.idempotency_key == idempotency_key))
            if existing:
                return existing
        user = await session.get(User, user_id, with_for_update=True)
        if not user:
            raise ValueError('User not found')
        amount = quantize_money(amount)
        if user.balance < amount:
            raise ValueError('INSUFFICIENT_BALANCE')
        code = f'ORD-{datetime.now(timezone.utc):%Y%m%d}-{uuid4().hex[:8].upper()}'
        order = Order(
            order_code=code,
            user_id=user_id,
            service_type=service_type,
            quantity=quantity,
            target_username=target_username,
            gift_id=gift_id,
            amount=amount,
            unit_price=quantize_money(unit_price),
            promo_discount=quantize_money(promo_discount),
            delivery_mode=delivery_mode,
            comment=comment,
            promo_code=promo_code,
            idempotency_key=idempotency_key or uuid4().hex,
            status='PENDING',
        )
        session.add(order)
        await session.flush()
        before = quantize_money(user.balance)
        user.balance = quantize_money(before - amount)
        session.add(LedgerEntry(user_id=user_id, entry_type='ORDER', amount=-amount,
                                balance_before=before, balance_after=user.balance,
                                reference=order.order_code, reason='Order payment'))
        if promo_code:
            from app.db import PromoCode, PromoUse
            promo = await session.scalar(select(PromoCode).where(PromoCode.code == promo_code.upper()).with_for_update())
            if promo:
                promo.uses += 1
                session.add(PromoUse(promo_id=promo.id, user_id=user_id, order_id=order.id))
        await session.commit()
        await session.refresh(order)
        return order
    finally:
        await unlock(lock_key)
