from html import escape

def money(v) -> str:
    return f'{float(v):,.2f}'.replace(',', ' ').replace('.00','') + " so‘m"

def user_label(user):
    if getattr(user, 'username', None):
        return '@' + escape(user.username)
    return escape(getattr(user, 'first_name', None) or str(user.id))
