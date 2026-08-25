from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
from datetime import datetime, timezone
from app.utils.text import money

FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
BOLD='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'

def make_receipt(order, user, out_dir='/tmp'):
    path=Path(out_dir)/f'{order.order_code}.png'
    img=Image.new('RGB',(1000,1250),'#f7f8fb'); d=ImageDraw.Draw(img)
    title=ImageFont.truetype(BOLD,42); h=ImageFont.truetype(BOLD,30); f=ImageFont.truetype(FONT,28); small=ImageFont.truetype(FONT,22)
    d.rounded_rectangle((50,40,950,1210),radius=36,fill='white',outline='#dfe4ea',width=4)
    d.text((100,90),'🧾  ELEKTRON CHEK',font=title,fill='#152238')
    d.text((100,170),'Stars & Gifts Market',font=h,fill='#2764d8')
    y=260
    rows=[('Buyurtma ID',order.order_code),('Sana',datetime.now(timezone.utc).astimezone().strftime('%d.%m.%Y %H:%M')),('Username','@'+user.username if user.username else str(user.id)),('Xizmat',order.service_type.upper()),('Miqdor',str(order.quantity)),('Qabul qiluvchi',order.target_username),('To‘langan summa',money(order.amount)),('Cashback',money(order.cashback)),('Status','✅ BAJARILDI')]
    for k,v in rows:
        d.text((100,y),k,font=small,fill='#697386'); d.text((430,y),v,font=f,fill='#111827'); y+=86
    d.line((100,y,900,y),fill='#d8dde5',width=3); y+=45
    d.text((100,y),'Rahmat! Buyurtmangiz muvaffaqiyatli bajarildi.',font=small,fill='#23324a')
    img.save(path,quality=92)
    return str(path)
