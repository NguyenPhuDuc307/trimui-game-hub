from functools import lru_cache
import calendar
import ctypes as c
from pathlib import Path
from math import floor, sqrt, sin, cos, pi
import time
from library import NAMES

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
SIGN_CENTER_X, SIGN_CENTER_Y = 456, 337
COTTAGE_X, DOORSTEP_Y, YARD_Y = 810, 411, 466
DIGIT_CENTERS = (-153, -63, 63, 153)

@lru_cache(maxsize=8)
def clock_boards(digits):
    patterns = ('abcdef','bc','abdeg','abcdg','bcfg','acdfg','acdefg','abc','abcdefg','abcdfg')
    segments = ((9,0,48,11),(57,9,11,40),(57,60,11,40),
                (9,99,48,11),(0,60,11,40),(0,9,11,40),(9,50,48,11))
    boards = []
    for digit,offset in zip(digits.replace(':',''),DIGIT_CENTERS):
        glyph = [r for name,r in zip('abcdefg',segments) if name in patterns[int(digit)]]
        if digit=='1':
            # A timber foot and a short flag keep the narrow numeral visually balanced.
            glyph = [(15,5,19,10),(30,0,11,48),(30,52,11,45),(3,99,65,11)]
        left = min(x for x,y,w,h in glyph)
        right = max(x+w for x,y,w,h in glyph)
        top = min(y for x,y,w,h in glyph)
        bottom = max(y+h for x,y,w,h in glyph)
        ox = SIGN_CENTER_X+offset-(left+right+2)//2
        oy = SIGN_CENTER_Y-(top+bottom+3)//2
        boards.extend((ox+x,oy+y,w,h) for x,y,w,h in glyph)
    return frozenset(boards)

@lru_cache(maxsize=4)
def engineer_jobs(before, after):
    old, new = clock_boards(before), clock_boards(after)
    # Work on one ladder column at a time, from the cottage toward the left.
    return sorted(old ^ new,key=lambda board: (-board[0], board in new, board[1]))

@lru_cache(maxsize=4)
def cleanup_steps(before, after):
    jobs = engineer_jobs(before, after)
    if not jobs:
        return ()
    old = clock_boards(before)
    ladder = jobs[-1][0]+21
    current = ladder
    steps = []
    for land in sorted({board[0]+22 for board in jobs if board in old}):
        stop = land+14
        steps.append(('walk',current,stop,max(.32,abs(stop-current)/115)))
        steps.append(('collect',stop,stop,1.25))
        current = stop
    if current!=ladder:
        steps.append(('walk',current,ladder,max(.4,abs(current-ladder)/115)))
    steps.append(('lift',ladder,ladder,.85))
    steps.append(('return',ladder,COTTAGE_X,max(1.45,abs(COTTAGE_X-ladder)/145)))
    return tuple(steps)

def engineer_duration(before, after):
    finish = 1.2 + sum(step[3] for step in cleanup_steps(before,after))
    return min(56,finish + 3.6*len(engineer_jobs(before,after)))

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
    def __init__(self):
        if init(0x20)!=0:raise RuntimeError(error())
        self.w=window(b'Game Hub',0,0,1024,768,1)
        self.r=renderer(self.w,-1,2) or renderer(self.w,-1,1)
        if not self.r:raise RuntimeError(error())
        if ttf.TTF_Init()!=0:raise RuntimeError(error())
        linear(b'SDL_RENDER_SCALE_QUALITY', b'linear')
        self.fonts={}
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
        self.worker_atlas = None
        self.workshop = None
        self.stars, _, _ = self.make_texture(load(bytes(Path(__file__).with_name('stars.png'))))
        self.status_icons, _, _ = self.make_texture(load(bytes(Path(__file__).with_name('status-icons.png'))))
        self.scrim, _, _ = self.make_texture(load(bytes(Path(__file__).with_name('scrim.png'))))

    def close(self):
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

    def box(self,x,y,w,h,col):
        set_color(self.r,*col,255)
        fill(self.r,c.byref(Rect(x,y,w,h)))

    def font(self,size):
        if size not in self.fonts:
            f=open_font(str(Path(__file__).with_name('Roboto.ttf')).encode(),size)
            if not f:raise RuntimeError(error())
            self.fonts[size]=f
        return self.fonts[size]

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
        key = (msg, size, col)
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

    def farm_workshop(self, door):
        if self.workshop is None:
            asset = Path(__file__).with_name('farm-layout-local.png')
            self.workshop = False
            if asset.is_file():
                self.workshop, _, _ = self.make_texture(load(bytes(asset)))
                if self.workshop:
                    texture_filter(self.workshop,0)
        if self.workshop:
            copy(self.r,self.workshop,None,c.byref(Rect(32,66,960,640)))
            width = round(21*door)
            if width:
                self.box(COTTAGE_X+10-width,DOORSTEP_Y-65,width,54,(48,32,26))
        else:
            self.box(SIGN_CENTER_X-248,SIGN_CENTER_Y-88,496,176,(80,56,40))
            self.box(SIGN_CENTER_X-232,SIGN_CENTER_Y-73,464,146,(50,62,52))

    def clock_board(self, x, y, w, h, nail_count=2):
        self.box(x+2,y+3,w,h,(54,34,25))
        self.box(x,y,w,h,(207,155,91))
        self.box(x+1,y,w-2,2,(245,204,135))
        self.box(x,y+2,2,h-4,(232,184,111))
        if w>h:
            self.box(x+10,y+5,16,1,(162,111,67))
            self.box(x+24,y+6,9,1,(162,111,67))
            nails = ((x+3,y+4),(x+w-6,y+4))
        else:
            self.box(x+5,y+9,1,14,(162,111,67))
            self.box(x+6,y+22,1,8,(162,111,67))
            nails = ((x+4,y+3),(x+4,y+h-6))
        for nx,ny in nails[:nail_count]:
            self.box(nx,ny,3,3,(84,70,55))
            self.box(nx,ny,2,1,(218,208,173))

    def held_board(self, hand_x, hand_y, length, width, angle):
        # The hand grips the same spot in the grain throughout the rotation.
        along, across = cos(angle), sin(angle)
        grip = length//3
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

    def worker_sprite(self, x, feet, row, frame, crouch=0):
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
        if self.worker_atlas:
            copy(self.r,self.worker_atlas,c.byref(Rect(frame*16,row*32,16,32)),
                 c.byref(Rect(x-24,feet-93+crouch,48,96-crouch)))
        return bool(self.worker_atlas)

    def farm_worker(self, x, ground, pose, frame, face_right):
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
               'sweep': ('    orro','   orrso','  offpo','  oppo')}[pose]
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
                        self.box(x+(offset-8)*scale,ground+(row-24)*scale,
                                 (stop-col)*scale,scale,palette[mark])
                    col = stop
        layer(head+body+legs[frame if pose=='walk' else 0],0)
        layer(arm,12 if pose=='hammer' else 14)

    def carpenter_ladder(self, x, base, angle):
        # Rotate both rails and the rungs about the foot of the ladder.
        dx, dy = cos(angle), -sin(angle)
        def point(length, width):
            return round(x+length*dx-width*dy), round(base+length*dy+width*dx)
        for length in range(0,175,3):
            for width in (-8,8):
                px,py = point(length,width)
                self.box(px,py,4,4,(164,108,63))
        for length in range(6,174,12):
            for width in range(-6,9,3):
                px,py = point(length,width)
                self.box(px,py,4,3,(214,163,99))

    def draw_engineer(self, digits, old_digits, elapsed):
        changed = [i for i in range(len(old_digits)) if old_digits[i]!=digits[i]][::-1]
        duration = engineer_duration(old_digits,digits)
        working = bool(changed and elapsed < duration)
        def ramp(value):
            return max(0,min(1,value))
        def mix(start,end,fraction):
            return round(start+(end-start)*ramp(fraction))
        self.farm_workshop(ramp(min(elapsed,duration-elapsed)*3) if working else 0)
        boards = clock_boards(digits)
        for dot in (SIGN_CENTER_Y-26,SIGN_CENTER_Y+16):
            self.box(SIGN_CENTER_X-5,dot,10,10,(202,153,95))
            self.box(SIGN_CENTER_X-2,dot+3,4,4,(97,82,64))
        if not working:
            for board in sorted(boards):
                self.clock_board(*board)
            return

        home, floor_y = COTTAGE_X,YARD_Y
        jobs = engineer_jobs(old_digits,digits)
        old = clock_boards(old_digits)
        steps = cleanup_steps(old_digits,digits)
        slot = (duration-1.2-sum(step[3] for step in steps))/len(jobs)
        work_time = max(0,elapsed-.8)
        index = min(len(jobs)-1,int(work_time/slot))
        phase = (work_time-index*slot)/slot
        board = jobs[index]
        bx,by,_,_ = board
        site = bx+21
        prev = jobs[index-1] if index else None
        following = jobs[index+1] if index+1<len(jobs) else None
        same_column = prev is not None and prev[0]==bx
        stay_up = following is not None and following[0]==bx
        previous_x = prev[0]+21 if prev else home
        previous_y = prev[1]+43 if same_column else floor_y
        x = mix(previous_x,site,phase/.24)
        ground = mix(previous_y,by+43,(phase-(0 if same_column else .34))/(.52 if same_column else .18))
        lift = 1 if same_column else ramp((phase-.24)/.10)
        installing = board not in old
        release = .84 if installing else .76
        if not stay_up:
            ground = mix(ground,floor_y,(phase-release)/(.92-release))
            lift *= 1-ramp((phase-.90)/.10)
        visible = set(old)
        visible.symmetric_difference_update(jobs[:index])
        if phase>=(.65 if installing else .70):
            visible.symmetric_difference_update((board,))
        for plank in sorted(visible):
            nail_count = int(phase>=.715)+int(phase>=.815) if installing and plank==board else 2
            self.clock_board(*plank,nail_count)

        cleanup = work_time-slot*len(jobs)
        state, part = '', 0
        collected = set()
        facing_right = False
        if cleanup>=0:
            remaining = cleanup
            for state,start,end,seconds in steps:
                part = ramp(remaining/seconds)
                if state=='collect' and part>=.6:
                    collected.add(start-14)
                x = mix(start,end,part)
                facing_right = end>start
                if remaining<seconds:
                    break
                remaining -= seconds
        sweeping = state=='collect'
        returning = state=='return'
        for i,(ox,oy,w,h) in enumerate(jobs):
            age = work_time-(i+.70)*slot
            if age<0 or jobs[i] not in old:
                continue
            land = ox+22
            if land in collected:
                continue
            fall = ramp(age/.56)
            px = mix(ox,land,fall)
            py = mix(oy,floor_y-8-i%3*4,fall*fall)-round(12*sin(pi*fall))
            pw,ph = mix(w,31,fall),mix(h,5,fall)
            self.box(px,py,pw,ph,(202,148,83))
            self.box(px+1,py,max(1,pw-2),2,(240,193,120))

        if elapsed<.35 or elapsed>duration-.35:
            return
        target = board if (.65 if installing else .52)<=phase<release else None
        if cleanup>=0:
            base = mix(floor_y-2,floor_y-24,part) if state=='lift' else floor_y-2
            self.carpenter_ladder(x if returning else site,floor_y-24 if returning else base,pi)
        else:
            self.carpenter_ladder(x,mix(floor_y-24,floor_y-2,lift),pi-lift*pi*.5)
        walking = state in ('walk','return') if cleanup>=0 else (phase<.52 or release<=phase<1)
        pose = 'sweep' if sweeping else 'hammer' if target else 'walk'
        frame = 1+int(elapsed*7)%2 if walking and pose=='walk' else int(elapsed*8)%2
        if index==0 and phase<.24:
            ground = mix(DOORSTEP_Y,floor_y,phase/.24)
        if returning:
            ground = mix(floor_y,DOORSTEP_Y,part)
        climbing = walking and ground<floor_y-4 and lift>.95 and cleanup<0
        row = 3 if target else 4 if sweeping else 2 if climbing else int(facing_right)
        crouch = round(19*sin(pi*part)) if sweeping or state=='lift' else 0
        sprite = self.worker_sprite(x,ground,row,int(elapsed*7)%4 if walking or target or sweeping else 0,crouch)
        if not sprite:
            self.farm_worker(x,ground,pose,frame,facing_right)
        if installing and phase<release:
            w,h = board[2:]
            vertical = h>w
            length,width = max(w,h),min(w,h)
            # Lift the slat against the chest, turn it, then press it onto the sign.
            t = ramp((phase-.42)/.23)
            smooth = t*t*(3-2*t)
            angle = (-.22)*(1-smooth)+(pi/2 if vertical else 0)*smooth
            seat_x = bx+(w-1-width//2 if vertical else length//3)
            seat_y = by+(length//3 if vertical else width//2)
            hand_x = mix(x-13,seat_x,smooth)
            hand_y = mix(ground-29,seat_y,smooth)-round(7*sin(pi*t))
            if phase<.65:
                self.held_board(hand_x,hand_y,length,width,angle)
            self.box(hand_x-3,hand_y+1,7,4,(197,126,83))
            self.box(hand_x-3,hand_y,5,3,(243,183,123))
        if target:
            bx,by,w,h = target
            if installing:
                second = phase>=.745
                nail_x = bx+(w-5 if second and w>h else 4)
                nail_y = by+(h-5 if second and h>w else 4)
                strike = .815 if second else .715
                swing = round(13*min(1,abs(phase-strike)/.047))
                hx,hy = nail_x,nail_y-swing
            else:
                hx,hy = bx+4,by+4-round(6*abs(sin(elapsed*21)))
            set_color(self.r,171,109,73,255)
            draw_line(self.r,x-10,ground-35,hx+5,hy+10)
            self.box(hx+3,hy+1,3,11,(210,155,87))
            self.box(hx-3,hy-2,12,5,(173,177,164))
        if sweeping and part<.45:
            tip = x-27+round(9*sin(phase*15))
            for j in range(10):
                self.box(mix(x-13,tip,j/9),ground-31+j*3,3,5,(175,127,71))
            self.box(tip-5,ground-2,15,5,(214,164,82))
        # Fresh timber on the outward walk, salvaged timber on the way back.
        if (cleanup<0 and not installing and pose=='walk' and ground>=floor_y-2) or collected:
            pile = min(3,len(collected)) if cleanup>=0 else 3
            carry_y = ground-30+crouch
            for j in range(pile):
                self.box(x-22+j*2,carry_y-j*5,42,5,(208-j*12,154-j*9,89))
            self.box(x+2,carry_y-(pile-1)*5,4,pile*5,(107,76,56))

    def draw_clock(self, now, style, old_digits='', elapsed=0):
        minute = time.strftime('%H:%M', now)
        self.box(0, 0, 1024, 768, (0,0,0))
        if style == 'engineer':
            self.draw_engineer(minute, old_digits, elapsed)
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
        else:
            self.text((1024-self.width(minute,140))//2, 290, minute, 140, (158,168,181))
        self.status(clock=False)
        present(self.r)

    def draw_preferences(self, rows, selected, guide=False):
        self.box(0,0,1024,768,BG)
        self.text(60,47,'Hướng dẫn Game Hub' if guide else 'Cài đặt Game Hub',40,INK)
        self.status()
        if guide:
            shortcuts = (
                ('D-pad / Joystick', 'Di chuyển trong danh sách hoặc lưới.'),
                ('L1 / R1', 'Đổi hệ trong tab Hệ máy.'),
                ('Lên', 'Chọn tab bằng trái/phải. Nhấn xuống hoặc A để mở.'),
                ('SELECT', 'Mở lưới của tab. Ở Hệ máy, chọn hệ để xem game.'),
                ('A', 'Chơi game, mở ứng dụng hoặc xác nhận.'),
                ('X', 'Thêm hoặc bỏ sao khi đang xem game ở dải ảnh bìa.'),
                ('Y', 'Bật hoặc tắt đồng hồ AOD.'),
                ('B', 'Đóng lưới hoặc quay lại màn hình trước.'),
                ('Giữ START', 'Giữ 1,5 giây để thoát Game Hub.'),
            )
            self.text(62,126,'Trong cài đặt, dùng lên/xuống để chọn mục, trái/phải để chỉnh.',24,INK)
            self.text(62,162,'Game Hub tự lưu ngay khi bạn thay đổi.',22,DIM)
            for i,(button,description) in enumerate(shortcuts):
                y = 219+i*52
                self.text(62,y,button,23,ACCENT)
                self.text(274,y,description,23,INK,700)
        else:
            for index,(label,value) in enumerate(rows):
                y = 179+index*101
                active = index==selected
                self.box(60,y,904,84,(34,53,72) if active else PANEL)
                if active:
                    self.box(60,y,4,84,ACCENT)
                self.text(85,y+25,label,27,INK)
                self.text(929-self.width(value,25),y+26,value,25,ACCENT if active else DIM)
        self.text(62,701,'B   Quay lại',22,DIM)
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

    def status(self, clock=True):
        if self.performance_active and self.performance_icon:
            copy(self.r,self.performance_icon,None,c.byref(Rect(720,36,44,28)))
        if self.status_icons:
            copy(self.r,self.status_icons,c.byref(Rect(40*self.wifi_icon,0,40,32)),
                 c.byref(Rect(775,34,40,32)))
            if self.charging:
                copy(self.r,self.status_icons,c.byref(Rect(120,0,40,32)),c.byref(Rect(870,36,30,26)))
        self.text(866-self.width(self.battery_text,21),38,self.battery_text,21,INK)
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
