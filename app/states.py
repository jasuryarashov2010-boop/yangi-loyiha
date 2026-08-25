from aiogram.fsm.state import State, StatesGroup

class StarOrder(StatesGroup):
    quantity = State()
    target = State()
    promo = State()
    preview = State()

class GiftOrder(StatesGroup):
    target = State()
    delivery_mode = State()
    comment = State()
    promo = State()
    preview = State()

class TopUp(StatesGroup):
    amount = State()
    receipt = State()

class Support(StatesGroup):
    message = State()

class Promo(StatesGroup):
    code = State()

class AdminPrice(StatesGroup):
    price = State()

class AdminGift(StatesGroup):
    name = State()
    stars_value = State()
    emoji = State()

class AdminPromo(StatesGroup):
    code = State()
    discount_type = State()
    value = State()
    max_uses = State()

class AdminContest(StatesGroup):
    title = State()
    description = State()
    prize = State()
    duration_hours = State()
    winners = State()
    image = State()

class AdminCRM(StatesGroup):
    search = State()

class AdminBroadcast(StatesGroup):
    text = State()

class AdminSettings(StatesGroup):
    card = State()
    owner = State()
    note = State()

class AdminCancel(StatesGroup):
    reason = State()
