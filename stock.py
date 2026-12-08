"""Mặt AOD "Chứng khoán": bảng tóm tắt lấy từ máy chủ VNLab Stock (GET /api/aod).

Cấu hình trong stock.json cạnh tệp này: {"url": "https://...", "token": "vst_..."}.
Số liệu được tải ở luồng nền để vòng lặp AOD không bị đứng khi mạng chậm.
"""
import json
import ssl
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

CONFIG = Path(__file__).resolve().parent/'stock.json'
INK = (240,245,249)
DIM = (150,166,182)
MINT = (139,215,192)
LINE = (44,60,60)
UP = (86,208,146)
DOWN = (244,104,104)
FLAT = (232,196,92)
ROWS = 7
WEEKDAYS = ('Thứ hai','Thứ ba','Thứ tư','Thứ năm','Thứ sáu','Thứ bảy','Chủ nhật')


def load_config():
    try:
        config = json.loads(CONFIG.read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(config,dict):
        return None
    url, token = config.get('url'), config.get('token')
    if not (isinstance(url,str) and url.startswith(('https://','http://')) and isinstance(token,str) and token):
        return None
    return {'url': url.rstrip('/'), 'token': token, 'cafile': config.get('cafile') or None}


class Feed:
    """Tải /api/aod định kỳ: 30 giây trong phiên, 2 phút ngoài phiên, 20 giây khi đang lỗi."""

    def __init__(self):
        self.config = load_config()
        self.data = None
        self.error = ''
        self.fetched = None
        self.version = 0
        self.halt = threading.Event()

    def start(self):
        if self.config:
            threading.Thread(target=self.run,daemon=True).start()

    def stop(self):
        self.halt.set()

    def fetch(self):
        request = urllib.request.Request(self.config['url']+'/api/aod', headers={
            'Authorization': 'Bearer '+self.config['token'], 'User-Agent': 'GameHub-AOD'})
        context = ssl.create_default_context(cafile=self.config['cafile'])
        with urllib.request.urlopen(request,timeout=10,context=context) as response:
            data = json.loads(response.read())
        if not isinstance(data,dict):
            raise ValueError('not an object')
        return data

    def run(self):
        while not self.halt.is_set():
            try:
                self.data = self.fetch()
                self.fetched = time.localtime()
                self.error = ''
            except urllib.error.HTTPError as exc:
                self.error = 'Token sai hoặc đã bị thu hồi' if exc.code==401 else f'Máy chủ báo lỗi {exc.code}'
            except ssl.SSLError:
                self.error = 'Không xác thực được chứng chỉ máy chủ'
            except (OSError, ValueError):
                self.error = 'Không kết nối được máy chủ'
            self.version += 1
            self.halt.wait(20 if self.error else 30 if self.data.get('open') else 120)


def dots(value):
    return f'{round(value):,}'.replace(',','.')

def money(value):
    return dots(value)+' đ'

def signed_money(value):
    return ('+' if value>0 else '')+money(value)

def percent(value):
    return f'{value:+.2f}%'.replace('.',',')

def thousand(value):
    # Giá cổ phiếu theo nghìn đồng, như bảng giá: 12900 -> 12,90.
    return f'{value/1000:.2f}'.replace('.',',')

def points(value):
    return f'{value:,.2f}'.replace(',',' ').replace('.',',').replace(' ','.')

def tone(value):
    return UP if value>0 else DOWN if value<0 else FLAT

def number(value):
    return value if isinstance(value,(int,float)) and not isinstance(value,bool) else None

def rows(value):
    return [row for row in value if isinstance(row,dict) and isinstance(row.get('symbol'),str)] if isinstance(value,list) else []


def right(screen, x, y, msg, size, col):
    screen.text(x-screen.width(msg,size), y, msg, size, col)


def draw_stock(screen, now, feed):
    """Vẽ lên nền đen đã xoá sẵn; biểu tượng pin/Wi-Fi do Display.status vẽ sau."""
    screen.text(46, 20, time.strftime('%H:%M',now), 78, (230,234,221))
    date = f'{WEEKDAYS[now.tm_wday]}, {now.tm_mday} tháng {now.tm_mon}'
    data = feed.data if feed else None
    if not feed or not feed.config:
        screen.text(46, 116, date, 22, DIM)
        screen.text(46, 250, 'Chưa cấu hình bảng chứng khoán', 34, INK)
        for index, line in enumerate((
                'Tạo tệp Apps/GameHub/stock.json trên thẻ SD với nội dung:',
                '{"url": "https://địa-chỉ-máy-chủ-Stock", "token": "vst_..."}',
                'Token tạo trong Stock: Cài đặt, mục MCP cho AI bên ngoài.',
                'Máy cần bật Wi-Fi. Mở lại AOD sau khi lưu tệp.')):
            screen.text(46, 316+index*40, line, 23, MINT if index==1 else DIM)
        return
    if not data:
        screen.text(46, 116, date, 22, DIM)
        screen.text(46, 250, feed.error or 'Đang tải số liệu…', 30, FLAT if feed.error else DIM)
        return
    screen.text(46, 116, date+('   Trong phiên' if data.get('open') else '   Ngoài phiên'), 22, DIM)

    for index, row in enumerate(rows(data.get('indices'))[:2]):
        y = 88+index*38
        price, change = number(row.get('price')), number(row.get('changePct'))
        screen.text(560, y+2, 'VN-Index' if row['symbol']=='VNINDEX' else row['symbol'], 23, DIM)
        if price is not None:
            right(screen, 858, y, points(price), 26, INK)
        if change is not None:
            right(screen, 978, y+2, percent(change), 23, tone(change))

    screen.box(46, 174, 932, 1, LINE)
    portfolio = data.get('portfolio') if isinstance(data.get('portfolio'),dict) else {}
    nav, day, day_pct, cash = (number(portfolio.get(key)) for key in ('nav','dayChange','dayChangePct','cash'))
    screen.text(46, 190, 'TÀI SẢN', 19, MINT)
    screen.text(46, 214, money(nav) if nav is not None else '—', 52, INK)
    if cash is not None:
        screen.text(46, 280, 'Tiền mặt '+money(cash), 21, DIM)
    right(screen, 978, 190, 'HÔM NAY', 19, MINT)
    if day is not None:
        right(screen, 978, 216, signed_money(day), 36, tone(day))
        if day_pct is not None:
            right(screen, 978, 264, percent(day_pct), 24, tone(day))

    screen.box(46, 316, 932, 1, LINE)
    screen.text(46, 332, 'ĐANG GIỮ', 19, MINT)
    for x, label in ((262,'Giá'),(376,'Hôm nay'),(490,'Lãi/lỗ')):
        right(screen, x, 334, label, 17, DIM)
    holdings = rows(data.get('holdings'))[:ROWS]
    for index, row in enumerate(holdings):
        y = 366+index*40
        price, change, pnl = (number(row.get(key)) for key in ('price','changePct','pnlPct'))
        screen.text(46, y, row['symbol'], 27, INK)
        if price is not None:
            right(screen, 262, y+1, thousand(price), 25, tone(change or 0))
        if change is not None:
            right(screen, 376, y+3, percent(change), 22, tone(change))
        if pnl is not None:
            right(screen, 490, y+3, percent(pnl), 22, tone(pnl))
    if not holdings:
        screen.text(46, 368, 'Chưa giữ mã nào', 23, DIM)

    screen.text(540, 332, 'THEO DÕI', 19, MINT)
    watch = rows(data.get('watch'))[:ROWS]
    for index, row in enumerate(watch):
        y = 366+index*40
        price, change = number(row.get('price')), number(row.get('changePct'))
        if row.get('inZone'):
            screen.pill(540, y+12, 10, 10, UP)
        screen.text(560, y, row['symbol'], 27, INK if row.get('watched') else DIM)
        if price is not None:
            right(screen, 770, y+1, thousand(price), 25, tone(change or 0))
        if change is not None:
            right(screen, 882, y+3, percent(change), 22, tone(change))
        if row.get('inZone'):
            right(screen, 978, y+5, 'vùng mua', 18, UP)
        elif not row.get('watched'):
            right(screen, 978, y+5, 'AI', 18, DIM)
    if not watch:
        screen.text(540, 368, 'Chưa có mã theo dõi', 23, DIM)

    screen.box(46, 656, 932, 1, LINE)
    ai = data.get('ai') if isinstance(data.get('ai'),dict) else {}
    screen.text(46, 670, 'AI TỰ GIAO DỊCH', 19, MINT)
    state, color = (('Đang chạy',UP) if ai.get('running') else ('Đã bật',INK) if ai.get('enabled') else ('Đang tắt',DIM))
    screen.text(60+screen.width('AI TỰ GIAO DỊCH',19), 668, state, 21, color)
    waiting = [f"{row['symbol']} {thousand(low)}–{thousand(high)}" for row in rows(ai.get('waiting'))
               for low, high in [(number(row.get('zoneLow')), number(row.get('zoneHigh')))] if low is not None and high is not None]
    if waiting:
        right(screen, 978, 668, 'Chờ mua  '+'   '.join(waiting), 21, FLAT)
    last = ai.get('last') if isinstance(ai.get('last'),dict) else None
    if last and isinstance(last.get('text'),str):
        stamp = last['time']+'   ' if isinstance(last.get('time'),str) else ''
        screen.text(46, 700, stamp+last['text'][:130], 21, DIM, 932)

    updated = time.strftime('%H:%M',feed.fetched) if feed.fetched else ''
    if feed.error:
        screen.text(46, 734, f'{feed.error} – số liệu lúc {updated}', 17, FLAT)
    else:
        screen.text(46, 734, f'Cập nhật {updated}', 17, DIM)
