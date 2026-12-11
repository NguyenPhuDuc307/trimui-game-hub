from itertools import permutations
from bisect import bisect_right
from functools import lru_cache
from collections import namedtuple
import calendar
import ctypes as c
from pathlib import Path
from math import floor, sqrt, sin, cos, pi
import time
from library import NAMES
from stock import draw_stock, portrait_ops

P,I,B,S = c.c_void_p,c.c_int,c.c_uint8,c.c_char_p
class Rect(c.Structure):
    _fields_=[(k,I) for k in ('x','y','w','h')]
class SurfaceHeader(c.Structure):
    _fields_ = [('flags', c.c_uint32), ('format', P), ('w', I), ('h', I),
                ('pitch', I), ('pixels', P)]

class Color(c.Structure):
    _fields_=[(k,B) for k in ('r','g','b','a')]
def bind(lib,name,result,*args):
    f=getattr(lib,name)
    f.restype=result
    f.argtypes=args
    return f

sdl=c.CDLL('libSDL2-2.0.so.0')
ttf=c.CDLL('libSDL2_ttf-2.0.so.0')
img=c.CDLL('libSDL2_image-2.0.so.0')
init=bind(sdl,'SDL_Init',I,c.c_uint32)
quit_sdl=bind(sdl,'SDL_Quit',None)
window=bind(sdl,'SDL_CreateWindow',P,S,I,I,I,I,c.c_uint32)
renderer=bind(sdl,'SDL_CreateRenderer',P,P,I,c.c_uint32)
set_color=bind(sdl,'SDL_SetRenderDrawColor',I,P,B,B,B,B)
clip=bind(sdl,'SDL_RenderSetClipRect',I,P,c.POINTER(Rect))
fill=bind(sdl,'SDL_RenderFillRect',I,P,c.POINTER(Rect))
draw_line=bind(sdl,'SDL_RenderDrawLine',I,P,I,I,I,I)
fill_rects=bind(sdl,'SDL_RenderFillRects',I,P,c.POINTER(Rect),I)
present=bind(sdl,'SDL_RenderPresent',None,P)
copy=bind(sdl,'SDL_RenderCopy',I,P,P,c.POINTER(Rect),c.POINTER(Rect))
copy_rotated=bind(sdl,'SDL_RenderCopyEx',I,P,P,c.POINTER(Rect),c.POINTER(Rect),c.c_double,P,I)
texture=bind(sdl,'SDL_CreateTextureFromSurface',P,P,P)
query=bind(sdl,'SDL_QueryTexture',I,P,P,P,c.POINTER(I),c.POINTER(I))
free_surface=bind(sdl,'SDL_FreeSurface',None,P)
destroy=bind(sdl,'SDL_DestroyTexture',None,P)
free_renderer=bind(sdl,'SDL_DestroyRenderer',None,P)
free_window=bind(sdl,'SDL_DestroyWindow',None,P)
convert_surface=bind(sdl,'SDL_ConvertSurfaceFormat',P,P,c.c_uint32,c.c_uint32)
load=bind(img,'IMG_Load',P,S)
open_font=bind(ttf,'TTF_OpenFont',P,S,I)
close_font=bind(ttf,'TTF_CloseFont',None,P)
render_text=bind(ttf,'TTF_RenderUTF8_Blended',P,P,S,Color)
text_size=bind(ttf,'TTF_SizeUTF8',I,P,S,c.POINTER(I),c.POINTER(I))
error=bind(sdl,'SDL_GetError',S)

BG=(14,21,32)
PANEL=(24,36,52)
INK=(240,245,249)
DIM=(169,187,204)
GRID_COLUMNS = 4
GRID_ROWS = 3
# Anchors on the 480x320 farm map, shown at double pixel size.
Workshop = namedtuple('Workshop', 'label asset sign_x sign_y home doorstep yard')
WORKSHOPS = {
    'engineer': Workshop('Xưởng gỗ mùa xuân', 'farm-layout-local.png', 456,337,810,411,466),
    'lake': Workshop('Bến hồ mùa hạ', 'farm-summer-local.png', 624,332,186,380,462),
    'orchard': Workshop('Vườn cây mùa thu', 'farm-fall-local.png', 398,306,798,416,436),
    'snow': Workshop('Xưởng trong tuyết', 'farm-winter-local.png', 524,378,156,450,508),
}
DEFAULT_WORKSHOP = WORKSHOPS['engineer']
DIGIT_CENTERS = (-153, -63, 63, 153)

NAIL_STRIKES = (.710, .810)

def nail_heads(x,y,w,h):
    if w>h:
        return ((x+3,y+4),(x+w-6,y+4))
    return ((x+4,y+3),(x+4,y+h-6))

@lru_cache(maxsize=8)
def clock_boards(digits, scene=DEFAULT_WORKSHOP):
    patterns = ('abcdef','bc','abdeg','abcdg','bcfg','acdfg','acdefg','abc','abcdefg','abcdfg')
    segments = ((11,0,44,11),(57,7,11,44),(57,58,11,44),
                (11,99,44,11),(0,58,11,44),(0,7,11,44),(11,50,44,11))
    boards = []
    for digit,offset in zip(digits.replace(':',''),DIGIT_CENTERS):
        glyph = [r for name,r in zip('abcdefg',segments) if name in patterns[int(digit)]]
        # Every numeral shares the same seven mounting points on the sign.
        ox = scene.sign_x + offset - 35
        oy = scene.sign_y - 56
        boards.extend((ox+x,oy+y,w,h) for x,y,w,h in glyph)
    return frozenset(boards)

def digit_station(board, scene=DEFAULT_WORKSHOP):
    center = board[0] + board[2] / 2
    return scene.sign_x + min(DIGIT_CENTERS, key=lambda offset: abs(scene.sign_x + offset - center))

@lru_cache(maxsize=4)
def repair_route(before,after,scene):
    old,new = clock_boards(before,scene),clock_boards(after,scene)
    removed,added = old-new,new-old
    station = {b:digit_station(b,scene) for b in removed|added}
    stations = sorted(set(station.values()))
    best = None
    for route in permutations(stations):
        pairs,available = {},set()
        jobs = []
        for site in route:
            local = sorted((b for b in removed if station[b]==site),key=lambda b:(b[1],b[0]))
            available.update(local)
            installs = sorted(b for b in added if station[b]==site)
            for dest in installs:
                fit = [b for b in available if sorted(b[2:])==sorted(dest[2:])]
                if fit:
                    source = min(fit,key=lambda b:(station[b]!=site,b[2:]!=dest[2:],
                                 (b[0]-dest[0])**2+(b[1]-dest[1])**2,b))
                    pairs[source] = dest
                    available.remove(source)
            for source in local:
                jobs.append(source)
                if pairs.get(source) in installs:
                    jobs.append(pairs[source])
                    installs.remove(pairs[source])
            jobs.extend(installs)
        distance = sum(abs(x-y) for x,y in zip((scene.home,)+route,route))
        score = (-len(pairs),distance,route)
        if best is None or score<best[0]:
            best = score,jobs,pairs
    return best[1],best[2]

def transfers(before,after,scene):
    return repair_route(before,after,scene)[1]

def engineer_jobs(before,after,scene=DEFAULT_WORKSHOP):
    return repair_route(before,after,scene)[0]

@lru_cache(maxsize=4)
def fresh_stock(before,after,scene):
    old = clock_boards(before,scene)
    recycled = set(transfers(before,after,scene).values())
    return tuple(i for i,b in enumerate(engineer_jobs(before,after,scene))
                 if b not in old and b not in recycled)

@lru_cache(maxsize=4)
def surplus_stock(before,after,scene):
    jobs = engineer_jobs(before,after,scene)
    old = clock_boards(before,scene)
    pairs = transfers(before,after,scene)
    return tuple(i for i,board in enumerate(jobs) if board in old and board not in pairs)

@lru_cache(maxsize=4)
def cleanup_steps(before, after, scene=DEFAULT_WORKSHOP):
    jobs = engineer_jobs(before,after,scene)
    if not jobs:
        return ()
    ladder = digit_station(jobs[-1],scene)
    return (('lift',ladder,ladder,.85),
            ('return',ladder,scene.home,max(1.45,abs(scene.home-ladder)/145)))

def work_rung(board,scene):
    # Put the middle of the plank at shoulder height, with feet on a drawn rung.
    bottom = scene.yard-8
    feet = board[1]+board[3]/2+42
    return bottom-12*max(0,min(13,round((bottom-feet)/12)))

def step_height(start,end,progress):
    # Briefly plant each foot before shifting weight onto the next rung.
    travel = abs(end-start)*min(1,max(0,progress))/12
    whole = int(travel)
    fraction = min(1,(travel-whole)/.82)
    eased = fraction*fraction*(3-2*fraction)
    return round(start+(1 if end>=start else -1)*12*(whole+eased))

# Only the motion into the slot is accelerated. Hammer impacts retain their spacing.
PLACEMENT_END = .65
PLACEMENT_RATE = 2

def placement_saving(draw_phase):
    return (PLACEMENT_END-draw_phase)*(1-1/PLACEMENT_RATE)

@lru_cache(maxsize=4)
def engineer_timeline(before, after, scene):
    jobs = engineer_jobs(before,after,scene)
    old = clock_boards(before,scene)
    stations = [digit_station(board,scene) for board in jobs]
    spans = []
    for i,board in enumerate(jobs):
        installing = board not in old
        start = 0 if i==0 or stations[i-1]!=stations[i] else (.40 if installing else .50)
        if i and stations[i]==stations[i-1]:
            rungs = abs(work_rung(board,scene)-work_rung(jobs[i-1],scene))//12
            start -= min(.36,rungs*.044)
        end = 1 if i+1==len(jobs) or stations[i+1]!=stations[i] else (.86 if installing else .78)
        spans.append((start,end))
    overhead = 1.2 + sum(step[3] for step in cleanup_steps(before,after,scene))
    units = sum(end-start for start,end in spans)
    speed = min(3.6,(56-overhead)/units) if units else 3.6
    ends, drops, elapsed = [], [], 0
    for i,(start,end) in enumerate(spans):
        draw_phase = .50 if i==0 or stations[i-1]!=stations[i] else .42
        saving = placement_saving(draw_phase) if jobs[i] not in old else 0
        drops.append(elapsed+(.70-start-saving)*speed)
        elapsed += (end-start-saving)*speed
        ends.append(elapsed)
    return ends, drops, spans, speed, overhead+elapsed

def engineer_duration(before, after, scene=DEFAULT_WORKSHOP):
    return engineer_timeline(before,after,scene)[-1]

TABS=('Gần đây', 'Tất cả', 'Yêu thích', 'Hệ máy', 'Ứng dụng', 'Ports')
blend_mode=bind(sdl,'SDL_SetRenderDrawBlendMode',I,P,I)

ACCENT = (135, 210, 255)
linear = bind(sdl, 'SDL_SetHint', I, S, S)
make_surface = bind(sdl, 'SDL_CreateRGBSurfaceWithFormat', P, c.c_uint32, I, I, I, c.c_uint32)
blit_scaled = bind(sdl, 'SDL_UpperBlitScaled', I, P, c.POINTER(Rect), P, c.POINTER(Rect))
create_texture = bind(sdl,'SDL_CreateTexture',P,P,c.c_uint32,I,I,I)
set_target = bind(sdl,'SDL_SetRenderTarget',I,P,P)
stretch_linear = bind(sdl,'SDL_SoftStretchLinear',I,P,c.POINTER(Rect),P,c.POINTER(Rect))
texture_filter = bind(sdl,'SDL_SetTextureScaleMode',I,P,I)
BATTERY = Path('/sys/class/power_supply/axp2202-battery/capacity')

class Display:
    aod_font = 'auto'
    # Slide AOD chứng khoán đang hiện, danh sách slide và dòng nhắc ngắn (do hub.show_aod đặt).
    aod_slide = 'market'
    aod_slides = ()
    aod_note = ''

    def clock_font(self,style):
        if self.aod_font != 'auto':
            return self.aod_font
        return 'Spectral-Medium.ttf' if style=='stock' else 'Roboto.ttf'

    def __init__(self):
        if init(0x20)!=0:raise RuntimeError(error())
        self.w=window(b'Game Hub',0,0,1024,768,1)
        self.r=renderer(self.w,-1,2) or renderer(self.w,-1,1)
        if not self.r:raise RuntimeError(error())
        if ttf.TTF_Init()!=0:raise RuntimeError(error())
        linear(b'SDL_RENDER_SCALE_QUALITY', b'linear')
        self.aod_angle=0
        self.aod_targets={}
        self.fonts={}
        self.face='Roboto.ttf'
        self.labels={}
        self.last_status=0
        self.state_values = ()
        self.performance_active = False
        self.performance_icon, _, _ = self.make_texture(load(bytes(Path(__file__).with_name('cpu-performance.png'))))
        self.battery_text = "—"
        self.charging = False
        self.wifi_icon = 2
        self.images={}
        self.system_icons = {}
        self.menu_texture = create_texture(self.r, 0x16762004, 2, 1024, 768)
        self.menu_key = None
        self.emote_atlas = None
        self.worker_atlas = None
        self.workshop = None
        self.stars, _, _ = self.make_texture(load(bytes(Path(__file__).with_name('stars.png'))))
        self.status_icons, _, _ = self.make_texture(load(bytes(Path(__file__).with_name('status-icons.png'))))
        self.scrim, _, _ = self.make_texture(load(bytes(Path(__file__).with_name('scrim.png'))))

    def close(self):
        for tex in self.aod_targets.values():destroy(tex)
        if self.emote_atlas:destroy(self.emote_atlas)
        if self.worker_atlas:destroy(self.worker_atlas)
        if self.workshop:destroy(self.workshop)
        if self.menu_texture:destroy(self.menu_texture)
        if self.scrim:destroy(self.scrim)
        if self.performance_icon:destroy(self.performance_icon)
        if self.stars:destroy(self.stars)
        if self.status_icons:destroy(self.status_icons)
        for tex, _ in self.system_icons.values():
            if tex:destroy(tex)
        for tex, bounds, glow in self.images.values():
            if glow:destroy(glow)
            if tex:destroy(tex)
        for tex, _, _ in self.labels.values():
            if tex:destroy(tex)
        for font in self.fonts.values():close_font(font)
        free_renderer(self.r)
        free_window(self.w)
        ttf.TTF_Quit()
        quit_sdl()

    def line(self,x1,y1,x2,y2,col):
        set_color(self.r,*col,255)
        draw_line(self.r,x1,y1,x2,y2)

    def box(self,x,y,w,h,col):
        set_color(self.r,*col,255)
        fill(self.r,c.byref(Rect(x,y,w,h)))

    def font(self,size):
        key = (self.face,size)
        if key not in self.fonts:
            f=open_font(str(Path(__file__).with_name(self.face)).encode(),size)
            if not f:raise RuntimeError(error())
            self.fonts[key]=f
        return self.fonts[key]

    def width(self,msg,size):
        w=I()
        text_size(self.font(size),msg.encode(),c.byref(w),None)
        return w.value

    def make_texture(self,surface):
        if not surface:return None,0,0
        tex=texture(self.r,surface)
        free_surface(surface)
        if not tex:return None,0,0
        texture_filter(tex, 1)
        w,h=I(),I()
        query(tex,None,None,c.byref(w),c.byref(h))
        return tex,w.value,h.value

    def text(self,x,y,msg,size,col=INK,limit=None):
        if not msg:return
        if limit and self.width(msg,size)>limit:
            while msg and self.width(msg+'…',size)>limit:msg=msg[:-1]
            msg+='…'
        key = (self.face, msg, size, col)
        if key not in self.labels:
            if len(self.labels) >= 96:
                old, _, _ = self.labels.pop(next(iter(self.labels)))
                if old:destroy(old)
            self.labels[key] = self.make_texture(render_text(self.font(size),msg.encode(),Color(*col,255)))
        tex,w,h = self.labels[key]
        if tex:
            copy(self.r,tex,None,c.byref(Rect(x,y,w,h)))

    def load_art(self, key, fit=None):
        original = load(key.encode())
        if not original:
            return None, None, None
        # SDL_PIXELFORMAT_ABGR8888 has RGBA byte order on the Brick.
        rgba = convert_surface(original, 0x16762004, 0)
        free_surface(original)
        if not rgba:
            return None, None, None
        header = c.cast(rgba, c.POINTER(SurfaceHeader)).contents
        width, height = header.w, header.h
        left, top, right, bottom = width, height, 0, 0
        for y in range(height):
            row = c.string_at(header.pixels + y * header.pitch, width * 4)[3::4]
            visible = row.strip(b'\0')
            if visible:
                first = width - len(row.lstrip(b'\0'))
                left = min(left, first)
                right = max(right, first + len(visible))
                top = min(top, y)
                bottom = y + 1
        if right <= left or bottom <= top:
            free_surface(rgba)
            return None, None, None
        bounds = Rect(left, top, right-left, bottom-top)
        if fit:
            ratio = min(1, fit[0]/bounds.w, fit[1]/bounds.h)
            target = (max(1,round(bounds.w*ratio)), max(1,round(bounds.h*ratio)))
            # Filter in half-size steps so fine lines survive a large reduction.
            while (bounds.w, bounds.h) != target:
                w, h = max(target[0],bounds.w//2), max(target[1],bounds.h//2)
                reduced = make_surface(0,w,h,32,0x16762004)
                if not reduced:break
                if stretch_linear(rgba,c.byref(bounds),reduced,None):
                    free_surface(reduced)
                    break
                free_surface(rgba)
                rgba, bounds = reduced, Rect(0,0,w,h)
            tex, _, _ = self.make_texture(rgba)
            return tex, bounds, None
        # A tiny copy, enlarged with bilinear filtering, carries each cover's palette.
        small = make_surface(0, 6, 5, 32, 0x16762004)
        glow = None
        if small:
            blit_scaled(rgba, c.byref(bounds), small, None)
            glow, _, _ = self.make_texture(small)
        tex, _, _ = self.make_texture(rgba)
        return tex, bounds, glow

    def art(self, game):
        key = str(game.art)
        if key not in self.images:
            if len(self.images) >= 32:
                old, _, glow = self.images.pop(next(iter(self.images)))
                if old:destroy(old)
                if glow:destroy(glow)
            self.images[key] = self.load_art(key)
        return self.images[key]

    def picture(self, game, x, y, w, h, contain=False):
        tex, bounds, _ = self.art(game)
        if not tex:
            self.text(x+6, y+h//2-12, game.system, 20, DIM, w-12)
            return
        if contain:
            scale = min(w/bounds.w, h/bounds.h, 2.0)
            sw, sh = round(bounds.w*scale), round(bounds.h*scale)
            dest = Rect(x+(w-sw)//2, y+(h-sh)//2, sw, sh)
            copy(self.r, tex, c.byref(bounds), c.byref(dest))
        else:
            sw = max(1, min(bounds.w, round(bounds.h*w/h)))
            sh = max(1, min(bounds.h, round(bounds.w*h/w)))
            source = Rect(bounds.x+(bounds.w-sw)//2, bounds.y+(bounds.h-sh)//2, sw, sh)
            copy(self.r, tex, c.byref(source), c.byref(Rect(x,y,w,h)))

    def shade(self, x, y, w, h, alpha):
        set_color(self.r, 8, 16, 35, alpha)
        fill(self.r, c.byref(Rect(x, y, w, h)))

    def pill(self, x, y, width, height, color):
        radius = height / 2
        for row in range(height):
            inset = radius - sqrt(max(0,radius**2-(row+0.5-radius)**2))
            edge = floor(inset)
            self.box(x+edge+1, y+row, width-2*(edge+1), 1, color)
            set_color(self.r, *color, round(255*(1-inset+edge)))
            for px in (x+edge, x+width-edge-1):
                fill(self.r, c.byref(Rect(px,y+row,1,1)))

    def farm_workshop(self, door, scene, elapsed=0):
        if self.workshop is None or self.workshop_scene != scene:
            if self.workshop:
                destroy(self.workshop)
            self.workshop_scene = scene
            asset = Path(__file__).with_name(scene.asset)
            self.workshop = False
            if asset.is_file():
                self.workshop, _, self.workshop_height = self.make_texture(load(bytes(asset)))
                if self.workshop:
                    texture_filter(self.workshop,0)
        if self.workshop:
            copy(self.r,self.workshop,c.byref(Rect(0,0,480,320)),c.byref(Rect(32,66,960,640)))
            if self.workshop_height==352 and elapsed:
                # Each patch includes its original ground so the resting pose is covered.
                px,py,size,period = {
                    'farm-layout-local.png': (315,214,16,3.1),
                    'farm-summer-local.png': (155,243,16,4.3),
                    'farm-fall-local.png': (304,212,16,3.7),
                    'farm-winter-local.png': (304,234,32,4.8),
                }[scene.asset]
                beat = int((elapsed%period)*6)
                if beat<5:
                    frame = (1,2,3,2,1)[beat]
                    copy(self.r,self.workshop,c.byref(Rect(frame*size,320,size,size)),
                         c.byref(Rect(32+2*px,66+2*py,2*size,2*size)))
            door_w, door_h = {
                'farm-layout-local.png': (22,47), 'farm-summer-local.png': (23,36),
                'farm-fall-local.png': (25,22), 'farm-winter-local.png': (18,36),
            }[scene.asset]
            width = round(door_w*door)
            if width:
                self.box(scene.home+door_w//2-width,scene.doorstep-door_h-3,width,door_h,(48,32,26))
        else:
            self.box(scene.sign_x-248,scene.sign_y-88,496,176,(80,56,40))
            self.box(scene.sign_x-232,scene.sign_y-73,464,146,(50,62,52))

    def clock_board(self, x, y, w, h, nail_count=2):
        self.box(x+2,y+3,w,h,(54,34,25))
        self.box(x,y,w,h,(207,155,91))
        self.box(x+1,y,w-2,2,(245,204,135))
        self.box(x,y+2,2,h-4,(232,184,111))
        if w>h:
            self.box(x+10,y+5,16,1,(162,111,67))
            self.box(x+24,y+6,9,1,(162,111,67))
        else:
            self.box(x+5,y+9,1,14,(162,111,67))
            self.box(x+6,y+22,1,8,(162,111,67))
        nails = nail_heads(x,y,w,h)
        for nx,ny in nails[nail_count:]:
            self.box(nx+1,ny-2,1,4,(93,89,83))
            self.box(nx,ny-3,3,2,(220,216,198))
        for nx,ny in nails[:nail_count]:
            self.box(nx,ny,3,3,(84,70,55))
            self.box(nx,ny,2,1,(218,208,173))

    def drive_nail(self, board, phase, x, ground):
        def clamp(t):
            return max(0,min(1,t))

        first,second = nail_heads(*board)
        slide = clamp((phase-.735)/.040)
        slide = slide*slide*(3-2*slide)
        nx = round(first[0]+1+(second[0]-first[0])*slide)
        ny = round(first[1]+1+(second[1]-first[1])*slide)
        sign = 1 if board[0]+board[2]/2>=x else -1
        strike = NAIL_STRIKES[0 if phase<.750 else 1]
        offset = phase-strike
        # A measured backswing, quick downstroke, contact hold, then recoil.
        if offset<-.018:
            lift = .32+.68*clamp((offset+.060)/.042)
        elif offset<0:
            lift = 1-clamp((offset+.018)/.018)**1.5
        else:
            lift = .32*clamp((offset-.021)/.014)
        angle = .20+1.60*lift
        wrist_x = nx-sign*(13+round(4*lift))
        wrist_y = ny+3-round(6*lift)
        face_x = wrist_x+sign*round(13*cos(angle))
        face_y = wrist_y-round(13*sin(angle))
        elbow_x = round((x+wrist_x)/2)-sign*round(5+6*lift)
        elbow_y = round((ground-40+wrist_y)/2)+6-round(6*lift)

        def stroke(x1,y1,x2,y2,color,width):
            set_color(self.r,*color,255)
            for i in range(width):
                draw_line(self.r,x1,y1+i,x2,y2+i)

        stroke(x+sign*5,ground-42,elbow_x,elbow_y,(134,71,57),5)
        stroke(elbow_x,elbow_y,wrist_x,wrist_y,(202,133,91),4)
        stroke(wrist_x-sign*2,wrist_y+1,face_x,face_y,(190,131,78),3)
        self.box(wrist_x-2,wrist_y,5,4,(239,181,126))
        # The steel face rotates with the handle and meets the nail at lift zero.
        heel_x = face_x-sign*round(5*sin(angle))
        heel_y = face_y-round(5*cos(angle))
        stroke(heel_x,heel_y,face_x,face_y,(154,161,165),3)
        self.box(face_x-1,face_y,3,2,(213,216,208))

    def held_board(self, hand_x, hand_y, length, width, angle):
        # The hand grips the same spot in the grain throughout the rotation.
        along, across = cos(angle), sin(angle)
        grip = 7
        def point(u,v):
            u -= grip
            v -= width//2
            return round(hand_x+u*along-v*across),round(hand_y+u*across+v*along)
        def stroke(u,end,v,color):
            set_color(self.r,*color,255)
            draw_line(self.r,*point(u,v),*point(end,v))
        for v in range(width):
            stroke(0,length-1,v,(245,204,135) if v<2 else (207,155,91))
        stroke(length//4,2*length//3,width//2,(162,111,67))

    def worker_sprite(self, x, feet, row, frame, crouch=0, lean=0):
        # Optional local atlas: four 16x32 frames per pose (left, right, climb, work, clean).
        if self.worker_atlas is None:
            asset = Path(__file__).with_name('farm-worker-local.png')
            self.worker_atlas = False
            if asset.is_file():
                tex,w,h = self.make_texture(load(bytes(asset)))
                if tex and (w,h)==(64,160):
                    self.worker_atlas = tex
                    texture_filter(tex,0)
                elif tex:
                    destroy(tex)
        if self.worker_atlas and lean:
            # Shear from the hips upwards. Boots stay on the same rung.
            for band in range(0,32,2):
                shift = round(lean*min(1,max(0,(26-band)/12)))
                copy(self.r,self.worker_atlas,c.byref(Rect(frame*16,row*32+band,16,2)),
                     c.byref(Rect(x-24+shift,feet-93+band*3,48,6)))
        elif self.worker_atlas:
            copy(self.r,self.worker_atlas,c.byref(Rect(frame*16,row*32,16,32)),
                 c.byref(Rect(x-24,feet-93+crouch,48,96-crouch)))
        return bool(self.worker_atlas)

    def farm_worker(self, x, ground, pose, frame, face_right, lean=0):
        # 16-pixel sprite facing left. Hat, kerchief and apron share an outline.
        palette = {'o':(63,42,45),'h':(148,91,51),'s':(209,153,76),
                   'g':(246,202,115),'w':(255,224,165),'r':(171,79,55),
                   't':(113,63,42),'p':(202,132,88),'f':(246,186,127),
                   'k':(73,52,46),'b':(52,83,103),'d':(76,118,137),
                   'l':(119,156,162),'c':(221,173,111)}
        head = (
            '      ooooo', '     osgwwso', '    osgsgsgso',
            '    orrrrrrro', '  oohssssssshoo', ' oggggggggggggso',
            '  ooofffftthooo', '    okfffpttto', '   offpfffttto',
            '    opffffptto', '     opppftto', '     orrrro',
        )
        body = (
            '    ordrrddo', '   orsdffldro', '   orrddddlro',
            '    oblcbdbo', '    obddddbo', '    ohtcccho',
            '    obdlddbo', '    obdbbdbo',
        )
        legs = (('    obdoodbo','    obo  obo','   otto  otto','   oooo  oooo'),
                ('   obdo  obbo','  obbo    obo',' otto     oto',' oooo     ooo'),
                ('     obbbo','    obodbo','    oto otto','    ooo oooo'))
        arm = {'walk': ('  orro','  orso','   ofo','   opo'),
               'hammer': ('orro','orffo',' offro') if frame else ('   offo','   oprro','    orro'),
               'pickup': ('    orro','   orrso','  offpo','  oppo')}[pose]
        scale = 3
        def layer(rows, top):
            for row,line in enumerate(rows, top):
                col = 0
                while col<len(line):
                    mark = line[col]
                    stop = col+1
                    while stop<len(line) and line[stop]==mark:
                        stop += 1
                    if mark!=' ':
                        offset = 16-stop if face_right else col
                        shift = round(lean*min(1,max(0,(20-row)/9)))
                        self.box(x+shift+(offset-8)*scale,ground+(row-24)*scale,
                                 (stop-col)*scale,scale,palette[mark])
                    col = stop
        layer(head+body+legs[frame if pose=='walk' else 0],0)
        layer(arm,12 if pose=='hammer' else 14)

    def contact_shadow(self,x,y,radius,alpha):
        # Pixel-stepped penumbra extends down and right like the building shadows.
        blend_mode(self.r,1)
        for dy,scale in enumerate((.52,.85,1,1,.76,.42)):
            half = max(1,round(radius*scale))
            set_color(self.r,27,22,30,round(alpha*scale))
            fill(self.r,c.byref(Rect(x+3+dy-half,y+dy-2,2*half,1)))

    def carpenter_ladder(self, x, base, angle, surface_y=None):
        # Rotate both rails and the rungs about the foot of the ladder.
        dx, dy = cos(angle), -sin(angle)
        def point(length, width):
            return round(x+length*dx-width*dy), round(base+length*dy+width*dx)
        # Both rails cast a foot shadow, including while the ladder is parked.
        for rail in (-8,8):
            px,py = point(0,rail)
            plane = py if surface_y is None else surface_y
            height = max(0,plane-py)
            self.contact_shadow(px+round(height*.21),plane,6,84 if height<6 else 42)
        for length in range(0,175,3):
            for width in (-8,8):
                px,py = point(length,width)
                self.box(px,py,4,4,(164,108,63))
        for length in range(6,174,12):
            for width in range(-6,9,3):
                px,py = point(length,width)
                self.box(px,py,4,3,(214,163,99))

    def move_ladder(self,x,feet,base_x,base_y,park_angle,carry,surface_y):
        # Lower the rail about its planted foot, then take its weight at the balance point.
        pivot = min(1,carry/.56)
        lift = max(0,(carry-.56)/.44)
        pivot = pivot*pivot*(3-2*pivot)
        lift = lift*lift*(3-2*lift)
        travel_angle = pi-.14
        angle = park_angle+(travel_angle-park_angle)*pivot
        carried_x = x-86*cos(travel_angle)
        carried_y = feet-46+86*sin(travel_angle)
        bx = round(base_x+(carried_x-base_x)*lift)
        by = round(base_y+(carried_y-base_y)*lift)
        self.carpenter_ladder(bx,by,angle,surface_y)

    def carpenter_chat(self, x, feet, scene, age, row, message):
        if self.emote_atlas is None:
            asset = Path(__file__).with_name('farm-emotes-local.png')
            self.emote_atlas = False
            if asset.is_file():
                self.emote_atlas,_,_ = self.make_texture(load(bytes(asset)))
                if self.emote_atlas:
                    texture_filter(self.emote_atlas,0)
        width = self.width(message,18)+16
        left = max(8,min(1024-width-40,x-16))
        top = max(68,feet-130)
        if left<scene.sign_x+200 and left+width+32>scene.sign_x-200:
            top = min(top,scene.sign_y-99)
        top -= round(3*min(1,age*6))
        self.pill(left+25,top,width,26,(44,35,32))
        self.text(left+33,top+2,message,18,(255,239,206))
        if self.emote_atlas:
            frame = int(age*6)%4
            copy(self.r,self.emote_atlas,c.byref(Rect(frame*16,row*16,16,16)),
                 c.byref(Rect(left,top-3,32,32)))

    def draw_engineer(self, digits, old_digits, elapsed, scene=DEFAULT_WORKSHOP):
        changed = [i for i in range(len(old_digits)) if old_digits[i]!=digits[i]][::-1]
        duration = engineer_duration(old_digits,digits,scene)
        working = bool(changed and elapsed < duration)
        def ramp(value):
            return max(0,min(1,value))
        def mix(start,end,fraction):
            return round(start+(end-start)*ramp(fraction))
        self.farm_workshop(ramp(min(elapsed,duration-elapsed)*3) if working else 0, scene, elapsed if working else 0)
        boards = clock_boards(digits,scene)
        for dot in (scene.sign_y-26,scene.sign_y+16):
            self.box(scene.sign_x-5,dot,10,10,(202,153,95))
            self.box(scene.sign_x-2,dot+3,4,4,(97,82,64))
        if not working:
            self.carpenter_ladder(*(scene.home+14,scene.doorstep+3,pi*.46))
            for board in sorted(boards):
                self.clock_board(*board)
            return

        home, floor_y = scene.home,scene.yard
        jobs = engineer_jobs(old_digits,digits,scene)
        old = clock_boards(old_digits,scene)
        pairs = transfers(old_digits,digits,scene)
        steps = cleanup_steps(old_digits,digits,scene)
        ends,drops,spans,speed,_ = engineer_timeline(old_digits,digits,scene)
        work_time = max(0,elapsed-.8)
        index = min(len(jobs)-1,bisect_right(ends,work_time))
        start_time = ends[index-1] if index else 0
        phase = spans[index][0]+(work_time-start_time)/speed
        board = jobs[index]
        bx,by,_,_ = board
        site = digit_station(board,scene)
        prev = jobs[index-1] if index else None
        following = jobs[index+1] if index+1<len(jobs) else None
        reused = board if board in pairs else next((src for src,dst in pairs.items() if dst==board),None)
        destination = pairs.get(reused)
        previous_x = digit_station(prev,scene) if prev else home
        arrive = prev is None or previous_x != site
        depart = following is None or digit_station(following,scene) != site
        draw_phase = .50 if arrive else .42
        installing = board not in old
        if installing:
            # Convert the shortened timeline back to the authored animation poses.
            phase += min(placement_saving(draw_phase),
                         max(0,phase-draw_phase)*(PLACEMENT_RATE-1))
        perch_y = work_rung(board,scene)
        x = mix(previous_x,site,phase/.24) if arrive else site
        climb_start = .34 if arrive else spans[index][0]
        climb_end = .49 if arrive else (.40 if board not in old else .50)
        from_y = floor_y if arrive else work_rung(prev,scene)
        ground = perch_y
        changing_rung = from_y!=perch_y and climb_start<=phase<climb_end
        if from_y!=perch_y and phase<climb_end:
            ground = step_height(from_y,perch_y,(phase-climb_start)/(climb_end-climb_start))
        lift = ramp((phase-.24)/.10) if arrive else 1
        release = .84 if installing else .76
        if depart:
            if phase>=release:
                ground = floor_y if phase>=.94 else step_height(perch_y,floor_y,(phase-release)/(.94-release))
                changing_rung = phase<.94
            if following is not None:
                lift *= 1-ramp((phase-.94)/.06)
        visible = set(old)
        visible.symmetric_difference_update(jobs[:index])
        if phase>=(.65 if installing else .70):
            visible.symmetric_difference_update((board,))
        for plank in sorted(visible):
            nail_count = sum(phase>=strike for strike in NAIL_STRIKES) if installing and plank==board else 2
            self.clock_board(*plank,nail_count)

        cleanup = work_time-ends[-1]
        state, part = '', 0
        facing_right = (site>previous_x if arrive and phase<.24 else bx+board[2]/2>x)
        if cleanup>=0:
            remaining = cleanup
            for state,start,end,seconds in steps:
                part = ramp(remaining/seconds)
                x = mix(start,end,part)
                facing_right = end>start
                if remaining<seconds:
                    break
                remaining -= seconds
        returning = state=='return'

        if index==0 and phase<.24:
            ground = mix(scene.doorstep,floor_y,phase/.24)
        if returning:
            ground = mix(floor_y,scene.doorstep,part)

        surface_y = floor_y
        if elapsed<.8 or (index==0 and phase<.24) or returning:
            surface_y = ground
        if .35<=elapsed<=duration-.015:
            height = max(0,surface_y-ground)
            self.contact_shadow(x+round(height*.21),surface_y+2,14,round(104/(1+height/72)))

        rest_x,rest_y,rest_angle = (scene.home+14,scene.doorstep+3,pi*.46)
        if elapsed<.8 or returning:
            # Pivot the ladder at the doorstep before leaving and after coming home.
            carry = ramp((elapsed-.35)/.45) if elapsed<.8 else ramp((duration-elapsed)/.4)
            self.move_ladder(x,ground,rest_x,rest_y,rest_angle,carry,surface_y)
        elif cleanup>=0:
            carry = part if state=='lift' else 0
            self.move_ladder(site,floor_y,site,floor_y-2,pi/2,carry,floor_y)
        else:
            self.move_ladder(x,surface_y,x,surface_y-2,pi/2,1-lift,surface_y)

        if elapsed<.35 or elapsed>duration-.015:
            return
        target = board if (.65 if installing else .52)<=phase<(release if installing else .70) else None
        walking = returning if cleanup>=0 else ((arrive and phase<.24) or changing_rung)
        pose = 'hammer' if target else 'walk'
        frame = 1+int(elapsed*7)%2 if walking and pose=='walk' else int(elapsed*8)%2
        climbing = changing_rung and cleanup<0
        row = 3 if target and not installing else 2 if climbing else int(facing_right)
        crouch = round(19*sin(pi*part)) if state=='lift' else 0
        sprite_frame = int(elapsed*7)%4 if walking or (target and not installing) else 0
        if climbing:
            sprite_frame = ((floor_y-ground)//6)%4
        lean = 0
        if installing and .62<phase<release and cleanup<0:
            first,second = nail_heads(*board)
            slide = ramp((phase-.735)/.040)
            reach = mix(first[0],second[0],slide*slide*(3-2*slide))-x
            lean = round(max(-14,min(14,reach*.43))*
                         ramp((phase-.62)/.035)*ramp((release-phase)/.022))
            facing_right = reach>=0
            row = int(facing_right)
        shoulder_x = x+round(lean*.7)
        sprite = self.worker_sprite(x,ground,row,sprite_frame,crouch,lean)
        if not sprite:
            self.farm_worker(x,ground,pose,frame,facing_right,lean)
        # Each fresh plank has a fixed position in the bundle until Robin draws it.
        stock = fresh_stock(old_digits,digits,scene)
        for slot in reversed(range(len(stock))):
            job = stock[slot]
            if job<index:
                continue
            stock_x = x-14+(slot%2)*3
            stock_y = ground-26-slot*4
            if job==index and phase>=draw_phase:
                break
            _,_,sw,sh = jobs[job]
            self.held_board(stock_x,stock_y,max(sw,sh),min(sw,sh),-.22)

        # Cross-digit transfers stay on the belt while other slots are repaired.
        for slot,(src,dst) in enumerate(pairs.items()):
            if jobs.index(src)<index<jobs.index(dst):
                _,_,w,h = src
                self.held_board(x+9,ground-28-3*slot,max(w,h),min(w,h),-.22)

        moving = (board==reused and phase>=.70) or (board==destination and phase<release)
        if moving:
            source_index = jobs.index(reused)
            dest_index = jobs.index(destination)
            seat_time = ends[dest_index]-(spans[dest_index][1]-PLACEMENT_END)*speed
            t = ramp((work_time-drops[source_index])/(seat_time-drops[source_index]))
            smooth = t*t*(3-2*t)
            sx,sy,w,h = reused
            dx,dy,dw,dh = destination
            length,width = max(w,h),min(w,h)
            source_angle = pi/2 if h>w else 0
            dest_angle = pi/2 if dh>dw else 0
            # Follow the same point on the timber through the quarter turn.
            sx += w-1-width//2 if h>w else 7
            sy += 7 if h>w else width//2
            dx += dw-1-width//2 if dh>dw else 7
            dy += 7 if dh>dw else width//2
            arc = sin(pi*t)
            hand_x = mix(sx,dx,smooth)
            hand_y = mix(sy,dy,smooth)-round(8*arc)
            if digit_station(reused,scene)!=digit_station(destination,scene):
                # Carry against the chest while descending, walking and climbing again.
                slot = tuple(pairs).index(reused)
                carry_x,carry_y = x+9,ground-28-3*slot
                belt_angle = -.22
                if board==reused:
                    carry = ramp((phase-.70)/.06)
                    hand_x = mix(sx,carry_x,carry)
                    hand_y = mix(sy,carry_y,carry)
                    angle = source_angle*(1-carry)+belt_angle*carry
                else:
                    place = ramp((phase-.49)/.16)
                    hand_x = mix(carry_x,dx,place)
                    hand_y = mix(carry_y,dy,place)
                    angle = belt_angle*(1-place)+dest_angle*place
            else:
                angle = source_angle+(dest_angle-source_angle)*smooth
                if source_angle==dest_angle:
                    angle -= .18*arc
            if work_time<seat_time:
                self.held_board(hand_x,hand_y,length,width,angle)

        elif installing and draw_phase<=phase<release:
            w,h = board[2:]
            vertical = h>w
            length,width = max(w,h),min(w,h)
            # Lift the slat against the chest, turn it, then press it onto the sign.
            t = ramp((phase-draw_phase)/(.65-draw_phase))
            final_angle = pi/2 if vertical else 0
            tilted = final_angle-.22
            approach = ramp(t/.70)
            approach *= approach*(3-2*approach)
            settle = ramp((t-.70)/.30)
            angle = -.22+(tilted+.22)*approach+.22*settle
            seat_x = bx+(w-1-width//2 if vertical else 7)
            seat_y = by+(7 if vertical else width//2)
            hand_x = mix(stock_x,seat_x,approach)
            hand_y = mix(stock_y,seat_y,approach)-round(7*sin(pi*approach))
            if phase<.65:
                self.held_board(hand_x,hand_y,length,width,angle)
        if moving or (installing and draw_phase<=phase<release):
            # The support hand stays on the near end through the second nail.
            shoulder = shoulder_x+(7 if hand_x>x else -7)
            elbow = (shoulder+hand_x)//2
            elbow_y = (ground-39+hand_y)//2+6
            set_color(self.r,142,77,54,255)
            for dy in range(4):
                draw_line(self.r,shoulder,ground-39+dy,elbow,elbow_y+dy)
                draw_line(self.r,elbow,elbow_y+dy,hand_x,hand_y+dy)
            self.box(hand_x-3,hand_y,6,4,(243,183,123))
        if target and installing:
            self.drive_nail(board,phase,shoulder_x,ground)
        elif target:
            hx,hy = bx+4,by+4-round(6*abs(sin(elapsed*21)))
            set_color(self.r,171,109,73,255)
            draw_line(self.r,x-10,ground-35,hx+5,hy+10)
            self.box(hx+3,hy+1,3,11,(210,155,87))
            self.box(hx-3,hy-2,12,5,(173,177,164))
        # A surplus slat goes directly onto the bundle and stays there through the return.
        for slot,kept in enumerate(surplus_stock(old_digits,digits,scene)):
            if work_time<drops[kept]:
                break
            ox,oy,w,h = jobs[kept]
            length,width = max(w,h),min(w,h)
            vertical = h>w
            # Guide the grip from the mounting point to the belt before descending.
            t = ramp((work_time-drops[kept])/(.07*speed))
            ease = t*t*(3-2*t)
            grip_x = mix(ox+(w-1-width//2 if vertical else 7),x-22+(slot%2)*3,ease)
            grip_y = mix(oy+(7 if vertical else width//2),ground-29-slot*4+crouch,ease)
            angle = (pi/2 if vertical else 0)*(1-ease)-.25*ease
            self.held_board(grip_x,grip_y,length,width,angle)
            if t<1:
                self.box(grip_x-3,grip_y,6,4,(243,183,123))
            else:
                self.box(grip_x-2,grip_y-width//2,4,width,(111,74,50))
        if pairs:
            first_fit = min(jobs.index(b) for b in pairs.values())
            fitted_at = ends[first_fit]-(spans[first_fit][1]-PLACEMENT_END)*speed
            age = work_time-fitted_at
            if 0<=age<1.15:
                self.carpenter_chat(x,ground,scene,age,8,'Vừa khít!')

    def draw_clock_preview(self,before,after,elapsed,scene,paused=False):
        self.box(0,0,1024,768,(0,0,0))
        old_face = self.face
        self.face = self.clock_font('engineer')
        try:
            self.draw_engineer(after,before,elapsed,scene)
        finally:
            self.face = old_face
        self.text(46,24,f'{scene.label}   {before} sang {after}',24,INK)
        toggle = 'Tiếp tục' if paused else 'Tạm dừng'
        self.text(46,711,f'Trái/phải  Đổi lượt     SELECT  {toggle}     A  Xem lại     B  Quay lại',21,DIM)
        present(self.r)

    def draw_clock(self, now, style, old_digits='', elapsed=0, feed=None):
        # Stock reflows into a native portrait canvas. Other faces retain their proportions.
        # Slide do máy chủ dựng xoay dọc khi có khung dọc; máy chủ cũ chỉ có khung ngang.
        portrait = bool(self.aod_angle and style=='stock' and feed and feed.config and
                        (feed.config['url'].split('?',1)[0].endswith('/api/aod/screen') or
                         feed.data and 'indices' in feed.data) and
                        (self.aod_slide == 'market' or portrait_ops(feed.data,self.aod_slide)))
        size = (768,1024) if portrait else (1024,768)
        target = None
        if self.aod_angle:
            if size not in self.aod_targets:
                tex = create_texture(self.r,0x16762004,2,*size)
                if tex:
                    texture_filter(tex,1)
                    self.aod_targets[size] = tex
            target = self.aod_targets.get(size)
            if not target or set_target(self.r,target) != 0:
                return
        old_face = self.face
        self.face = self.clock_font(style)
        try:
            self.draw_clock_face(now,style,old_digits,elapsed,feed,bool(target and portrait))
        finally:
            self.face = old_face
            if target:
                set_target(self.r,None)
        if target:
            self.box(0,0,1024,768,(0,0,0))
            dest = Rect(128,-128,768,1024) if portrait else Rect(128,96,768,576)
            copy_rotated(self.r,target,None,c.byref(dest),self.aod_angle,None,0)
        present(self.r)

    def draw_clock_face(self, now, style, old_digits, elapsed, feed, portrait):
        minute = time.strftime('%H:%M', now)
        self.box(0, 0, 1024, 768, (0,0,0))
        if style in WORKSHOPS:
            self.draw_engineer(minute, old_digits, elapsed, WORKSHOPS[style])
        elif style == 'calendar':
            mint = (139,215,192)
            first, count = calendar.monthrange(now.tm_year, now.tm_mon)
            self.text(72, 189, f'Tháng {now.tm_mon}', 37, INK)
            for col, label in enumerate(('T2','T3','T4','T5','T6','T7','CN')):
                center = 94+col*60
                self.text(center-self.width(label,19)//2, 264, label, 19, DIM)
            self.box(72, 301, 404, 1, (44,60,60))
            for day in range(1,count+1):
                row, col = divmod(first+day-1,7)
                center, y = 94+col*60, 318+row*46
                today = day==now.tm_mday
                if today:
                    self.pill(center-21,y-5,42,42,mint)
                label = str(day)
                self.text(center-self.width(label,26)//2,y,label,26,BG if today else INK)
            weekdays = ('Thứ hai','Thứ ba','Thứ tư','Thứ năm','Thứ sáu','Thứ bảy','Chủ nhật')
            self.text(572, 270, weekdays[now.tm_wday].upper(), 23, (139,215,192))
            self.text(564, 304, minute, 115, (230,234,221))
            self.box(573, 462, 34, 2, (122,197,174))
            self.text(572, 486, f'{now.tm_mday} tháng {now.tm_mon}, {now.tm_year}', 27, (163,181,181))
        elif style == 'stock':
            draw_stock(self, now, feed, portrait)
        else:
            self.text((1024-self.width(minute,140))//2, 290, minute, 140, (158,168,181))
        self.status(clock=False,offset=-256 if portrait else 0)

    def draw_preferences(self,title,rows,selected,start,footer):
        self.box(0,0,1024,768,BG)
        self.text(60,47,title,40,INK)
        self.status()
        for slot,(label,value) in enumerate(rows[start:start+4]):
            y = 150+slot*126
            active = start+slot==selected
            self.box(60,y,886,104,(34,53,72) if active else PANEL)
            if active:
                self.box(60,y,4,104,ACCENT)
            self.text(84,y+32,label,28,INK)
            room = 800-self.width(label,28)
            size = 20 if title=='Hướng dẫn' else 25
            shown = min(self.width(value,size),room)
            self.text(922-shown,y+34,value,size,ACCENT if active else DIM,room)
        if len(rows)>4:
            track = 482
            thumb = track*4//len(rows)
            self.box(962,150,4,track,PANEL)
            self.box(962,150+(track-thumb)*start//(len(rows)-4),4,thumb,ACCENT)
        self.text(62,701,footer,22,DIM)
        present(self.r)

    def draw_keyboard(self, title, value, keys, selected, columns, note=''):
        self.box(0,0,1024,768,BG)
        self.text(60,40,title,34,INK)
        self.box(60,104,904,150,PANEL)
        # Đường dẫn dài tự xuống dòng; con trỏ là gạch dưới ở cuối.
        lines = [value[i:i+62] for i in range(0,len(value),62)] or ['']
        for row,line in enumerate(lines[-4:]):
            self.text(78,116+row*33,line,23,INK)
        last = lines[-1]
        self.box(78+self.width(last,23)+2,116+(min(len(lines),4)-1)*33+27,14,2,ACCENT)
        for index,key in enumerate(keys):
            row,col = divmod(index,columns)
            x,y = 60+col*91,280+row*76
            active = index==selected
            self.box(x,y,85,68,(34,53,72) if active else PANEL)
            if active:
                self.box(x,y+64,85,4,ACCENT)
            self.text(x+(85-self.width(key,32))//2,y+13,key,32,INK)
        if note:
            self.text(62,668,note,21,ACCENT)
        self.text(62,711,'A  Nhập     X  Xoá     L1/R1  Chữ hoa     SELECT  Lưu     B  Huỷ',21,DIM)
        present(self.r)

    def update_status(self):
        now = time.monotonic()
        if self.last_status and now-self.last_status < 0.75:
            return False
        self.last_status = now
        def read(path):
            try:
                return path.read_text().strip()
            except OSError:
                return ''
        capacity = read(BATTERY)
        self.battery_text = f'{capacity}%' if capacity.isdigit() else '—'
        self.charge = read(BATTERY.parent/'status')
        self.charging = self.charge=='Charging'
        wlan = Path('/sys/class/net/wlan0')
        flags = read(wlan/'flags')
        enabled = bool(int(flags or '0',16) & 1)
        self.wifi_icon = 0 if enabled and read(wlan/'operstate')=='up' else 1 if enabled else 2
        self.performance_active = (Path('/usr/trimui/scene/com.trimui.cpuperformance.sh').is_file()
                                   and read(Path('/sys/class/gpio/gpio243/value'))=='1')
        values = (self.battery_text,self.charge,self.wifi_icon,self.performance_active)
        changed = self.state_values != values
        self.state_values = values
        return changed

    def status(self, clock=True, offset=0):
        if self.performance_active and self.performance_icon:
            copy(self.r,self.performance_icon,None,c.byref(Rect(720+offset,36,44,28)))
        if self.status_icons:
            copy(self.r,self.status_icons,c.byref(Rect(40*self.wifi_icon,0,40,32)),
                 c.byref(Rect(775+offset,34,40,32)))
            if self.charging:
                copy(self.r,self.status_icons,c.byref(Rect(120,0,40,32)),c.byref(Rect(870+offset,36,30,26)))
        self.text(866+offset-self.width(self.battery_text,21),38,self.battery_text,21,INK)
        if clock:
            self.text(907, 35, time.strftime('%H:%M'), 25, INK)

    def star(self, x, y, variant, size=30):
        copy(self.r, self.stars, c.byref(Rect(30*variant,0,30,30)), c.byref(Rect(x,y,size,size)))

    def draw(self, page, games, index, favorites, focus, cover_offset=0, tabs_focused=False):
        blend_mode(self.r, 1)
        self.box(0, 0, 1024, 768, (19, 30, 54))
        if games and TABS[page] != 'Ứng dụng':
            game = games[index]
            _, _, glow = self.art(game)
            if glow:
                copy(self.r, glow, None, None)
        if self.scrim:
            copy(self.r, self.scrim, None, None)
        else:
            self.shade(0, 0, 1024, 768, 185)
        x = 69
        for tab, label in enumerate(TABS):
            width = 30 if label=='Yêu thích' else self.width(label, 22)
            if tab==page:
                self.pill(x-13, 29, width+26, 45, ACCENT if tabs_focused else INK)
            if label=='Yêu thích':
                self.star(x,36,1 if tab==page else 0)
            else:
                self.text(x, 38, label, 22, BG if tab==page else INK)
            x += width+30
        self.status()
        if TABS[page] == 'Hệ máy':
            self.text(212, 710, 'L1 / R1   Đổi hệ máy', 21, DIM)
        if TABS[page] == 'Ứng dụng':
            self.paint_tiles([(app.title, app.art) for app in games], index, not tabs_focused)
            self.text(64, 705, f'{index+1} / {len(games)}', 21, DIM)
            self.text(571, 710, 'Mở', 21, INK)
            self.text(738, 710, 'Giữ START   Thoát', 21, DIM)
            present(self.r)
            return
        if games:
            # Interpolate both tile sizes and the start of the visible window.
            anchor = min(max(focus-1, 0), max(len(games)-7, 0))
            first = floor(anchor)
            x = 51 - (anchor-first)*126
            for pos in range(first, min(first+9, len(games))):
                weight = max(0, 1-abs(pos-focus))
                side = round(105 + 38*weight)
                left = round(x)
                top = 132 - round(16*weight)
                if pos==index and not tabs_focused:
                    self.box(left-4, top-4, side+8, side+8, ACCENT)
                    self.box(left-2, top-2, side+4, side+4, BG)
                self.box(left, top, side, side, PANEL)
                self.picture(games[pos], left, top, side, side)
                x += side+21
            self.picture(game, 655+cover_offset, 311, 307, 330, contain=True)
            self.box(53, 367, 29, 3, ACCENT)
            self.text(53, 384, NAMES.get(game.system, game.system), 23, ACCENT, 570)
            size = 55 if self.width(game.title, 55) < 1130 else 43
            lines = ['']
            for word in game.title.split():
                line = (lines[-1]+' '+word).strip()
                if lines[-1] and self.width(line,size)>566:
                    lines.append(word)
                else:
                    lines[-1] = line
            for row, line in enumerate(lines[:3]):
                self.text(50, 427+row*(size+3), line, size, INK, 575)
            self.pill(51, 618, 136, 54, INK)
            self.text(51+(136-self.width('Chơi',25))//2, 629, 'Chơi', 25, BG)
            self.pill(201, 618, 54, 54, PANEL)
            self.star(215, 632, 2 if game.key in favorites else 0, size=26)
            self.text(52, 713, f'{index+1} / {len(games)}', 19, DIM)
        else:
            self.text(52, 391, 'Chưa có game yêu thích' if TABS[page]=='Yêu thích' else 'Chưa có game', 44)
        self.text(494, 710, 'SELECT   Xem lưới', 21, DIM)
        self.text(738, 710, 'Giữ START   Thoát', 21, DIM)
        present(self.r)

    def prepare_menu(self, tab, items, selected):
        key = (tab, selected, len(items))
        if self.menu_texture and self.menu_key != key:
            if set_target(self.r, self.menu_texture) != 0:
                destroy(self.menu_texture)
                self.menu_texture = None
                return
            try:
                self.paint_menu(tab, items, selected)
                self.menu_key = key
            finally:
                set_target(self.r, None)

    def draw_menu(self, tab, items, selected):
        self.prepare_menu(tab, items, selected)
        if self.menu_texture:
            copy(self.r, self.menu_texture, None, None)
        else:
            self.paint_menu(tab, items, selected)
        self.status()
        present(self.r)

    def paint_menu(self, tab, items, selected):
        self.box(0, 0, 1024, 768, BG)
        self.text(64, 43, 'Chọn hệ máy' if tab=='Hệ máy' else tab, 39, INK)
        if not items:
            self.text(64, 340, 'Chưa có game yêu thích' if tab=='Yêu thích' else 'Danh sách trống', 32)
        elif tab=='Hệ máy':
            names = {'FC':'NES / Famicom', 'FBNEO':'FinalBurn Neo', 'JAVA':'Java', 'MS':'Master System'}
            start = max(0, selected//GRID_COLUMNS-GRID_ROWS+1)*GRID_COLUMNS
            for offset, system in enumerate(items[start:start+GRID_ROWS*GRID_COLUMNS]):
                row, column = divmod(offset, GRID_COLUMNS)
                x, y = 64+column*231, 185+row*106
                label = names.get(system, NAMES.get(system,system))
                active = start+offset == selected
                self.text(x, y, label, 25, ACCENT if active else INK, 216)
                if active:
                    self.box(x, y+40, min(self.width(label,25),216), 3, ACCENT)
        else:
            self.paint_tiles([(entry.title,entry.art) for entry in items], selected)
            self.text(178, 702, items[selected].title, 22, INK, 600)
        if items:
            self.text(64, 702, f'{selected+1} / {len(items)}', 21, DIM)
        self.text(852, 702, 'B   Đóng', 22, INK)

    def paint_tiles(self, items, selected, focused=True):
        first_row = max(0, selected//GRID_COLUMNS-GRID_ROWS+1)
        start = first_row*GRID_COLUMNS
        for offset, (label,path) in enumerate(items[start:start+GRID_COLUMNS*GRID_ROWS]):
            row, column = divmod(offset, GRID_COLUMNS)
            x, y = 60+column*230, 118+row*184
            active = focused and start+offset == selected
            if active:
                self.box(x-3, y-3, 219, 171, ACCENT)
            self.box(x, y, 213, 165, (39, 60, 84) if active else PANEL)
            if path not in self.system_icons:
                tex, bounds, glow = self.load_art(str(path), (160,96))
                if glow:destroy(glow)
                self.system_icons[path] = tex, bounds
            tex, bounds = self.system_icons[path]
            if tex:
                scale = min(160/bounds.w, 96/bounds.h, 2.0)
                w, h = round(bounds.w*scale), round(bounds.h*scale)
                dest = Rect(x+(213-w)//2, y+13+(96-h)//2, w, h)
                copy(self.r, tex, c.byref(bounds), c.byref(dest))
            size = 23 if self.width(label,23)<=197 else 19
            self.text(x+max(8,(213-self.width(label,size))//2), y+(119 if tex else 65),
                      label, size, INK, 197)
