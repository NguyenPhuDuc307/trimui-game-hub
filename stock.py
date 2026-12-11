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
from functools import lru_cache
from math import sqrt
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
        self.revision = 0
        self.halt = threading.Event()

    @property
    def version(self):
        data = self.data or {}
        now_ms = countdown_clock(data) if not self.error else None
        timers = tuple(chip_timer(o,now_ms) for o in (data.get('pendingOrders') or [])[:10])
        active = focus_orders(data,now_ms)
        selected = focus_index(active,now_ms)
        return self.revision,timers,len(active),selected,chip_timer(active[selected],now_ms) if active else ''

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
        # Older Stock servers include up to three AI orders in the summary endpoint.
        parts = urllib.parse.urlsplit(self.config['url'])
        if 'pendingOrders' not in data and parts.path == SCREEN_PATH:
            url = parts._replace(path='/api/aod').geturl()
            try:
                with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=10,context=context) as response:
                    waiting = json.load(response)['ai']['waiting']
                if isinstance(waiting,list):
                    data.update(pendingOrders=waiting, aiOrdersOnly=True)
            except (OSError, ValueError, KeyError, TypeError):
                pass
        data['_received'] = time.monotonic()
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
            self.revision += 1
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


@lru_cache(maxsize=8)
def card_background(width, height, radius, style):
    """Cache the gradient and decorative area graph at the current card size."""
    ridge = ((0.35, 1), (0.42, .86), (.47, .90), (.53, .73), (.59, .78),
             (.65, .62), (.71, .66), (.77, .50), (.83, .56), (.89, .42),
             (.94, .47), (1, .36))
    palettes = {
        # Kính đen trung tính như giao diện web chế độ tối (nền đen hẳn, thẻ NAV #161616 → #121a20).
        'nav': ((22,22,22), (20,27,33)),
        'panel': ((24,24,24), (28,30,32)),
        'metric': ((34,34,34), (38,40,42)),
        'focus': ((12,36,34), (15,53,46)),
    }
    start, end = palettes[style]
    strips = []
    segment = 0
    for left in range(0, width, 3):
        step = min(3, width-left)
        t = (left+step/2)/width
        edge = min(left, width-left-step)
        inset = round(radius-sqrt(radius**2-(radius-edge-.5)**2)) if edge < radius else 0
        blend = t*t
        base = tuple(round(a+(b-a)*blend) for a,b in zip(start,end))
        strips.append((left,inset,step,height-2*inset,base))
        if style == 'nav' and t >= ridge[0][0]:
            while segment+2 < len(ridge) and t > ridge[segment+1][0]:
                segment += 1
            x0,y0 = ridge[segment]
            x1,y1 = ridge[segment+1]
            top = max(inset, round(height*(y0+(y1-y0)*(t-x0)/(x1-x0))))
            if top < height-inset:
                strips.append((left,top,step,height-inset-top,(base[0]+5,base[1]+9,base[2]+12)))
    return strips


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
        # Older Stock servers identify the NAV panel by its original card geometry.
        style = op.get('style')
        if style is None and x == 40 and w == 944 and radius == 24:
            style = 'nav'
        if style in ('nav','panel','metric'):
            for dx, dy, sw, sh, shade in card_background(w, h, radius, style):
                screen.box(x+dx, y+dy, sw, sh, shade)
            return
        fill = colour(op.get('c'))
        for row in range(radius):
            inset = radius-int((radius*radius-(radius-row-0.5)**2)**0.5+0.5)
            screen.box(x+inset, y+row, w-2*inset, 1, fill)
            screen.box(x+inset, y+h-1-row, w-2*inset, 1, fill)
        screen.box(x, y+radius, w, h-2*radius, fill)
    elif kind=='dot':
        size = whole(op.get('d'),2,400,10)
        screen.pill(whole(op.get('x'),0,1024), y, size, size, colour(op.get('c')))


CANVAS = (0,0,0)
LABEL = (187,210,229)


def panel(screen, x, y, w, h, style='panel', radius=18):
    for dx, dy, sw, sh, shade in card_background(w, h, radius, style):
        screen.box(x+dx, y+dy, sw, sh, shade)


def masthead(screen, title='Chứng khoán'):
    screen.box(0,0,1024,768,CANVAS)
    for i, height in enumerate((9,16,24)):
        screen.box(40+i*8,54-height,5,height,(105,192,245))
    screen.text(78,26,title,30,INK)


def index_values(quote):
    price, delta, pct = (quote.get(k) for k in ('price','change','changePct'))
    if not all(isinstance(n,(int,float)) for n in (price,delta,pct)):
        return '—', 'Chưa có dữ liệu', LABEL
    tone = (105,214,160) if delta>0 else (255,126,134) if delta<0 else FLAT
    value = format(price,',.2f').translate(str.maketrans(',.','.,'))
    movement = f'{delta:+.2f} ({pct:+.2f}%)'.replace('.',',')
    return value, movement, tone


def chip_price(value):
    return format(value,',.0f').replace(',','.') if isinstance(value,(int,float)) and value>0 else '—'


def order_gap(order):
    price, low, high = (order.get(k) for k in ('lastPrice','zoneLow','zoneHigh'))
    if (order.get('status') != 'waiting' or
            not all(isinstance(v,(int,float)) and v>0 for v in (price,low,high)) or low>high):
        return None
    return max(low-price,price-high,0)/price*100


def order_chip_colors(order):
    gap = order_gap(order)
    if gap is None:
        return (41,53,68), LABEL
    if gap == 0:
        background, accent = (12,65,53), (52,211,153)
    elif gap <= 1:
        background, accent = (76,55,16), (255,191,47)
    else:
        background, accent = (16,54,80), (56,189,248)
    return background, accent


def draw_index_chart(screen,chart,x,y,w,h,tone):
    points = chart.get('points',[])
    if not points:
        return
    reference = chart.get('reference')
    values = [value for _,value in points]
    if reference is not None:
        values.append(reference)
    low,high = min(values),max(values)
    def ypos(value):
        return y+h//2 if high==low else y+2+round((high-value)/(high-low)*(h-5))
    if reference is not None:
        dash_top = ypos(reference)-1
        for dx in range(0,w,12):
            screen.box(x+dx,dash_top,min(7,w-dx),3,(119,136,152))
    previous = None
    for stamp,value in points:
        minute = (stamp//60+420)%1440-540
        # Nén giờ nghỉ trưa giống đồ thị trên web.
        minute -= min(90,max(0,minute-150))
        point = (x+2+round(min(270,max(0,minute))*(w-5)/270),ypos(value))
        if previous:
            x0,y0 = previous
            x1,y1 = point
            for dx,dy in ((0,0),(-1,0),(1,0),(0,-1),(0,1)):
                screen.line(x0+dx,y0+dy,x1+dx,y1+dy,tone)
        previous = point
    screen.box(previous[0]-2,previous[1]-2,5,5,tone)


def nearest_order_text(orders):
    candidates = [(order_gap(o),o) for o in orders if o.get('status')=='waiting']
    known = [(gap,o) for gap,o in candidates if gap is not None]
    if not known:
        return None
    gap,order = min(known,key=lambda pair:(pair[0],bool(pair[1].get('blocked')),-(pair[1].get('heldSeconds') or 0)))
    symbol = order.get('symbol','—')
    if gap:
        return f'{symbol} · cách vùng mua {gap:.2f}%'.replace('.',',')
    if order.get('blocked'):
        return f"{symbol} · {order['blocked']}"
    return f'{symbol} · trong vùng mua'


def countdown_clock(data):
    stamp,received = data.get('serverTimeMs'),data.get('_received')
    if stamp is not None and received is not None:
        return stamp+1000*(time.monotonic()-received)
    return None


def chip_timer(order,now_ms):
    minutes,held,checked = (order.get(k) for k in ('holdMinutes','heldSeconds','checkedAtMs'))
    if (now_ms is None or checked is None or now_ms-checked>60_000 or not minutes
            or held is None or order.get('blocked') or order.get('session') or order_gap(order)!=0):
        return ''
    elapsed = held+int(max(0,now_ms-checked)//1000)
    remaining = max(0,minutes*60-elapsed)
    return f'{remaining//60}:{remaining%60:02d}' if remaining else 'Chờ xét'


def focus_orders(data,now_ms):
    if now_ms is None:
        return []
    return [o for o in data.get('pendingOrders') or []
            if order_gap(o)==0 and o.get('checkedAtMs') is not None
            and 0<=now_ms-o['checkedAtMs']<=60_000]


def focus_index(orders,now_ms):
    return int(now_ms//10_000)%len(orders) if orders else 0


def wrapped_lines(screen,text,size,width):
    lines = []
    line = ''
    for word in text.split():
        combined = (line+' '+word).strip()
        if line and screen.width(combined,size)>width:
            lines.append(line)
            line = ''
        while screen.width(word,size)>width:
            end = max(1,len(word)//2)
            while end>1 and screen.width(word[:end],size)>width:
                end -= 1
            lines.append(word[:end])
            word = word[end:]
        line = (line+' '+word).strip()
    if line:
        lines.append(line)
    return lines


def draw_session_chart(screen,chart,x,y,w,h,tone):
    if not chart.get('points'):
        screen.text(x,y,'Chưa có dữ liệu phiên',17,LABEL,w)
        return
    draw_index_chart(screen,chart,x,y,w,h,tone)
    screen.text(x,y+h+7,'9h',16,LABEL)
    screen.text(x+w-screen.width('15h',16),y+h+7,'15h',16,LABEL)


def session_name(clock,trading_day,board):
    minute = clock.tm_hour*60+clock.tm_min
    if not trading_day or minute>=900:
        return 'Đóng cửa'
    if minute<540:
        return 'Chờ mở cửa'
    if minute<555 and board=='HOSE':
        return 'ATO'
    if minute<690:
        return 'Phiên sáng'
    if minute<780:
        return 'Nghỉ trưa'
    if minute<870 or board=='UPCOM':
        return 'Phiên chiều'
    if minute<885:
        return 'ATC'
    return 'PLO' if board=='HNX' else 'Thỏa thuận'


def draw_market_clock(screen,clock,trading_day,board,x,y,size):
    digits = time.strftime('%H:%M',clock)
    screen.text(x,y,digits,size,INK)
    screen.text(x+screen.width(digits,size)+14,y+size//2-3,session_name(clock,trading_day,board),22,LABEL)


def draw_focus_order(screen,now,orders,pending,markets,now_ms,portrait,trading_day):
    index = focus_index(orders,now_ms)
    order = orders[index]
    width,height = (768,1024) if portrait else (1024,768)
    margin = 24
    others = [o for o in pending if o is not order]
    rail = (160 if portrait else 204) if others else 0
    card_x = margin+rail
    accent = (52,211,153)
    screen.box(0,0,width,height,CANVAS)
    market = markets.get(order.get('symbol')) or {}
    board = (market.get('quote') or {}).get('board') or 'HOSE'
    draw_market_clock(screen,now,trading_day,board,margin,16,38)
    if others:
        row_height = min(46,(height-100)//len(others))
        for i,other in enumerate(others):
            y = 110+i*row_height
            _,tone = order_chip_colors(other)
            symbol = other.get('symbol') or '—'
            price = chip_price(other.get('lastPrice'))
            screen.text(margin+2,y,symbol,22,tone)
            screen.text(card_x-14-screen.width(price,20),y+2,price,20,INK)
            screen.box(margin+2,y+row_height-6,rail-16,1,(37,48,58))
    symbol = order.get('symbol') or '—'
    current = chip_price(order.get('lastPrice'))
    size = 54 if portrait else 64
    room = width-margin-card_x
    screen.text(card_x,84,symbol,size,INK)
    screen.text(card_x+screen.width(symbol,size)+16,84,current,size,INK)
    price = order.get('session') or 'LO '+chip_price(order.get('price'))
    timer = chip_timer(order,now_ms)
    status = order.get('blocked') or ('Giữ vùng · còn '+timer if timer and timer!='Chờ xét' else 'Chờ máy chủ xét lệnh')
    ref = (market.get('quote') or {}).get('ref')
    last = order.get('lastPrice')
    if ref and last:
        change = 100*(last-ref)/ref
        move = f'{change:+.2f}%'.replace('.',',')+' so với TC'
        screen.text(card_x,166,move,23,(255,142,150) if change<0 else accent if change>0 else LABEL)
    for i,line in enumerate(wrapped_lines(screen,status,25,room)[:3]):
        screen.text(card_x,215+i*32,line,25,accent,room)

    plot_y = 322
    chart_h = 264 if portrait else 198
    chart = market.get('chart') or {}
    screen.text(card_x,plot_y,'Giá trong phiên',21,LABEL)
    reference = chart.get('reference')
    if reference:
        label = 'TC '+chip_price(reference)
        screen.text(width-margin-screen.width(label,20),plot_y,label,20,LABEL)
    _,_,tone = index_values(market.get('quote') or {})
    draw_session_chart(screen,chart,card_x,plot_y+39,room,chart_h-78,tone)
    plan_y = plot_y+chart_h+26
    screen.text(card_x,plan_y,'Lệnh mua',24,INK)
    quantity = chip_price(order.get('quantity'))
    summary = f'{price}  ×  {quantity} cp'
    screen.text(width-margin-screen.width(summary,22),plan_y+2,summary,22,LABEL)
    screen.box(card_x,plan_y+40,room,1,(50,69,83))
    metrics = [('Vùng mua',chip_price(order.get('zoneLow'))+'–'+chip_price(order.get('zoneHigh')),INK),
               ('Cắt lỗ',chip_price(order.get('stopLoss')),(251,153,155)),
               ('Chốt lời',chip_price(order.get('takeProfit')),accent)]
    cols = 2 if portrait else 3
    if portrait:
        metrics.insert(1,('Thời gian giữ',str(order.get('holdMinutes') or 0)+' phút',INK))
    for j,(label,value,tone) in enumerate(metrics):
        xx = card_x+(j%cols)*(room//cols)
        yy = plan_y+55+(j//cols)*76
        screen.text(xx,yy,label,18,LABEL)
        screen.text(xx,yy+22,value,24,tone,room//cols-6)
    if order.get('requireBuyers'):
        yy = plan_y+(219 if portrait else 125)
        screen.text(card_x,yy,'Điều kiện: mua chủ động ≥ bán chủ động',19,LABEL,room)


def draw_dashboard(screen, now, data, portrait=False, now_ms=None):
    width,height = (768,1024) if portrait else (1024,768)
    margin = 40 if portrait else 56
    stamp = now_ms if now_ms is not None else countdown_clock(data)
    now = time.gmtime((stamp/1000 if stamp is not None else time.time())+7*3600)
    trading_day = data.get('tradingDay',now.tm_wday<5)
    active = focus_orders(data,now_ms)
    if active:
        draw_focus_order(screen,now,active,data['pendingOrders'],data.get('focusMarkets') or {},now_ms,portrait,trading_day)
        return
    orders = data.get('pendingOrders')
    count = min(len(orders or []),10)
    nearest = nearest_order_text(orders) if orders else None
    per_row = min(max(1,count),3 if portrait else 4)
    title = 'Lệnh chờ AI' if data.get('aiOrdersOnly') else 'Lệnh chờ'
    start = margin
    max_width = (width-2*margin-(per_row-1)*8)//per_row
    visible_orders = list((orders or [])[:count])
    if len(orders or [])>count:
        visible_orders[-1] = {}
    chip_height = 64
    row_pitch = chip_height+(11 if portrait else 6)
    rows = (count+per_row-1)//per_row
    order_height = 40+chip_height+(rows-1)*row_pitch if rows else 32
    title_y = 130 if portrait else (height-272-order_height-24+92)//2
    chips_y = title_y+40
    top = title_y+order_height+24
    market_bottom = height-margin if portrait else top+272
    screen.box(0,0,width,height,CANVAS)
    draw_market_clock(screen,now,trading_day,'HOSE',margin,22 if portrait else title_y-100,70)
    indices = {q.get('symbol'):q for q in data.get('indices',[]) if isinstance(q,dict)}
    markets = (('VNINDEX','VN-Index'),('VN30','VN30'),('HNX','HNX-Index'),('HNX30','HNX30'))
    charts = data.get('charts') or {'VNINDEX':data.get('vnChart') or {}}
    columns = 2 if portrait else 4
    cell_width = (width-2*margin)//columns
    cell_height = (market_bottom-top)//(len(markets)//columns)
    for i,(symbol,name) in enumerate(markets):
        col,row = i%columns,i//columns
        x,y = margin+col*cell_width,top+row*cell_height
        if col:
            screen.box(x,y+12,1,cell_height-24,(50,78,102))
        if row:
            screen.box(x+12,y,cell_width-24,1,(50,78,102))
        x += 16
        w = cell_width-32
        value,movement,tone = index_values(indices.get(symbol,{}))
        screen.text(x,y+10,name,22,LABEL,w)
        screen.text(x,y+40,value,34,INK,w)
        screen.text(x,y+83,movement,20,tone,w)
        chart = charts.get(symbol) or {}
        draw_session_chart(screen,chart,x,y+118,w,cell_height-154,tone)

    if not orders:
        message = 'Chưa tải được lệnh chờ' if orders is None else 'Không có lệnh chờ'
        screen.text(margin,title_y,message,24,LABEL)
        return
    screen.text(margin,title_y,title,23,LABEL)
    if nearest:
        x = margin+screen.width(title,23)+22
        screen.text(x,title_y,nearest,21,LABEL,width-margin-x)
    for i,order in enumerate(visible_orders):
        x = start+(i%per_row)*(max_width+8)
        y = chips_y+(i//per_row)*row_pitch
        in_zone = order_gap(order)==0
        overflow = i == 9 and len(orders)>10
        bg,accent = order_chip_colors(order)
        border = 2 if in_zone else 0
        if border:
            screen.pill(x,y,max_width,chip_height,accent)
        screen.pill(x+border,y+border,max_width-2*border,chip_height-2*border,bg)
        if overflow:
            screen.text(x+12,y+14,f'+{len(orders)-9} lệnh',21,accent)
            continue
        symbol = str(order.get('symbol') or '—')
        current = chip_price(order.get('lastPrice'))
        timer = chip_timer(order,now_ms)
        screen.text(x+18,y+(2 if in_zone else 6),f'{symbol}  {current}',26 if in_zone else 21,accent,max_width-36)
        detail = order.get('session') or chip_price(order.get('price'))
        detail_y = y+34
        timer_width = screen.width(timer,21)+8 if timer else 0
        screen.text(x+18,detail_y,detail,18,INK,max_width-36-timer_width)
        if timer:
            screen.text(x+max_width-18-screen.width(timer,21),detail_y,timer,21,INK)


def dashboard_mode(feed):
    """Kênh của máy chủ Stock (có chỉ số hoặc ô NAV) — vẽ bằng bố cục riêng, không chỉ chép lệnh vẽ."""
    ops = feed.data.get('ops') or []
    return ('indices' in feed.data or urllib.parse.urlsplit(feed.config['url']).path == SCREEN_PATH
            or any(isinstance(op,dict) and op.get('s') == 'Tài sản ròng (NAV)' for op in ops[:MAX_OPS]))


def stock_slides(feed):
    """Các slide vẽ được với số liệu hiện có: Thị trường (chỉ số, lệnh chờ) và Tài sản (NAV, mã đang giữ — bố cục
    máy chủ dựng). Có lệnh đang trong vùng mua thì chỉ giữ một màn theo dõi lệnh đó."""
    if not feed or not feed.config or not feed.data or not dashboard_mode(feed):
        return ('market',)
    data = feed.data
    if not feed.error and focus_orders(data,countdown_clock(data)):
        return ('market',)
    if not any(isinstance(op,dict) for op in data['ops'][:MAX_OPS]):
        return ('market',)
    return ('market','portfolio')


def draw_slide_dots(screen, portrait):
    """Chấm báo slide ở đáy màn hình; kèm dòng nhắc ngắn khi vừa bật/tắt tự chuyển."""
    slides = getattr(screen,'aod_slides',())
    if len(slides) < 2:
        return
    width,height = (768,1024) if portrait else (1024,768)
    current = getattr(screen,'aod_slide','market')
    d,gap = 10,12
    total = len(slides)*d+(len(slides)-1)*gap
    x,y = (width-total)//2,height-16
    for i,name in enumerate(slides):
        screen.pill(x+i*(d+gap),y,d,d,INK if name==current else (70,70,70))
    note = getattr(screen,'aod_note','')
    if note:
        screen.text(x+total+16,y-7,note,17,DIM)


def draw_notice(screen, now, title, lines=(), title_colour=INK):
    masthead(screen)
    panel(screen,40,88,944,150,'nav')
    panel(screen,40,250,944,270)
    screen.text(68, 90, time.strftime('%H:%M',now), 78, INK)
    screen.text(68, 192, f'{WEEKDAYS[now.tm_wday]}, {now.tm_mday} tháng {now.tm_mon}', 22, DIM)
    screen.text(68, 271, title, 34, title_colour)
    for index, line in enumerate(lines):
        screen.text(68, 335+index*40, line, 23, DIM)


def draw_stock(screen, now, feed, portrait=False):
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
    ops = [op for op in feed.data['ops'][:MAX_OPS] if isinstance(op,dict)]
    if dashboard_mode(feed):
        if getattr(screen,'aod_slide','market') == 'portfolio':
            # Slide Tài sản: bố cục khung ngang 1024 × 768 do máy chủ dựng.
            screen.box(0,0,1024,768,CANVAS)
            for op in ops:
                draw_op(screen,op,now)
        else:
            draw_dashboard(screen,now,feed.data,portrait,None if feed.error else countdown_clock(feed.data))
        draw_slide_dots(screen,portrait)
    else:
        for op in ops:
            draw_op(screen,op,now)
    if feed.error:
        # Mất kết nối: giữ màn hình cũ và ghi đè dòng trạng thái ở đáy.
        updated = time.strftime('%H:%M',feed.fetched) if feed.fetched else ''
        screen.box(0, 987 if portrait else 728, 768 if portrait else 1024, 37, CANVAS)
        screen.text(46, 993 if portrait else 734, f'{feed.error} – số liệu lúc {updated}', 17, FLAT)
