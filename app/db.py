from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy import BigInteger, String, Integer, Boolean, DateTime, Numeric, Text, ForeignKey, UniqueConstraint, Index, func
from datetime import datetime
from decimal import Decimal

engine = create_async_engine(__import__('app.config', fromlist=['settings']).settings.database_url, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

class Base(DeclarativeBase): pass

class User(Base):
    __tablename__='users'
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # Telegram ID
    username: Mapped[str|None] = mapped_column(String(64), index=True)
    first_name: Mapped[str|None] = mapped_column(String(255))
    last_name: Mapped[str|None] = mapped_column(String(255))
    balance: Mapped[Decimal] = mapped_column(Numeric(18,2), default=0)
    cashback_balance: Mapped[Decimal] = mapped_column(Numeric(18,2), default=0)
    referral_count: Mapped[int] = mapped_column(Integer, default=0)
    blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_active_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class MandatoryChannel(Base):
    __tablename__='mandatory_channels'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    title: Mapped[str] = mapped_column(String(255))
    invite_url: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

class Setting(Base):
    __tablename__='settings'
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text)

class StarPackage(Base):
    __tablename__='star_packages'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    quantity: Mapped[int] = mapped_column(Integer, unique=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

class Gift(Base):
    __tablename__='gifts'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255))
    stars_value: Mapped[int] = mapped_column(Integer)
    emoji: Mapped[str] = mapped_column(String(16), default='🎁')
    image_file_id: Mapped[str|None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

class Order(Base):
    __tablename__='orders'
    __table_args__=(Index('ix_orders_user_status','user_id','status'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('users.id'))
    service_type: Mapped[str] = mapped_column(String(20)) # stars/gift
    quantity: Mapped[int] = mapped_column(Integer)
    target_username: Mapped[str] = mapped_column(String(64))
    gift_id: Mapped[int|None] = mapped_column(ForeignKey('gifts.id'))
    amount: Mapped[Decimal] = mapped_column(Numeric(18,2))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18,2))
    promo_discount: Mapped[Decimal] = mapped_column(Numeric(18,2), default=0)
    cashback: Mapped[Decimal] = mapped_column(Numeric(18,2), default=0)
    status: Mapped[str] = mapped_column(String(20), default='PENDING', index=True)
    assigned_admin_id: Mapped[int|None] = mapped_column(BigInteger)
    admin_note: Mapped[str|None] = mapped_column(Text)
    completion_proof_file_id: Mapped[str|None] = mapped_column(Text)
    delivery_mode: Mapped[str|None] = mapped_column(String(20))
    comment: Mapped[str|None] = mapped_column(Text)
    promo_code: Mapped[str|None] = mapped_column(String(50))
    idempotency_key: Mapped[str|None] = mapped_column(String(100), unique=True, index=True)
    cancel_reason: Mapped[str|None] = mapped_column(Text)
    failure_reason: Mapped[str|None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime|None] = mapped_column(DateTime(timezone=True))

class Payment(Base):
    __tablename__='payments'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payment_code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('users.id'))
    amount: Mapped[Decimal] = mapped_column(Numeric(18,2))
    receipt_file_id: Mapped[str|None] = mapped_column(Text)
    ocr_text: Mapped[str|None] = mapped_column(Text)
    ocr_amount: Mapped[Decimal|None] = mapped_column(Numeric(18,2))
    receipt_hash: Mapped[str|None] = mapped_column(String(64), index=True)
    ocr_confidence: Mapped[Decimal|None] = mapped_column(Numeric(5,2))
    risk_level: Mapped[str] = mapped_column(String(10), default='LOW')
    status: Mapped[str] = mapped_column(String(20), default='PENDING', index=True)
    reviewed_by: Mapped[int|None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    reviewed_at: Mapped[datetime|None] = mapped_column(DateTime(timezone=True))

class LedgerEntry(Base):
    __tablename__='balance_ledger'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('users.id'), index=True)
    entry_type: Mapped[str] = mapped_column(String(40))
    amount: Mapped[Decimal] = mapped_column(Numeric(18,2))
    balance_before: Mapped[Decimal] = mapped_column(Numeric(18,2))
    balance_after: Mapped[Decimal] = mapped_column(Numeric(18,2))
    reference: Mapped[str|None] = mapped_column(String(100))
    reason: Mapped[str|None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class PromoCode(Base):
    __tablename__='promo_codes'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    discount_type: Mapped[str] = mapped_column(String(10)) # fixed/percent
    value: Mapped[Decimal] = mapped_column(Numeric(18,2))
    max_uses: Mapped[int] = mapped_column(Integer, default=1)
    uses: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

class PromoUse(Base):
    __tablename__='promo_uses'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    promo_id: Mapped[int] = mapped_column(ForeignKey('promo_codes.id'))
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('users.id'))
    order_id: Mapped[int|None] = mapped_column(ForeignKey('orders.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__=(UniqueConstraint('promo_id','user_id', name='uq_promo_user'),)

class Contest(Base):
    __tablename__='contests'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    prize: Mapped[str] = mapped_column(Text)
    image_file_id: Mapped[str|None] = mapped_column(Text)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    winners_count: Mapped[int] = mapped_column(Integer, default=1)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

class ContestParticipant(Base):
    __tablename__='contest_participants'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    contest_id: Mapped[int] = mapped_column(ForeignKey('contests.id'))
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('users.id'))
    referral_count: Mapped[int] = mapped_column(Integer, default=0)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__=(UniqueConstraint('contest_id','user_id', name='uq_contest_user'),)

class Referral(Base):
    __tablename__='referrals'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    referrer_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('users.id'))
    referred_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('users.id'), unique=True)
    referral_type: Mapped[str] = mapped_column(String(20), default='contest')
    valid: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class Ticket(Base):
    __tablename__='tickets'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticket_code: Mapped[str] = mapped_column(String(40), unique=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('users.id'))
    subject: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(20), default='OPEN')
    assigned_admin_id: Mapped[int|None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class AuditLog(Base):
    __tablename__='audit_logs'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    admin_id: Mapped[int] = mapped_column(BigInteger)
    action: Mapped[str] = mapped_column(String(100))
    target: Mapped[str|None] = mapped_column(String(100))
    details: Mapped[str|None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

async def init_db():
    """Create tables and safely add columns introduced after an older DB version.

    SQLAlchemy's create_all() does not ALTER existing tables. Render may keep the
    existing PostgreSQL database across deploys, so we reconcile missing columns
    at startup before the bot starts handling Telegram updates.
    """
    from sqlalchemy import inspect, text

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

        def reconcile_missing_columns(sync_conn):
            inspector = inspect(sync_conn)
            for table_name, table in Base.metadata.tables.items():
                if not inspector.has_table(table_name):
                    continue
                existing = {c['name'] for c in inspector.get_columns(table_name)}
                for column in table.columns:
                    if column.name in existing:
                        continue
                    col_type = column.type.compile(dialect=sync_conn.dialect)
                    # Newly added columns are kept nullable during migration so
                    # existing production rows do not make the ALTER fail.
                    statement = (
                        f'ALTER TABLE "{table_name}" '
                        f'ADD COLUMN "{column.name}" {col_type} NULL'
                    )
                    sync_conn.execute(text(statement))

        await conn.run_sync(reconcile_missing_columns)
