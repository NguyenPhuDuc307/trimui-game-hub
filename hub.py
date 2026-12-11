import os
from array import array
from contextlib import ExitStack, suppress
from fcntl import ioctl
import select
import struct
import subprocess
import time
from pathlib import Path
from display import Display, GRID_COLUMNS, TABS, WORKSHOPS, sdl, engineer_duration
from stock import Feed, channel_label, channel_url, save_url, saved_url, slide_title, stock_slides
from library import APP, read_json, Library, installed_apps, open_stock_settings

EVENT=struct.Struct('@llHHi')
BUTTONS={305:'play',304:'back',307:'aod',308:'favorite',310:'prev',311:'next',314:'menu',316:'back'}

def controller():
    for path in Path('/sys/class/input').glob('event*/device/name'):
        if path.read_text().strip()=='TRIMUI Player1':
            return os.open('/dev/input/'+path.parents[1].name,os.O_RDONLY|os.O_NONBLOCK)
    raise RuntimeError('Không tìm thấy tay cầm Brick Pro')

class Controls:
    # evdev exposes signed axes (-32767..32767) for each stick on Brick Pro.
    AXES = {0: (0, 0), 1: (0, 1), 3: (1, 0), 4: (1, 1)}

    def __init__(self):
        self.sticks = [[0, 0], [0, 0]]
        self.held = None
        self.repeat_at = 0
        self.pending = []
        self.start_pressed = None

    def direction(self):
        x, y = max(self.sticks, key=lambda stick: max(map(abs, stick)))
        magnitude = max(abs(x), abs(y))
        if magnitude < (10500 if self.held else 17000):
            return None
        if abs(x) >= abs(y):
            return 'left' if x < 0 else 'right'
        return 'up' if y < 0 else 'down'

    def next(self, fd, timeout):
        if select.select([fd], [], [], 0 if self.pending else timeout)[0]:
            for _, _, kind, code, value in EVENT.iter_unpack(os.read(fd, EVENT.size * 64)):
                if kind == 1 and code == 315:
                    if value == 1:
                        self.start_pressed = time.monotonic()
                    elif value == 0:
                        self.start_pressed = None
                elif kind == 1 and value == 1 and code in BUTTONS:
                    action = BUTTONS[code]
                    if action == 'menu':
                        # Old stick repeats belong to the screen that is being left.
                        self.pending[:] = [a for a in self.pending if a not in ('left','right','up','down')]
                    self.pending.append(action)
                elif kind == 3 and code in self.AXES:
                    stick, axis = self.AXES[code]
                    self.sticks[stick][axis] = value
                elif kind == 3 and code in (16, 17) and value:
                    choices = ('left','right') if code == 16 else ('up','down')
                    self.pending.append(choices[value > 0])
                elif kind == 0 and code == 0:
                    direction = self.direction()
                    if direction != self.held:
                        self.held = direction
                        if direction:
                            self.pending.append(direction)
                            self.repeat_at = time.monotonic() + 0.45
        if self.start_pressed is not None and time.monotonic()-self.start_pressed >= 1.5:
            self.start_pressed = None
            return 'exit'
        if self.pending:
            return self.pending.pop(0)
        sdl.SDL_PumpEvents()
        if self.held and time.monotonic() >= self.repeat_at:
            self.repeat_at = time.monotonic() + 0.18
            return self.held
        return None

DIRECTIONS = ('left', 'right', 'up', 'down')

def grid_move(index, count, direction):
    row, col = divmod(index, GRID_COLUMNS)
    if direction in ('left','right'):
        size = min(GRID_COLUMNS, count-row*GRID_COLUMNS)
        return row*GRID_COLUMNS+(col+(1 if direction=='right' else -1))%size
    rows = (count+GRID_COLUMNS-1)//GRID_COLUMNS
    row = (row+(1 if direction=='down' else -1))%rows
    return min(row*GRID_COLUMNS+col,count-1)

OPTIONS = (
    ('slideshow', 'Tự chuyển slide', ((True,'Bật'),(False,'Tắt'))),
    ('interval', 'Thời gian mỗi slide', ((5,'5 giây'),(8,'8 giây'),(12,'12 giây'))),
    ('clock', 'Mặt đồng hồ AOD', (('calendar','Lịch tháng'),('digital','Tối giản'),('stock','Chứng khoán')) +
     tuple((key, scene.label) for key, scene in WORKSHOPS.items()
           if key=='engineer' or (APP/scene.asset).is_file())),
    # Mặt Chứng khoán: tự chuyển giữa slide Thị trường và Tài sản.
    ('aod_slides', 'Slide AOD chứng khoán', ((True,'Bật'),(False,'Tắt'))),
    ('aod_slide_interval', 'Thời gian mỗi slide AOD', ((15,'15 giây'),(30,'30 giây'),(60,'1 phút'),(10,'10 giây'))),
    # Từng slide của mặt Chứng khoán; slide Thị trường luôn có. Slide thêm do máy chủ Stock dựng, máy chỉ xin slide đang bật.
    ('aod_s_portfolio', 'Slide Tài sản', ((True,'Bật'),(False,'Tắt'))),
    ('aod_s_leaders', 'Slide Dẫn dắt VN-Index', ((True,'Bật'),(False,'Tắt'))),
    ('aod_s_news', 'Slide Tin nóng', ((True,'Bật'),(False,'Tắt'))),
    ('aod_s_events', 'Slide Lịch sự kiện', ((True,'Bật'),(False,'Tắt'))),
    ('aod_s_flows', 'Slide Khối ngoại & tự doanh', ((True,'Bật'),(False,'Tắt'))),
    ('aod_s_clock', 'Slide Đồng hồ lớn', ((False,'Tắt'),(True,'Bật'))),
    ('aod_font', 'Phông chữ AOD', (('auto','Theo mặt đồng hồ'),('Spectral-Medium.ttf','Spectral Medium'),
                                  ('WorkSans-Regular.ttf','Work Sans'),('Roboto.ttf','Roboto'))),
    # Mức đèn nền màn hình khi mở AOD (thang 1–255 của máy); 0 là giữ độ sáng đang dùng.
    ('aod_light', 'Độ sáng AOD', ((1,'Thấp nhất'),(12,'Thấp'),(40,'Vừa'),(100,'Cao'),(0,'Theo máy'))),
)

def load_preferences():
    saved = read_json(APP/'preferences.json', {})
    if not isinstance(saved,dict):
        saved = {}
    prefs = {}
    for key, _, choices in OPTIONS:
        value = saved.get(key)
        prefs[key] = next((v for v,_ in choices if type(v) is type(value) and v==value), choices[0][0])
    return prefs

CLOCK_PREVIEWS = (('18:22','18:23'), ('18:28','18:29'), ('23:59','00:00'))

def preview_clock(screen, controls, fd, style, index):
    scene = WORKSHOPS.get(style,WORKSHOPS['engineer'])
    fps = 15
    start_frame = 0
    started = time.monotonic()
    paused = False
    frame = 0
    last_view = None
    while True:
        before,after = CLOCK_PREVIEWS[index]
        duration = engineer_duration(before,after,scene)
        if not paused:
            frame = start_frame+int((time.monotonic()-started)*fps)
        view = (index,frame,paused)
        if view!=last_view:
            screen.draw_clock_preview(before,after,frame/fps,scene,paused)
            last_view = view
        action = controls.next(fd,.25 if paused else 1/fps)
        if action in ('back','aod','exit'):
            return action,index
        if action in ('left','right','play'):
            if action!='play':
                index = (index+(1 if action=='right' else -1))%len(CLOCK_PREVIEWS)
            started = time.monotonic()
            paused = False
            start_frame = frame = 0
        elif action=='menu':
            paused = not paused
            if not paused:
                start_frame = frame
                started = time.monotonic()
        elif not paused and frame/fps>=duration+1:
            return 'back',index

KEY_COLUMNS = 10
KEY_LAYERS = tuple(tuple(''.join(rows)) for rows in (
    ('1234567890','qwertyuiop','asdfghjkl-','zxcvbnm._/',':?=&@%+~#,'),
    ('1234567890','QWERTYUIOP','ASDFGHJKL-','ZXCVBNM._/',':?=&@%+~#,'),
))

def edit_text(screen, controls, fd, title, value):
    """Bàn phím trên màn hình cho một dòng chữ. Trả chuỗi mới, None khi huỷ, hoặc 'exit'."""
    layer = index = 0
    note = ''
    while True:
        keys = KEY_LAYERS[layer]
        screen.draw_keyboard(title, value, keys, index, KEY_COLUMNS, note)
        action = controls.next(fd, 0.5)
        if action is None:
            continue
        note = ''
        if action=='exit':
            return 'exit'
        if action=='back':
            return None
        if action=='menu':
            if channel_url(value):
                return value.strip()
            note = 'Đường dẫn phải bắt đầu bằng https:// và có tên máy chủ.'
        elif action in ('prev','next'):
            layer = 1-layer
        elif action=='favorite':
            value = value[:-1]
        elif action=='play':
            if len(value) < 400:
                value += keys[index]
        elif action in ('left','right'):
            row, col = divmod(index, KEY_COLUMNS)
            index = row*KEY_COLUMNS+(col+(1 if action=='right' else -1))%KEY_COLUMNS
        elif action in ('up','down'):
            index = (index+(KEY_COLUMNS if action=='down' else -KEY_COLUMNS))%len(keys)

SHORTCUTS = (
        ('D-pad / Joystick', 'Di chuyển trong danh sách hoặc lưới.'),
        ('L1 / R1', 'Đổi hệ trong tab Hệ máy. Trong AOD, L1 xoay trái, R1 xoay phải.'),
        ('Lên', 'Chọn tab bằng trái/phải. Nhấn xuống hoặc A để mở.'),
        ('SELECT', 'Mở lưới của tab. Ở Hệ máy, chọn hệ để xem game.'),
        ('A', 'Chơi game, mở ứng dụng hoặc xác nhận.'),
        ('X', 'Thêm hoặc bỏ sao khi đang xem game ở dải ảnh bìa. Trong AOD chứng khoán, bật/tắt tự chuyển slide.'),
        ('Trái / phải', 'Trong AOD chứng khoán, chuyển slide. Bật/tắt từng slide ở Cài đặt, mục Slide AOD chứng khoán.'),
        ('Y', 'Bật hoặc tắt đồng hồ AOD.'),
        ('B', 'Đóng menu. Ở màn chính, về Gần đây.'),
        ('Giữ START', 'Giữ 1,5 giây để thoát Game Hub.'),
    )

PREF_GROUPS = (
    ('Giao diện', ('slideshow','interval')),
    ('Màn hình AOD', ('clock','aod_font','aod_light','preview','channel')),
    ('Slide AOD chứng khoán', ('aod_slides','aod_slide_interval','aod_s_portfolio','aod_s_leaders','aod_s_news',
                               'aod_s_events','aod_s_flows','aod_s_clock')),
    ('Hướng dẫn', ()),
)

def edit_preferences(screen, controls, fd, prefs, lib):
    settings = {key:(label,choices) for key,label,choices in OPTIONS}
    group = None
    selected = start = preview_index = 0
    while True:
        if group is None:
            title = 'Cài đặt Game Hub'
            rows = [(name,'›') for name,_ in PREF_GROUPS]
            key = None
            footer = 'A   Mở mục      B   Quay lại'
        else:
            title,keys = PREF_GROUPS[group]
            key = keys[selected] if keys else None
            if keys:
                rows = []
                for item in keys:
                    if item=='preview':
                        rows.append(('Xem thử đổi phút',' sang '.join(CLOCK_PREVIEWS[preview_index])))
                    elif item=='channel':
                        rows.append(('Kênh chứng khoán',channel_label()))
                    else:
                        label,choices = settings[item]
                        rows.append((label,dict(choices)[prefs[item]]))
            else:
                rows = SHORTCUTS
            footer = '↑ ↓   Cuộn      B   Quay lại' if not keys else '← →   Chỉnh      Y   Xem AOD      B   Quay lại'
            if key=='channel':
                footer = 'A   Nhập đường dẫn      B   Quay lại'
            elif key=='preview':
                footer = '← →   Chọn lượt      A   Xem thử      B   Quay lại'
        start = max(0,min(start,selected))
        start = max(start,selected-3)
        screen.draw_preferences(title,rows,selected,start,footer)
        action = controls.next(fd,0.25)
        last_minute = time.strftime('%H:%M')
        while action is None:
            minute = time.strftime('%H:%M')
            if screen.update_status() or minute!=last_minute:
                screen.draw_preferences(title,rows,selected,start,footer)
                last_minute = minute
            action = controls.next(fd,0.25)
        if action=='exit':
            return action
        if action=='back':
            if group is None:
                return action
            selected,group,start = group,None,0
            continue
        if action in ('up','down'):
            selected = (selected+(1 if action=='down' else -1))%len(rows)
        elif action=='aod':
            if show_aod(screen,controls,fd,prefs['clock'],prefs['aod_light'],lib,prefs)=='exit':
                return 'exit'
        elif group is None:
            if action=='play':
                group,selected,start = selected,0,0
        elif key is None:
            continue
        elif key=='preview':
            if action in ('left','right'):
                preview_index = (preview_index+(1 if action=='right' else -1))%len(CLOCK_PREVIEWS)
            elif action=='play':
                result,preview_index = preview_clock(screen,controls,fd,prefs['clock'],preview_index)
                if result=='exit':
                    return result
        elif key=='channel':
            if action=='play':
                url = edit_text(screen,controls,fd,'Đường dẫn kênh chứng khoán',saved_url() or 'https://')
                if url=='exit':
                    return 'exit'
                if url is not None:
                    save_url(url)
        elif action in ('left','right','play'):
            _,choices = settings[key]
            values = [v for v,_ in choices]
            value = values[(values.index(prefs[key])+(-1 if action=='left' else 1))%len(values)]
            lib.save('preferences',dict(prefs,**{key:value}))
            prefs[key] = value
            if key == 'aod_font':
                screen.aod_font = value

def set_panel_level(fd, value):
    # Allwinner disp2 expects four native unsigned longs for display 0.
    ioctl(fd, 0x102, array('L', [0, value, 0, 0]))


def restore_light(write, *args):
    try:
        write(*args)
    except OSError as exc:
        print(f'Không thể khôi phục đèn AOD: {exc}', flush=True)


def dim_aod_lights(restore, level=1):
    # Capture each setting before changing it. Missing controls are optional.
    with suppress(OSError):
        panel = restore.enter_context(open('/dev/disp', 'r+b', buffering=0))
        previous = ioctl(panel.fileno(), 0x103, array('L', [0, 0, 0, 0]))
        if level and 0 < previous <= 255 and previous != level:
            set_panel_level(panel.fileno(), level)
            restore.callback(restore_light, set_panel_level, panel.fileno(), previous)

    for name in ('max_scale', 'max_scale_f1f2', 'max_scale_lr', 'max_scale_rear'):
        path = Path('/sys/class/led_anim') / name
        with suppress(OSError, ValueError):
            previous = int(path.read_text().strip())
            if previous > 0:
                path.write_text('0\n')
                restore.callback(restore_light, path.write_text, f'{previous}\n')


def show_aod(screen, controls, fd, style, level=1, lib=None, prefs=None):
    # Use the same sleep inhibitor as the stock reader and media apps.
    awake = Path('/tmp/stay_awake')
    owned = False
    try:
        try:
            with awake.open('x') as flag:
                owned = True
                flag.write('1')
        except FileExistsError:
            pass
        with ExitStack() as restore:
            dim_aod_lights(restore, level)
            feed = None
            if style=='stock':
                # Luồng nền tải số liệu; dừng khi rời AOD.
                feed = Feed(prefs)
                feed.start()
                restore.callback(feed.stop)
            redraw = True
            feed_version = None
            last_minute = None
            previous_time = None
            animation_start = None
            screen.aod_slide, screen.aod_slides, screen.aod_note = 'market', (), ''
            slide_at = time.monotonic()
            note_until = 0
            while True:
                now = time.localtime()
                minute = now[:5]
                tick = time.monotonic()
                slides = stock_slides(feed) if feed else ('market',)
                if slides != screen.aod_slides:
                    screen.aod_slides = slides
                    if screen.aod_slide not in slides:
                        screen.aod_slide, slide_at = slides[0], tick
                    redraw = True
                if (prefs and prefs.get('aod_slides') and len(slides) > 1
                        and tick-slide_at >= prefs.get('aod_slide_interval',15)):
                    screen.aod_slide = slides[(slides.index(screen.aod_slide)+1)%len(slides)]
                    slide_at = tick
                    redraw = True
                if screen.aod_note and tick >= note_until:
                    screen.aod_note = ''
                    redraw = True
                changed = minute != last_minute
                if changed:
                    animation_start = tick if style in WORKSHOPS and last_minute else None
                    old_digits = time.strftime('%H:%M', previous_time) if animation_start is not None else ''
                    previous_time = now
                    last_minute = minute
                animating = animation_start is not None
                fresh = feed is not None and feed.version != feed_version
                if fresh:
                    feed_version = feed.version
                if screen.update_status() or changed or animating or fresh or redraw:
                    redraw = False
                    elapsed = tick-animation_start if animating else 0
                    if animating and elapsed >= engineer_duration(old_digits, time.strftime('%H:%M', now), WORKSHOPS[style]):
                        animation_start = None
                        animating = False
                    screen.draw_clock(now, style, old_digits if animating else '', elapsed, feed)
                action = controls.next(fd, 1/15 if animating else 0.25)
                if action in ('prev','next'):
                    angle = -90 if action == 'prev' else 90
                    screen.aod_angle = 0 if screen.aod_angle == angle else angle
                    if lib:
                        with suppress(OSError):
                            lib.save('aod-angle',screen.aod_angle)
                    redraw = True
                if action in ('left','right') and len(slides) > 1:
                    step = 1 if action == 'right' else -1
                    screen.aod_slide = slides[(slides.index(screen.aod_slide)+step)%len(slides)]
                    slide_at = note_until = time.monotonic()
                    screen.aod_note = slide_title(feed,screen.aod_slide) if feed else ''
                    note_until += 2
                    redraw = True
                if action == 'favorite' and style == 'stock' and prefs is not None:
                    prefs['aod_slides'] = not prefs.get('aod_slides')
                    if lib:
                        with suppress(OSError):
                            lib.save('preferences',dict(prefs))
                    screen.aod_note = 'Tự chuyển slide: '+('Bật' if prefs['aod_slides'] else 'Tắt')
                    note_until = slide_at = time.monotonic()
                    note_until += 3
                    redraw = True
                if action in ('aod','back','exit'):
                    return action
    finally:
        if owned:
            awake.unlink(missing_ok=True)

def main():
    lib=Library()
    prefs = load_preferences()
    all_games = lib.all_games()
    apps = installed_apps()
    systems=sorted(k for k in lib.groups if k != 'PORTS')
    system_index=systems.index('PS') if 'PS' in systems else 0
    page=0
    positions={}
    picker = None
    tabs_focused = False
    while True:
        screen=Display()
        screen.aod_font = prefs['aod_font']
        angle = read_json(APP/'aod-angle.json',0)
        screen.aod_angle = angle if angle in (-90,90) else 0
        fd=controller()
        controls=Controls()
        play=None
        dirty=True
        slide_start = 0
        origin = 0
        refresh_at = 0
        auto_at = time.monotonic()+8
        automatic = False
        try:
            while not play:
                group=systems[system_index] if systems else ''
                tab = TABS[page]
                key = (tab, group if tab=='Hệ máy' else '')
                if tab=='Gần đây':
                    games = lib.recent
                elif tab=='Tất cả':
                    games = all_games
                elif tab=='Yêu thích':
                    games = [lib.games[k] for k in lib.favorites]
                elif tab=='Ứng dụng':
                    games = apps
                else:
                    games = lib.groups.get('PORTS' if tab=='Ports' else group, [])
                i=min(positions.get(key,0),max(0,len(games)-1))
                system_menu = tab == 'Hệ máy'
                menu_index = system_index if system_menu else i
                menu_items = systems if system_menu else games
                now = time.monotonic()
                dirty |= screen.update_status()
                progress = min(1, (now-slide_start)/(0.38 if automatic else 0.15)) if slide_start else 1
                focus = i + (origin-i)*(1-progress)**3
                if dirty or slide_start or now >= refresh_at:
                    if picker is None:
                        screen.draw(page,games,i,lib.favorites,focus,
                                    round(80*(1-progress)**3) if automatic else 0, tabs_focused)
                    else:
                        screen.draw_menu(tab, menu_items, picker)
                    dirty=False
                    refresh_at = now+3
                if progress == 1:
                    slide_start = 0
                act = controls.next(fd, 0.012 if slide_start else 0.045)
                if act or controls.start_pressed is not None:
                    auto_at = time.monotonic()+8
                if (prefs['slideshow'] and not tabs_focused and not act and picker is None and tab!='Ứng dụng' and len(games)>1
                        and time.monotonic() >= auto_at):
                    positions[key] = (i+1) % len(games)
                    origin = i if positions[key] else 0
                    slide_start = time.monotonic()
                    automatic = True
                    auto_at = slide_start+prefs['interval']
                    dirty = True
                    continue
                if not act and picker is None and tab!='Ứng dụng' and not slide_start:
                    screen.prepare_menu(tab, menu_items, menu_index)
                if act:
                    automatic = False
                    slide_start = 0
                    if act=='aod':
                        if show_aod(screen, controls, fd, prefs['clock'], prefs['aod_light'], lib, prefs)=='exit':
                            return
                        auto_at = time.monotonic()+8
                        dirty = True
                        continue
                    if act=='exit':return
                    if picker is not None:
                        if act in ('back', 'menu'):
                            picker = None
                        elif act in DIRECTIONS and menu_items:
                            picker = grid_move(picker, len(menu_items), act)
                        elif act=='play' and menu_items:
                            if system_menu:
                                system_index = picker
                            else:
                                positions[key] = picker
                                play = games[picker]
                            picker = None
                        dirty = True
                        continue
                    if act=='back':
                        page = TABS.index('Gần đây')
                        tabs_focused = False
                    elif act in ('prev','next') and system_menu and systems:
                        system_index = (system_index + (1 if act=='next' else -1)) % len(systems)
                        tabs_focused = False
                    elif act=='menu':
                        if tab=='Ứng dụng':
                            continue
                        tabs_focused = False
                        picker = menu_index
                    elif tabs_focused:
                        if act in ('left','right'):
                            page = (page + (1 if act=='right' else -1)) % len(TABS)
                        elif act in ('down','play'):
                            tabs_focused = False
                    elif act=='up' and (tab!='Ứng dụng' or i<GRID_COLUMNS):
                        tabs_focused = True
                    elif tab=='Ứng dụng' and act in DIRECTIONS:
                        positions[key] = grid_move(i, len(apps), act)
                    elif act in ('left','right') and games:
                        positions[key]=(i+(1 if act=='right' else -1))%len(games)
                        if abs(positions[key]-i)==1:
                            origin = focus
                            slide_start = time.monotonic()
                    elif act=='favorite' and games and tab!='Ứng dụng':lib.toggle(games[i])
                    elif act=='play' and games:
                        if games[i].system=='PREFERENCES':
                            if edit_preferences(screen,controls,fd,prefs,lib)=='exit':
                                return
                            auto_at = time.monotonic()+8
                        else:
                            play = games[i]
                    dirty=True
        finally:
            os.close(fd)
            screen.close()
        if play.system == 'SETTINGS':
            open_stock_settings()
            return
        if play.system == 'APPS' and play.cwd in (Path('/usr/trimui/apps/usb_storage'), Path('/usr/trimui/apps/zformatter_fat32')):
            os.chdir(play.cwd)
            os.execv(str(play.launch), [str(play.launch)])
        if play.system != 'APPS':
            lib.touch(play)
        command=[str(play.launch)]
        if play.rom:command.append(play.rom)
        print('Launch',command,flush=True)
        try:
            result=subprocess.run(command,cwd=play.cwd)
            print('Return',result.returncode,flush=True)
        except OSError as exc:
            print('Launch failed',exc,flush=True)
        if play.system == 'APPS':
            apps = installed_apps()

if __name__=='__main__':main()
