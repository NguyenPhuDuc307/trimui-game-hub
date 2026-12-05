import json
import re
from pathlib import Path
from dataclasses import dataclass

SD = Path('/mnt/SDCARD')
APP = Path(__file__).resolve().parent
NAMES = {'FC': 'Nintendo Entertainment System', 'SFC': 'Super Nintendo', 'PS': 'PlayStation',
         'PSP': 'PlayStation Portable', 'MD': 'Mega Drive', 'GBA': 'Game Boy Advance',
         'GB': 'Game Boy', 'GBC': 'Game Boy Color', 'NDS': 'Nintendo DS', 'DC': 'Dreamcast',
         'N64': 'Nintendo 64', 'PORTS': 'Trò chơi độc lập'}

def read_json(file, default):
    try:
        return json.loads(file.read_text(errors='replace'))
    except (OSError, ValueError):
        return default

@dataclass(frozen=True)
class Game:
    title: str
    system: str
    launch: Path
    cwd: Path
    rom: str
    art: Path

    @property
    def key(self):
        return self.rom or str(self.launch)

class Library:
    def __init__(self):
        self.games = {}
        self.groups = {}
        self.by_launch = {}
        self.recent = []
        self.by_rom = {}
        for config in sorted((SD/'Emus').glob('*/config.json')):
            cfg = read_json(config, {})
            if not all(cfg.get(k) for k in ('rompath', 'launch', 'extlist')):
                continue
            folder = config.parent
            romdir = (folder/cfg['rompath']).resolve()
            launcher = (folder/cfg['launch']).resolve()
            if not launcher.is_file() or not romdir.is_relative_to(SD/'Roms') or not romdir.is_dir():
                continue
            extensions = {'.'+x.lower() for x in cfg['extlist'].split('|') if x}
            artdir = folder/cfg.get('imgpath', '')
            for rom in romdir.rglob('*'):
                if rom.suffix.lower() not in extensions or any(p.startswith('.') for p in rom.relative_to(romdir).parts):
                    continue
                if not rom.is_file() or (rom.suffix.lower()=='.bin' and any(rom.parent.glob('*.cue')) and (rom.with_suffix('.cue').exists() or rom.parent!=romdir)):
                    continue
                key = str(rom)
                if key in self.games:
                    continue
                game = Game(rom.stem,romdir.name,launcher,folder,key,artdir/(rom.stem+'.png'))
                self.add(game)
                self.by_rom[key] = game
        for config in sorted((SD/'Ports').glob('*/config.json')):
            cfg = read_json(config,{})
            if not cfg.get('launch'):
                continue
            launch = (config.parent/cfg['launch']).resolve()
            if not launch.is_file():
                launch = (config.parent / cfg['launch'].replace(r'\ ', ' ')).resolve()
            if launch.is_file():
                cover = config.parent/'cover.png'
                if not cover.is_file():
                    cover = config.parent/cfg.get('icon','icon.png')
                game = Game(cfg.get('label',config.parent.name),'PORTS',launch,config.parent,'',cover)
                self.add(game)
                self.by_launch[str(launch)] = game
        for group in self.groups.values():
            group.sort(key=lambda g:g.title.casefold())
        path = SD/'Roms/recentlist.json'
        lines = path.read_text(errors='replace').splitlines() if path.is_file() else []
        for line in lines:
            try:
                row=json.loads(line,strict=False)
                launch=str(Path(row['launch']).resolve())
                game=self.by_launch.get(launch)
                if not game and row.get('rompath','').startswith('/mnt/SDCARD/'):
                    game=self.by_rom.get(str(Path(row['rompath']).resolve()))
                    if game and Path(launch).is_file() and Path(launch).parent==game.cwd:
                        game=Game(row.get('label',game.title),game.system,Path(launch),game.cwd,game.rom,game.art)
                if game and all(g.key!=game.key for g in self.recent):
                    self.recent.append(game)
            except (KeyError,ValueError,OSError,TypeError):
                continue
        for key in reversed(read_json(APP/'recent.json',[])):
            if key in self.games:
                self.touch(self.games[key],False)
        self.favorites=[k for k in read_json(APP/'favorites.json',[]) if k in self.games]

    def all_games(self):
        # These StockOS port packages launch Java games.
        java_ports = {
            'ageofempiresiii', 'assassinscreed', 'castlevaniaariaofsorrow',
            'castlevaniaorderofshadows', 'diamondrush', 'iceage4-plus', 'princeofpersia',
        }
        console_and_ports = []
        java_by_title = {}
        def title_key(title):
            # Ignore common ROM region tags while preserving subtitles and editions.
            title = re.sub(r'\s*\((?:USA|Europe|Japan|World)(?:, (?:USA|Europe|Japan|World))*\)', '', title, flags=re.I)
            return ' '.join(re.findall(r'[^\W_]+', title.casefold()))

        for game in self.games.values():
            wrapper = game.system == 'PORTS' and game.cwd.name in java_ports
            if game.system == 'JAVA' or wrapper:
                key = title_key(game.title)
                if wrapper or key not in java_by_title:
                    java_by_title[key] = game
            else:
                console_and_ports.append(game)
        for game in console_and_ports:
            java_by_title.pop(title_key(game.title), None)
        order = lambda game: (game.title.casefold(), game.system)
        return sorted(console_and_ports, key=order) + sorted(java_by_title.values(), key=order)

    def add(self,game):
        self.games[game.key]=game
        self.groups.setdefault(game.system,[]).append(game)

    def save(self,name,values):
        target=APP/(name+'.json')
        tmp=target.with_suffix('.tmp')
        tmp.write_text(json.dumps(values,ensure_ascii=False))
        tmp.replace(target)

    def touch(self,game,persist=True):
        self.recent=[game]+[g for g in self.recent if g.key!=game.key][:49]
        if persist:
            self.save('recent',[g.key for g in self.recent])

    def toggle(self,game):
        if game.key in self.favorites:
            self.favorites.remove(game.key)
        else:
            self.favorites.append(game.key)
        self.save('favorites',self.favorites)

def installed_apps():
    skin = Path('/usr/trimui/res/skin')
    entries = [Game('Cài đặt Game Hub', 'PREFERENCES', APP, APP, '', APP/'icon.png'),
               Game('Cài đặt StockOS', 'SETTINGS', Path('/usr/trimui/bin/MainUI'),
                    skin, '', skin/'nav-icon-settings-f.png')]
    seen = set()
    for root in (SD/'Apps', Path('/mnt/UDISK/Apps'), Path('/mnt/exUDISK/Apps'), Path('/usr/trimui/apps')):
        for config in sorted(root.glob('*/config.json')):
            folder = config.parent
            cfg = read_json(config, {})
            if folder.resolve() == APP or not cfg.get('launch'):
                continue
            launch = (folder/cfg['launch']).resolve()
            if not launch.is_file():
                launch = (folder/cfg['launch'].replace(r'\ ', ' ')).resolve()
            if not launch.is_file() or launch in seen:
                continue
            seen.add(launch)
            icon = next((folder/cfg[k] for k in ('icon','icontop','iconsmall')
                         if cfg.get(k) and (folder/cfg[k]).is_file()), folder/'icon.png')
            entries.append(Game(cfg.get('label') or folder.name, 'APPS', launch, folder, '', icon))
    return entries[:2] + sorted(entries[2:], key=lambda a:a.title.casefold())


def open_stock_settings():
    # MainUI consumes its window stack when the stock runner regains control.
    path = Path('/tmp/state.json')
    state = read_json(path, {})
    windows = state.get('list', [])
    home = next((w.copy() for w in windows if w.get('type')==49), {'title':256,'type':49})
    tabs = next((w.copy() for w in windows if 'tabstate' in w), {'title':256,'type':0})
    items = tabs.get('tabstate')
    if not items:
        cfg = read_json(Path('/mnt/UDISK/system.json'), {})
        flags = ('favoritetab','recentplayedtab','retrogametab','portstab','appstab','netplaytab')
        count = 1 + sum(bool(cfg.get(k, 1)) for k in flags)
        if cfg.get('beststab') and (SD/'Best').is_dir():
            count += 1
        items = [{} for _ in range(count)]
    last = len(items)-1
    start = max(0,last-3)
    home.update(currpos=last,pagestart=start,pageend=last)
    tabs.update(tabidx=last,tabstartidx=start,tabstate=items)
    tmp = path.with_suffix('.gamehub.tmp')
    tmp.write_text(json.dumps({'list':([home] if read_json(Path('/mnt/UDISK/system.json'),{}).get('enablehome',1) else [])+[tabs]}))
    tmp.replace(path)
