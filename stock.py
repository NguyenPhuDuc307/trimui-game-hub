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


# Slide thêm do máy chủ Stock dựng: khoá cài đặt Game Hub → mã slide gửi qua ?slides=.
SERVER_SLIDES = (('aod_s_leaders','leaders'),('aod_s_news','news'),('aod_s_events','events'),
                 ('aod_s_flows','flows'),('aod_s_clock','clock'))
SLIDE_TITLES = {'market':'Thị trường','portfolio':'Tài sản'}


def with_slides(url, ids):
    """Thêm ?slides=a,b vào đường dẫn kênh (thay giá trị cũ nếu có)."""
    parts = urllib.parse.urlsplit(url)
    query = [(k,v) for k,v in urllib.parse.parse_qsl(parts.query,keep_blank_values=True) if k!='slides']
    if ids:
        query.append(('slides',','.join(ids)))
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query,safe=',')))


class Feed:
    """Tải bản vẽ định kỳ; máy chủ cho biết số giây chờ (refresh), đang lỗi thì thử lại sau 20 giây."""

    def __init__(self, prefs=None):
        prefs = prefs or {}
        self.portfolio = prefs.get('aod_s_portfolio',True)
        self.extra = tuple(slide for key,slide in SERVER_SLIDES if prefs.get(key,key!='aod_s_clock'))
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
        url = self.config['url']
        if urllib.parse.urlsplit(url).path == SCREEN_PATH:
            url = with_slides(url,self.extra)
        request = urllib.request.Request(url, headers=headers)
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
        screen.box(whole(op.get('x'),0,1024), y, whole(op.get('w'),0,1024), whole(op.get('h'),0,1024), colour(op.get('c')))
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
        x, w, h = whole(op.get('x'),0,1024), whole(op.get('w'),0,1024), whole(op.get('h'),0,1024)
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


def kprice(value):
    """Giá theo nghìn đồng như bảng trên web: 23510 → 23,51."""
    if not isinstance(value,(int,float)) or value<=0:
        return '—'
    return f'{value/1000:,.2f}'.rstrip('0').rstrip('.').translate(str.maketrans(',.','.,'))


def draw_index_strip(screen,indices,x,y,width,portrait):
    """Bốn chỉ số gọn, không biểu đồ: một hàng khi ngang, lưới 2 × 2 khi dọc. Trả về đáy dải."""
    markets = (('VNINDEX','VN-Index'),('VN30','VN30'),('HNX','HNX-Index'),('HNX30','HNX30'))
    columns = 2 if portrait else 4
    cell_w,cell_h = width//columns,100
    for i,(symbol,name) in enumerate(markets):
        col,row = i%columns,i//columns
        cx,cy = x+col*cell_w,y+row*cell_h
        if col:
            screen.box(cx,cy+10,1,cell_h-20,(50,78,102))
        if row:
            screen.box(cx+12,cy,cell_w-24,1,(50,78,102))
        value,movement,tone = index_values(indices.get(symbol,{}))
        inner = cx+(16 if col else 0)
        screen.text(inner,cy+8,name,20,LABEL,cell_w-28)
        screen.text(inner,cy+34,value,32,INK,cell_w-28)
        screen.text(inner,cy+72,movement,18,tone,cell_w-28)
    return y+cell_h*((len(markets)+columns-1)//columns)


def draw_watch(screen,watch,x,y,width,bottom,portrait):
    """Mã theo dõi (Theo dõi + mã AI khuyến nghị): giá, % hôm nay và vùng mua; mã đang trong vùng tô xanh."""
    screen.text(x,y,'Mã theo dõi',23,LABEL)
    if not watch:
        screen.text(x+screen.width('Mã theo dõi',23)+22,y+2,'Chưa có mã nào',21,DIM)
        return
    columns = 1 if portrait else 2
    gap = 32
    col_w = (width-(columns-1)*gap)//columns
    row_h = 46
    # Chia đều cho các cột, mỗi cột không quá số dòng vừa khoảng trống.
    per_col = min(max(0,(bottom-(y+40))//row_h),-(-len(watch)//columns))
    if not per_col:
        return
    accent = (52,211,153)
    for i,item in enumerate(watch[:per_col*columns]):
        col,row = i//per_col,i%per_col
        cx,cy = x+col*(col_w+gap),y+40+row*row_h
        screen.box(cx,cy-6,col_w,1,(37,48,58))
        symbol = str(item.get('symbol') or '—')
        screen.text(cx,cy+2,symbol,24,accent if item.get('inZone') else INK)
        if not item.get('watched'):
            screen.text(cx+screen.width(symbol,24)+8,cy+9,'AI',15,DIM)
        change = item.get('changePct')
        tone = (105,214,160) if isinstance(change,(int,float)) and change>0 else (255,126,134) if isinstance(change,(int,float)) and change<0 else FLAT
        price_x,pct_x = cx+(250 if portrait else 175),cx+(370 if portrait else 275)
        price = kprice(item.get('price'))
        screen.text(price_x-screen.width(price,23),cy+3,price,23,tone)
        if isinstance(change,(int,float)):
            move = f'{change:+.2f}%'.replace('.',',')
            screen.text(pct_x-screen.width(move,19),cy+6,move,19,tone)
        low,high = item.get('zoneLow'),item.get('zoneHigh')
        if item.get('inZone'):
            zone,zone_tone = 'Trong vùng mua',accent
        elif isinstance(high,(int,float)):
            zone = kprice(low) if low==high or not isinstance(low,(int,float)) else f'{kprice(low)}–{kprice(high)}'
            zone,zone_tone = ('Vùng ' if portrait else '')+zone,LABEL
        else:
            zone,zone_tone = '',LABEL
        if zone:
            room = cx+col_w-pct_x-16
            shown = zone if screen.width(zone,18)<=room else zone.replace('Vùng ','')
            screen.text(cx+col_w-min(screen.width(shown,18),room),cy+7,shown,18,zone_tone,room)


def draw_ai(screen,ai,x,y,width):
    """Trạng thái AI tự giao dịch và kết luận lượt phân tích gần nhất, tối đa hai dòng."""
    if not isinstance(ai,dict):
        return
    state = 'Đang phân tích…' if ai.get('running') else 'Bật' if ai.get('enabled') else 'Tắt'
    title = 'AI tự giao dịch'
    screen.text(x,y,title,21,LABEL)
    screen.text(x+screen.width(title,21)+14,y,state,21,(52,211,153) if ai.get('enabled') or ai.get('running') else DIM)
    last = ai.get('last') if isinstance(ai.get('last'),dict) else None
    if last and last.get('text'):
        line = f"{last.get('time') or ''} · {last['text']}".strip(' ·')
        for i,part in enumerate(wrapped_lines(screen,line,19,width)[:2]):
            screen.text(x,y+32+i*27,part,19,INK if i==0 else LABEL,width)


def draw_dashboard(screen, now, data, portrait=False, now_ms=None):
    """Slide Thị trường: giờ + phiên, dải chỉ số gọn (không biểu đồ), lệnh chờ, mã theo dõi và AI tự giao dịch."""
    width,height = (768,1024) if portrait else (1024,768)
    margin = 40 if portrait else 56
    stamp = now_ms if now_ms is not None else countdown_clock(data)
    now = time.gmtime((stamp/1000 if stamp is not None else time.time())+7*3600)
    trading_day = data.get('tradingDay',now.tm_wday<5)
    active = focus_orders(data,now_ms)
    if active:
        draw_focus_order(screen,now,active,data['pendingOrders'],data.get('focusMarkets') or {},now_ms,portrait,trading_day)
        return
    screen.box(0,0,width,height,CANVAS)
    inner = width-2*margin
    draw_market_clock(screen,now,trading_day,'HOSE',margin,22,70)
    indices = {q.get('symbol'):q for q in data.get('indices',[]) if isinstance(q,dict)}
    y = draw_index_strip(screen,indices,margin,118,inner,portrait)+20

    # Lệnh chờ: thẻ như cũ, dòng tiêu đề kèm lệnh gần vùng mua nhất.
    orders = data.get('pendingOrders')
    count = min(len(orders or []),10)
    if not orders:
        screen.text(margin,y,'Chưa tải được lệnh chờ' if orders is None else 'Không có lệnh chờ',22,DIM)
        y += 46
    else:
        title = 'Lệnh chờ AI' if data.get('aiOrdersOnly') else 'Lệnh chờ'
        screen.text(margin,y,title,23,LABEL)
        nearest = nearest_order_text(orders)
        if nearest:
            x = margin+screen.width(title,23)+22
            screen.text(x,y,nearest,21,LABEL,width-margin-x)
        per_row = min(max(1,count),3 if portrait else 4)
        max_width = (inner-(per_row-1)*8)//per_row
        visible_orders = list(orders[:count])
        if len(orders)>count:
            visible_orders[-1] = {}
        chip_height,row_pitch = 64,72
        for i,order in enumerate(visible_orders):
            x = margin+(i%per_row)*(max_width+8)
            cy = y+40+(i//per_row)*row_pitch
            in_zone = order_gap(order)==0
            bg,accent = order_chip_colors(order)
            border = 2 if in_zone else 0
            if border:
                screen.pill(x,cy,max_width,chip_height,accent)
            screen.pill(x+border,cy+border,max_width-2*border,chip_height-2*border,bg)
            if i == 9 and len(orders)>10:
                screen.text(x+12,cy+14,f'+{len(orders)-9} lệnh',21,accent)
                continue
            symbol = str(order.get('symbol') or '—')
            timer = chip_timer(order,now_ms)
            screen.text(x+18,cy+(2 if in_zone else 6),f'{symbol}  {chip_price(order.get("lastPrice"))}',26 if in_zone else 21,accent,max_width-36)
            detail = order.get('session') or chip_price(order.get('price'))
            timer_width = screen.width(timer,21)+8 if timer else 0
            screen.text(x+18,cy+34,detail,18,INK,max_width-36-timer_width)
            if timer:
                screen.text(x+max_width-18-screen.width(timer,21),cy+34,timer,21,INK)
        y += 40+((count+per_row-1)//per_row)*row_pitch+14

    # AI ở đáy, mã theo dõi lấp phần giữa.
    ai = data.get('ai')
    ai_y = height-margin-86 if isinstance(ai,dict) else height-margin
    if isinstance(ai,dict):
        screen.box(margin,ai_y-14,inner,1,(50,78,102))
        draw_ai(screen,ai,margin,ai_y,inner)
    if 'watch' in data:
        draw_watch(screen,data.get('watch') or [],margin,y,inner,ai_y-20,portrait)


def server_slide(data, slide):
    """Slide máy chủ dựng: 'portfolio' nằm ở ops/portrait của bản vẽ, slide thêm nằm trong data['slides']."""
    if not isinstance(data,dict):
        return None
    if slide == 'portfolio':
        return data
    for item in data.get('slides') or []:
        if isinstance(item,dict) and item.get('id') == slide and isinstance(item.get('ops'),list) and item['ops']:
            return item
    return None


def slide_ops(data, slide, portrait):
    """Lệnh vẽ của slide theo hướng màn hình: khung dọc 768 × 1024 nếu máy chủ có, không thì None."""
    item = server_slide(data,slide)
    if not item:
        return None
    if portrait:
        tall = item.get('portrait')
        ops = tall.get('ops') if isinstance(tall,dict) else None
    else:
        ops = item.get('ops')
    return [op for op in ops[:MAX_OPS] if isinstance(op,dict)] if isinstance(ops,list) and ops else None


def portrait_ops(data, slide='portfolio'):
    """Slide có khung dọc do máy chủ dựng (máy chủ cũ chỉ có khung ngang)."""
    return slide_ops(data,slide,True)


def slide_title(feed, slide):
    item = server_slide(feed.data,slide) if feed and slide != 'portfolio' else None
    title = item.get('title') if item else None
    return title if isinstance(title,str) and title else SLIDE_TITLES.get(slide,'')


def dashboard_mode(feed):
    """Kênh của máy chủ Stock (có chỉ số hoặc ô NAV) — vẽ bằng bố cục riêng, không chỉ chép lệnh vẽ."""
    ops = feed.data.get('ops') or []
    return ('indices' in feed.data or urllib.parse.urlsplit(feed.config['url']).path == SCREEN_PATH
            or any(isinstance(op,dict) and op.get('s') == 'Tài sản ròng (NAV)' for op in ops[:MAX_OPS]))


def stock_slides(feed):
    """Các slide vẽ được với số liệu hiện có: Thị trường (máy tự vẽ), Tài sản và các slide thêm đang bật (máy chủ dựng).
    Có lệnh đang trong vùng mua thì chỉ giữ một màn theo dõi lệnh đó."""
    if not feed or not feed.config or not feed.data or not dashboard_mode(feed):
        return ('market',)
    data = feed.data
    if not feed.error and focus_orders(data,countdown_clock(data)):
        return ('market',)
    slides = ['market']
    if feed.portfolio and any(isinstance(op,dict) for op in data['ops'][:MAX_OPS]):
        slides.append('portfolio')
    slides += [s for s in feed.extra if server_slide(data,s)]
    return tuple(slides)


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
        slide = getattr(screen,'aod_slide','market')
        drawn = slide != 'market' and (slide_ops(feed.data,slide,portrait) or slide_ops(feed.data,slide,False))
        if drawn:
            # Slide do máy chủ dựng sẵn cả khung ngang 1024 × 768 và khung dọc 768 × 1024.
            screen.box(0,0,1024,1024,CANVAS)
            for op in drawn:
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
