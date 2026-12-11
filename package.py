"""Build the source and SD card archives with Python 3."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
VERSION = "1.2.0"
APP_FILES = (
    "config.json", "launch.sh", "hub.py", "library.py", "display.py", "stock.py",
    "stock.example.json",
    "icon.png", "cpu-performance.png", "stars.png", "status-icons.png",
    "scrim.png", "Roboto.ttf", "WorkSans-Regular.ttf", "licenses/WorkSans-OFL.txt", "Spectral-Medium.ttf", "licenses/Spectral-OFL.txt", "LICENSE", "licenses/Roboto-Apache-2.0.txt",
    "README.md",
)
AUTOSTART = "gamehub-autostart.sh"


def archive(kind, entries):
    path = DIST / f"GameHub-{VERSION}-{kind}.zip"
    with ZipFile(path, "w") as output:
        for source, destination in sorted(entries):
            entry = ZipInfo(destination, (2026, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = (0o100755 if source.endswith(".sh") else 0o100644) << 16
            output.writestr(entry, (ROOT / source).read_bytes(), ZIP_DEFLATED)
    return path


def main():
    DIST.mkdir(exist_ok=True)
    source = archive("source", [(name, "GameHub/" + name)
                               for name in (*APP_FILES, AUTOSTART, "package.py", "icon.svg")])
    sd = archive("StockOS", [(name, "Apps/GameHub/" + name) for name in APP_FILES]
                 + [(AUTOSTART, "Optional/" + AUTOSTART)])
    (DIST / "SHA256SUMS.txt").write_text("".join(
        f"{sha256(path.read_bytes()).hexdigest()}  {path.name}\n" for path in (sd, source)))


if __name__ == "__main__":
    main()
