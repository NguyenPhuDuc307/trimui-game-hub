"""Mặt AOD "Chứng khoán": màn hình do máy chủ dựng.

Máy chỉ tải đường dẫn kênh (đặt trong Cài đặt Game Hub hoặc stock.json) rồi vẽ đúng danh sách lệnh nhận về:
chữ, ô màu (vuông hoặc bo góc), chấm tròn và đồng hồ theo giờ của máy. Bố cục, màu và nội dung do máy chủ quyết định, nên đổi giao diện
chỉ cần sửa ở máy chủ, không phải chép lại Game Hub.

stock.json: {"url": "https://máy-chủ/api/aod/screen?key=vst_..."}; có thể tách token ra trường "token" và thêm
"cafile" khi máy thiếu chứng chỉ gốc. Số liệu được tải ở luồng nền để vòng lặp AOD không đứng khi mạng chậm.
"""
import json
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CONFIG = Path(__file__).resolve().parent/'stock.json'
SCREEN_PATH = '/api/aod/screen'
INK = (240,245,249)
DIM = (150,166,182)
MINT = (139,215,192)
FLAT = (232,196,92)
MAX_OPS = 600
# Python trên StockOS trỏ tới /usr/lib/ssl không tồn tại; chứng chỉ gốc của hệ thống nằm ở đây.
CA_BUNDLES = ('/etc/ssl/certs/ca-certificates.crt', '/etc/ssl/cert.pem')
WEEKDAYS = ('Thứ hai','Thứ ba','Thứ tư','Thứ năm','Thứ sáu','Thứ bảy','Chủ nhật')


def read_config():
    try:
        config = json.loads(CONFIG.read_text())
    except (OSError, ValueError):
        return {}
    return config if isinstance(config,dict) else {}


def channel_url(url):
    """Chỉ nhập địa chỉ máy chủ thì tự trỏ tới bản vẽ mặc định."""
    parts = urllib.parse.urlsplit(url.strip())
    if parts.scheme not in ('https','http') or not parts.netloc:
        return None
    if parts.path in ('','/'):
        parts = parts._replace(path=SCREEN_PATH)
    return urllib.parse.urlunsplit(parts)


def load_config():
    config = read_config()
    url = channel_url(config['url']) if isinstance(config.get('url'),str) else None
    if not url:
        return None
    token = config.get('token')
    return {'url': url, 'token': token if isinstance(token,str) and token else None, 'cafile': config.get('cafile') or None}


def saved_url():
    url = read_config().get('url')
    return url if isinstance(url,str) else ''


def save_url(url):
    config = read_config()
    config['url'] = url.strip()
    tmp = CONFIG.with_suffix('.tmp')
    tmp.write_text(json.dumps(config,ensure_ascii=False)+'\n')
    tmp.replace(CONFIG)


def channel_label():
    """Tên hiện trong Cài đặt: chỉ máy chủ và đường dẫn, không lộ khoá trong tham số."""
    url = saved_url()
    if not url:
        return 'Chưa đặt'
    target = channel_url(url)
    if not target:
        return 'Đường dẫn sai'
    parts = urllib.parse.urlsplit(target)
    return parts.netloc+parts.path


class Feed:
    """Tải bản vẽ định kỳ; máy chủ cho biết số giây chờ (refresh), đang lỗi thì thử lại sau 20 giây."""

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
        headers = {'User-Agent': 'GameHub-AOD'}
        if self.config['token']:
            headers['Authorization'] = 'Bearer '+self.config['token']
        request = urllib.request.Request(self.config['url'], headers=headers)
        cafile = self.config['cafile'] or next((path for path in CA_BUNDLES if Path(path).is_file()), None)
        context = ssl.create_default_context(cafile=cafile)
        with urllib.request.urlopen(request,timeout=10,context=context) as response:
            data = json.loads(response.read())
        if not isinstance(data,dict) or not isinstance(data.get('ops'),list):
            raise ValueError('not a screen')
        return data

    def run(self):
        while not self.halt.is_set():
            try:
                self.data = self.fetch()
                self.fetched = time.localtime()
                self.error = ''
            except urllib.error.HTTPError as exc:
                # Máy chủ bản cũ chưa có kênh này cũng trả 401 (đòi đăng nhập), khác với 401 do sai khoá.
                body = exc.read(300).decode('utf-8','replace') if exc.code==401 else ''
                self.error = ('Máy chủ chưa có kênh này, cần cập nhật máy chủ' if 'Chưa đăng nhập' in body else
                              'Khoá truy cập sai hoặc đã bị thu hồi' if exc.code==401 else
                              'Đường dẫn kênh không tồn tại' if exc.code==404 else f'Máy chủ báo lỗi {exc.code}')
            except ssl.SSLError:
                self.error = 'Không xác thực được chứng chỉ máy chủ'
            except ValueError:
                self.error = 'Đường dẫn không trả về bản vẽ màn hình'
            except OSError:
                self.error = 'Không kết nối được máy chủ'
            self.version += 1
            refresh = self.data.get('refresh') if self.data else None
            wait = refresh if isinstance(refresh,(int,float)) and not isinstance(refresh,bool) else 60
            self.halt.wait(20 if self.error else min(max(wait,5),3600))


def whole(value, low, high, default=0):
    if isinstance(value,bool) or not isinstance(value,(int,float)):
        return default
    return int(min(max(value,low),high))


def colour(value):
    if isinstance(value,list) and len(value)==3 and all(isinstance(part,int) and not isinstance(part,bool) and 0<=part<=255 for part in value):
        return tuple(value)
    return INK


def aligned(screen, op, msg, size):
    x = whole(op.get('x'),-2048,2048)
    if op.get('a')=='r':
        return x-screen.width(msg,size)
    if op.get('a')=='c':
        return x-screen.width(msg,size)//2
    return x


def draw_op(screen, op, now):
    kind = op.get('t')
    y = whole(op.get('y'),-2048,2048)
    if kind in ('text','clock'):
        if kind=='clock':
            pattern = op.get('f')
            msg = time.strftime(pattern[:24],now) if isinstance(pattern,str) else ''
        else:
            msg = op.get('s')
        if not isinstance(msg,str) or not msg:
            return
        msg = msg[:240]
        size = whole(op.get('z'),8,220,22)
        limit = whole(op.get('w'),0,1024) or None
        screen.text(aligned(screen,op,msg,size), y, msg, size, colour(op.get('c')), limit)
    elif kind=='box':
        screen.box(whole(op.get('x'),0,1024), y, whole(op.get('w'),0,1024), whole(op.get('h'),0,768), colour(op.get('c')))
    elif kind=='run':
        # Nhiều đoạn chữ nối liền trên một dòng, mỗi đoạn một màu.
        size = whole(op.get('z'),8,220,22)
        x = whole(op.get('x'),-2048,2048)
        parts = op.get('p') if isinstance(op.get('p'),list) else []
        for part in parts[:8]:
            if isinstance(part,list) and len(part)==2 and isinstance(part[0],str) and part[0]:
                piece = part[0][:120]
                screen.text(x, y, piece, size, colour(part[1]))
                x += screen.width(piece,size)
    elif kind=='rbox':
        # Ô bo góc: các hàng ở góc thụt vào theo cung tròn, phần giữa là một ô đặc.
        x, w, h = whole(op.get('x'),0,1024), whole(op.get('w'),0,1024), whole(op.get('h'),0,768)
        radius = min(whole(op.get('r'),0,64,12), w//2, h//2)
        fill = colour(op.get('c'))
        for row in range(radius):
            inset = radius-int((radius*radius-(radius-row-0.5)**2)**0.5+0.5)
            screen.box(x+inset, y+row, w-2*inset, 1, fill)
            screen.box(x+inset, y+h-1-row, w-2*inset, 1, fill)
        screen.box(x, y+radius, w, h-2*radius, fill)
    elif kind=='dot':
        size = whole(op.get('d'),2,400,10)
        screen.pill(whole(op.get('x'),0,1024), y, size, size, colour(op.get('c')))


def draw_notice(screen, now, title, lines=(), title_colour=INK):
    screen.text(46, 20, time.strftime('%H:%M',now), 78, (230,234,221))
    screen.text(46, 116, f'{WEEKDAYS[now.tm_wday]}, {now.tm_mday} tháng {now.tm_mon}', 22, DIM)
    screen.text(46, 250, title, 34, title_colour)
    for index, line in enumerate(lines):
        screen.text(46, 316+index*40, line, 23, DIM)


def draw_stock(screen, now, feed):
    """Vẽ lên nền đen đã xoá sẵn; biểu tượng pin/Wi-Fi do Display.status vẽ sau."""
    if not feed or not feed.config:
        draw_notice(screen, now, 'Chưa đặt kênh chứng khoán', (
            'Vào Ứng dụng, Cài đặt Game Hub, mục Kênh chứng khoán để nhập đường dẫn.',
            'Đường dẫn lấy từ máy chủ Stock, dạng https://máy-chủ/api/aod/screen?key=vst_...',
            'Khoá vst_ tạo trong Stock: Cài đặt, mục MCP cho AI bên ngoài.',
            'Máy cần bật Wi-Fi.'))
        return
    if not feed.data:
        draw_notice(screen, now, feed.error or 'Đang tải số liệu…', title_colour=FLAT if feed.error else DIM)
        return
    for op in feed.data['ops'][:MAX_OPS]:
        if isinstance(op,dict):
            draw_op(screen, op, now)
    if feed.error:
        # Mất kết nối: giữ màn hình cũ và ghi đè dòng trạng thái ở đáy.
        updated = time.strftime('%H:%M',feed.fetched) if feed.fetched else ''
        screen.box(0, 728, 1024, 40, (0,0,0))
        screen.text(46, 734, f'{feed.error} – số liệu lúc {updated}', 17, FLAT)
