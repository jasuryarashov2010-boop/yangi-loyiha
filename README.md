# Stars & Gifts Market — Admin Manual Fulfillment Bot

Production-oriented Telegram commerce bot for a Render Web Service deployment.

## Core workflow

User -> mandatory subscription -> Stars/Gift -> balance payment -> order created -> admin receives order -> admin manually sends Stars/Gift -> admin confirms completion -> user receives completion message + electronic receipt -> public feed/log.

## Stack

- Python 3.13 compatible
- aiogram 3.30
- FastAPI + Telegram webhook
- PostgreSQL via SQLAlchemy async + asyncpg
- Redis for FSM, locks, rate-limit and webhook update deduplication
- Pillow for electronic receipts

## UI / design

The user-facing Stars and Gifts screens keep the supplied visual layout: HTML copy, matching emoji, semantic Telegram button colors, 2-column package/gift grids, navigation/back buttons, optional animation file IDs.

## Main improvements in this revision

- Rebuilt user navigation and all major order flows.
- Added explicit back/cancel navigation to FSM screens.
- Stars package grid with dynamic prices from the current admin Stars price.
- Custom Stars quantity flow.
- Gift catalog with 2-column layout and pagination.
- Gift anonymous/profile mode and comments.
- Promo code support directly inside Stars/Gift checkout preview.
- Atomic-ish wallet/order operation with PostgreSQL row locks + Redis per-user order lock.
- Order idempotency key to protect against repeated confirmations.
- Admin order claim/assignment and explicit completion confirmation.
- Refund flow for uncompleted orders.
- Payment duplicate receipt guard and atomic balance credit on approval.
- Admin payment/card/owner/note settings.
- CRM with order/payment/spend summary.
- Fraud center basics.
- Contest join + leaderboard.
- Contest creation with optional image.
- Promo creation.
- Broadcast with small delay between messages.
- Webhook update deduplication with retry-on-error behavior.
- PostgreSQL startup migration for newly added columns.

## Render

Build command:

```bash
pip install -r requirements.txt
```

Start command:

```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

Required environment variables include `BOT_TOKEN`, `DATABASE_URL`, `REDIS_URL`, `WEBHOOK_SECRET`, `ADMIN_IDS` and either `WEBHOOK_BASE_URL` or Render's `RENDER_EXTERNAL_URL`.

## Important

Render Free is suitable for testing/hobby use, not guaranteed 24/7 business uptime. PostgreSQL must hold all critical money/order data; Redis is only for temporary state, locks and deduplication.

The fulfillment step is intentionally manual: the bot does not automatically send Stars/Gifts. Admin completes the real Telegram delivery and then confirms the order in the admin panel.
