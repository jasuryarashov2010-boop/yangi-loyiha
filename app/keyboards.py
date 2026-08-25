from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from app.config import settings


def btn(text, data=None, style='primary', url=None):
    return InlineKeyboardButton(text=text, callback_data=data, url=url, style=style)


def nav_row(back: str = 'menu:home', back_text: str = '⬅️ Orqaga'):
    return [btn(back_text, back, 'primary'), btn('🏠 Bosh menyu', 'menu:home', 'primary')]


def join_kb(channels):
    rows = [[btn(f'📢 {c.title}', url=c.invite_url, style='primary')] for c in channels]
    rows.append([btn('✅ Obunani tekshirish', 'sub:check', 'success')])
    rows.append([btn('🏠 Bosh menyu', 'menu:home', 'primary')])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def main_kb(is_admin=False):
    rows = [
        [btn('🏆 Konkursda ishtirok etish', 'menu:contest', 'primary')],
        [btn('⭐️ Stars olish', 'menu:stars', 'success'), btn('🎁 Gift olish', 'menu:gifts', 'success')],
        [btn('💳 Hisob to‘ldirish', 'menu:topup', 'primary'), btn('👤 Profilim', 'menu:profile', 'primary')],
        [btn('💬 Adminga habar', 'menu:support', 'primary'), btn('🎟 Promo-kod', 'menu:promo', 'primary')],
    ]
    if is_admin:
        rows.append([btn('🛠 Admin panel', 'admin:home', 'danger')])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def back_menu():
    return InlineKeyboardMarkup(inline_keyboard=[nav_row()])


def cancel_flow(back='menu:home'):
    return InlineKeyboardMarkup(inline_keyboard=[[btn('⬅️ Orqaga', back, 'primary'), btn('❌ Bekor qilish', 'flow:cancel', 'danger')], [btn('🏠 Bosh menyu', 'menu:home', 'primary')]])


def stars_kb(packages, stars_post_url=''):
    rows, row = [], []
    for p in packages:
        row.append(btn(f'⭐️ {p.quantity} - {p.display_price}', f'star:p:{p.id}', 'success'))
        if len(row) == 2:
            rows.append(row); row = []
    if row:
        rows.append(row)
    if stars_post_url:
        rows.append([btn('⭐️ Kanal postiga stars olish', url=stars_post_url, style='primary')])
    rows.append([btn('✍️ Boshqa miqdor...', 'star:custom', 'primary')])
    rows.append(nav_row())
    return InlineKeyboardMarkup(inline_keyboard=rows)


def stars_target_kb():
    return InlineKeyboardMarkup(inline_keyboard=[nav_row('menu:stars', '⬅️ Stars ro‘yxati')])


def gift_kb(gifts, page=0, page_size=20, has_prev=False, has_next=False):
    start = page * page_size
    items = gifts[start:start + page_size]
    rows, row = [], []
    for g in items:
        row.append(btn(f'{g.emoji} {g.name} • {g.display_price}', f'gift:p:{g.id}', 'success'))
        if len(row) == 2:
            rows.append(row); row = []
    if row:
        rows.append(row)
    pager = []
    if has_prev: pager.append(btn('◀️', f'gift:page:{page-1}', 'primary'))
    if has_next: pager.append(btn('▶️', f'gift:page:{page+1}', 'primary'))
    if pager: rows.append(pager)
    rows.append(nav_row())
    return InlineKeyboardMarkup(inline_keyboard=rows)


def gift_mode_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [btn('🕶 Anonim', 'gift:m:anonymous', 'primary'), btn('👤 Profil bilan', 'gift:m:profile', 'success')],
        nav_row('menu:gifts', '⬅️ Giftlar')
    ])


def gift_comment_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [btn('➡️ Izohsiz yuborish', 'gift:no_comment', 'primary')],
        nav_row('gift:back:mode', '⬅️ Yetkazish usuli')
    ])


def confirm_kb(prefix, back):
    return InlineKeyboardMarkup(inline_keyboard=[
        [btn('✅ Tasdiqlash', f'{prefix}:confirm', 'success'), btn('❌ Bekor qilish', 'flow:cancel', 'danger')],
        [btn('⬅️ Tahrirlash', back, 'primary'), btn('🏠 Bosh menyu', 'menu:home', 'primary')]
    ])


def topup_cancel_kb():
    return cancel_flow('menu:topup')


def profile_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [btn('💰 Hisobim', 'profile:balance', 'primary'), btn('📦 Buyurtmalarim', 'profile:orders', 'primary')],
        [btn('🎁 Cashback', 'profile:cashback', 'primary'), btn('👥 Referral', 'profile:referral', 'primary')],
        [btn('🏠 Bosh menyu', 'menu:home', 'primary')]
    ])


def order_list_kb(prefix='profile'):
    return InlineKeyboardMarkup(inline_keyboard=[[btn('🏠 Bosh menyu', 'menu:home', 'primary')]])


def contest_menu_kb(has_contest=True):
    rows = []
    if has_contest:
        rows.append([btn('🏆 Konkursda ishtirok etish', 'contest:join', 'success')])
        rows.append([btn('👥 Ishtirokchilar / leaderboard', 'contest:leaders', 'primary')])
    else:
        rows.append([btn('🔄 Qayta tekshirish', 'menu:contest', 'primary')])
    rows.append(nav_row())
    return InlineKeyboardMarkup(inline_keyboard=rows)


def promo_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[btn('🏠 Bosh menyu', 'menu:home', 'primary')]])


def admin_home():
    return InlineKeyboardMarkup(inline_keyboard=[
        [btn('📦 Buyurtmalar', 'admin:orders', 'primary'), btn('💳 To‘lovlar', 'admin:payments', 'primary')],
        [btn('👥 CRM', 'admin:crm', 'primary'), btn('⭐️ Stars', 'admin:stars', 'success')],
        [btn('🎁 Gifts', 'admin:gifts', 'success'), btn('🏆 Konkurs', 'admin:contest', 'primary')],
        [btn('🎟 Promo', 'admin:promo', 'primary'), btn('📊 Moliya', 'admin:finance', 'primary')],
        [btn('📢 Broadcast', 'admin:broadcast', 'primary'), btn('🛡 Fraud', 'admin:fraud', 'danger')],
        [btn('⚙️ Sozlamalar', 'admin:settings', 'primary')],
        [btn('🏠 User menyusi', 'menu:home', 'primary')],
    ])


def admin_order_actions(order_id, claimed=False):
    rows = []
    if not claimed:
        rows.append([btn('🔒 O‘zimga olish', f'admin:order:claim:{order_id}', 'primary')])
    rows.append([btn('✅ Bajarildi', f'admin:order:complete:ask:{order_id}', 'success')])
    rows.append([btn('❌ Bekor qilish / Refund', f'admin:order:cancel:{order_id}', 'danger')])
    rows.append([btn('⬅️ Buyurtmalar', 'admin:orders', 'primary'), btn('🛠 Admin panel', 'admin:home', 'primary')])
    return InlineKeyboardMarkup(inline_keyboard=rows)
