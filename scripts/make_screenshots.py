"""Render screenshots of the real SAMPire interface for the README (needs: pip install pyte pillow).

Runs `python -m sampire` in a pseudo-terminal, sends keys, and paints the terminal's cell grid (colors, braille and all) to PNG.
Usage: python scripts/make_screenshots.py [OUTDIR]    (default: assets/images)"""
import os, sys, time, pty, select, struct, fcntl, termios
import pyte
from PIL import Image, ImageDraw, ImageFont
FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 14)
BOLD = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 14)
CW, CH = 8, 17
NAMED = {"black":(0,0,0),"red":(205,0,0),"green":(0,205,0),"brown":(205,205,0),"blue":(0,0,238),"magenta":(205,0,205),"cyan":(0,205,205),"white":(229,229,229)}
def col(c, default):
    if c == "default": return default
    if c in NAMED: return NAMED[c]
    try: return (int(c[0:2],16), int(c[2:4],16), int(c[4:6],16))
    except Exception: return default
def render(screen, path, cols, rows):
    img = Image.new("RGB", (cols*CW, rows*CH), (8,8,10))
    d = ImageDraw.Draw(img)
    for y in range(rows):
        row = screen.buffer[y]
        for x in range(cols):
            c = row[x]
            fg = col(c.fg, (225,225,225)); bg = col(c.bg, (8,8,10))
            if c.reverse: fg, bg = bg, fg
            if bg != (8,8,10): d.rectangle([x*CW, y*CH, x*CW+CW-1, y*CH+CH-1], fill=bg)
            ch = c.data
            if ch and "\u2800" <= ch <= "\u28ff":
                bits = ord(ch) - 0x2800
                pos = [(0,0,0x01),(0,1,0x02),(0,2,0x04),(1,0,0x08),(1,1,0x10),(1,2,0x20),(0,3,0x40),(1,3,0x80)]
                for dx, dy, m in pos:
                    if bits & m:
                        px, py = x*CW + 1 + dx*4, y*CH + 2 + dy*4
                        d.rectangle([px, py, px+2, py+2], fill=fg)
            elif ch and ch != " ":
                d.text((x*CW, y*CH), ch, font=BOLD if c.bold else FONT, fill=fg)
    img.save(path)
def session(steps, args, cols=200, rows=52, theme_env=None, shots_dir="/tmp/shots", pre=()):
    os.makedirs(shots_dir, exist_ok=True)
    pid, fd = pty.fork()
    if pid == 0:
        os.environ.update(TERM="xterm-256color", LANG="C.UTF-8", PYTHONPATH=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), SAMPIRE_LIBRARY="/tmp/sampire_shots_lib.db", XDG_CACHE_HOME="/tmp/sampire_shots_cache", XDG_CONFIG_HOME="/tmp/sampire_shots_cfg")
        os.execvp(sys.executable, [sys.executable, "-m", "sampire", *args])
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
    screen = pyte.Screen(cols, rows); stream = pyte.ByteStream(screen)
    def pump(t):
        end = time.time()+t
        while time.time() < end:
            r,_,_ = select.select([fd],[],[],0.05)
            if r:
                try: dd = os.read(fd, 65536)
                except OSError: return
                if not dd: return
                stream.feed(dd)
    pump(8.0)     # cold start: imports and the demo load take several seconds
    for k in pre:
        os.write(fd, k if isinstance(k, bytes) else k.encode())
        pump(0.5)
    for label, keys, wait in steps:
        if keys: os.write(fd, keys if isinstance(keys, bytes) else keys.encode())
        pump(wait)
        render(screen, "%s/%s.png" % (shots_dir, label), cols, rows)
    os.write(fd, b"\x03"); pump(1.0)
    for _ in range(30):
        try: r,_ = os.waitpid(pid, os.WNOHANG)
        except ChildProcessError: break
        if r: break
        time.sleep(0.1)
    else: os.kill(pid, 9)
if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "images")
    base = ["--no-output", "--no-midi"]
    demo = base + ["--demo", "funk-break-102"]
    session([("screenshot-perform", b"", 2.5)], demo, shots_dir=out, pre=[":insert add delay\r", ":eq 2 1200 6\r", ":eq 4 9000 -4\r", b" "])
    session([("screenshot-mixer", "", 2.0)], demo, shots_dir=out, pre=[
        b" ", ":padbus 2\r", ":fx bus1 add compressor threshold_db=-24\r", ":fx bus2 add chorus\r", ":fx bus2 sidechain 1\r", ":fx master add eq high_db=-2\r",
        ":view mix\r", b"\x1b[C" * 5, b"\x1b[A" * 3, b"\x1b[C" * 4, b"\x1b[B" * 6, b"\x1b[C" * 3, b"\x1b[B" * 8, b"m"])
    session([("screenshot-tweak", "", 2.0)], demo, shots_dir=out, pre=[":insert add reverb\r", ":eq 2 1200 6\r", ":view tweak\r", b"\x1b[C" * 2, b"\x1b[A" * 6, b"\x1b[C" * 3, b"\x1b[B" * 4, b" "])
    session([("screenshot-sequence", "", 1.5)], demo, shots_dir=out, pre=[b" ", ":view seq\r", b"\x1b[B" * 6, b"\x1b[C" * 3])
    session([("screenshot-edit", "", 1.5)], base + ["--demo", "bach-prelude-c"], shots_dir=out, pre=[b" ", ":view edit\r", b"\x1b[C" * 20])
    session([("screenshot-create", "", 1.5)], base + ["--demo", "lofi-keys-78"], shots_dir=out, pre=[b" ", ":view create\r", ":prompt chop into 16 pieces, reverse a few, make it lo-fi\r"])
    session([("screenshot-library", "", 1.5)], demo, shots_dir=out, pre=[b" ", ":view browse\r", b"\x1b[B" * 11])
    session([("screenshot-menu", "", 1.2)], base + ["--demo", "boombap-90"], shots_dir=out, pre=[b" ", b"\x1b", b"\x1b[B" * 6, b"\r"])
    session([("screenshot-browser", "", 1.2)], demo, shots_dir=out, pre=[":open %s\r" % os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sampire", "samples", "loops"), b"\x1b[B" * 2])
    session([("screenshot-machine", "", 2.0)], demo, shots_dir=out, pre=[":machine sp1200\r", b" "])
    themes = ["sampire", "nord", "gruvbox", "tokyonight", "dracula", "sp404"]
    from PIL import Image
    tiles = []
    for t in themes:
        session([("theme-" + t, "", 1.2)], demo, shots_dir=out, pre=[b" ", ":theme %s\r" % t])
        tiles.append(Image.open(os.path.join(out, "theme-%s.png" % t)))
    w, h = tiles[0].size
    sheet = Image.new("RGB", (w * 2 // 2 * 1, h * 3 // 2 * 1), (0, 0, 0))
    tw, th = w // 2, h // 2
    sheet = Image.new("RGB", (tw * 2, th * 3), (0, 0, 0))
    for i, im in enumerate(tiles):
        sheet.paste(im.resize((tw, th), Image.LANCZOS), ((i % 2) * tw, (i // 2) * th))
    sheet.save(os.path.join(out, "screenshot-themes.png"), optimize=True)
    for t in themes:
        os.remove(os.path.join(out, "theme-%s.png" % t))
    print("screenshots written to", out)
