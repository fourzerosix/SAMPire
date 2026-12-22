#!/usr/bin/env bash
# Builds the GitHub Pages site into the directory given as $1 (default: public).
# Needs pandoc and python3 (Pillow is optional: with it the gallery uses small thumbnails).
# Used by .github/workflows/static.yml; also runnable locally: make site
set -euo pipefail
OUT="${1:-public}"
cd "$(dirname "$0")/.."

rm -rf "$OUT"
mkdir -p "$OUT/assets/images" "$OUT/assets/thumbs"
cp site/style.css site/app.js "$OUT/"
shopt -s nullglob
for f in assets/images/*.png assets/images/*.jpg; do cp "$f" "$OUT/assets/images/"; done

# landing page: version, stats, gallery, themes, machines and packs are all read from the repository
python3 - "$OUT" <<'PY'
import importlib.util, json, os, re, sys, glob, html
out = sys.argv[1]
version = re.search(r'__version__ = "(.+?)"', open("sampire/__init__.py", encoding="utf-8").read()).group(1)

spec = importlib.util.spec_from_file_location("themes", "sampire/ui/themes.py")
th = importlib.util.module_from_spec(spec); spec.loader.exec_module(th)
themes = {n: {"a": [list(c) for c in t["a"]], "accent": list(t["accent"]), "bg": list(t["bg"]),
              **({"border": list(t["border"])} if "border" in t else {}), **({"text": list(t["text"])} if "text" in t else {}),
              **({"title": list(t["title"])} if "title" in t else {})} for n, t in th.THEMES.items()}

root = "sampire/samples"
items, packs = [], []
def load(p):
    try: return json.load(open(p, encoding="utf-8"))
    except Exception: return None
base = load(f"{root}/manifest.json") or []
items += base
for pj in sorted(glob.glob(f"{root}/packs/*/pack.json")) + glob.glob(f"{root}/machines/pack.json"):
    d = load(pj)
    if d:
        items += d.get("items", []); packs.append(d)
machines = {}
for it in items:
    if it.get("kind") == "machine": machines.setdefault(it.get("machine", "?"), []).append(it)
checks = len(re.findall(r'^    \("[^"]+", t_\w+\),', open("sampire/selftest.py", encoding="utf-8").read(), re.M)) or 31

def card(p):
    return ('<div class="card"><h3>%s</h3><p>%d sounds. %s License: %s.</p></div>'
            % (html.escape(p.get("title", p.get("id", "pack"))), len(p.get("items", [])), html.escape(p.get("about", ""))[:170], html.escape(p.get("license", "see source"))))
mlist = "".join('<div class="mach"><b>%s</b><span>%d sounds</span></div>' % (html.escape(m), len(v)) for m, v in sorted(machines.items()))

# gallery: thumbnails when Pillow is around
try:
    from PIL import Image
except Exception:
    Image = None
def kind(name):
    if name.startswith(("screenshot-", "sampire_screenshot")): return "shot"
    if re.match(r"\d\d_", name) or name.startswith("sampire-logo"): return "brand"
    return "scene"
cards = []
for f in sorted(glob.glob("assets/images/*.png") + glob.glob("assets/images/*.jpg")):
    b = os.path.basename(f); stem = os.path.splitext(b)[0]
    if b.startswith("sampire_screenshot"): continue      # duplicates of screenshot-*.png
    thumb = f"assets/images/{b}"
    if Image:
        try:
            im = Image.open(f).convert("RGB"); im.thumbnail((640, 640)); thumb = f"assets/thumbs/{stem}.jpg"
            im.save(os.path.join(out, thumb), quality=82, optimize=True)
        except Exception: thumb = f"assets/images/{b}"
    alt = html.escape(re.sub(r"^\d+_", "", stem).replace("_", " ").replace("-", " "))
    cards.append('<a href="assets/images/%s" data-c="%s"><img loading="lazy" src="%s" alt="%s"></a>' % (b, kind(b), thumb, alt))

s = open("site/index.html", encoding="utf-8").read()
s = s.replace("@NAV@", open("site/nav.html", encoding="utf-8").read())
for k, v in {"@VERSION@": version, "@SOUNDS@": str(len(items)), "@MACHINES@": str(len(machines)), "@THEMECOUNT@": str(len(themes)), "@CHECKS@": str(checks),
             "@GALLERY@": "\n".join(cards), "@MACHINELIST@": mlist, "@PACKLIST@": "".join(card(p) for p in packs),
             "@THEMES@": json.dumps(themes, separators=(",", ":"))}.items():
    s = s.replace(k, v)
open(f"{out}/index.html", "w", encoding="utf-8").write(s)
open(f"{out}/.version", "w").write(version)
print("landing page: %d sounds, %d machines, %d themes, %d images" % (len(items), len(machines), len(themes), len(cards)))
PY
VERSION="$(cat "$OUT/.version")"; rm -f "$OUT/.version"

page() {   # page SRC DEST TITLE [toc]
  pandoc "$1" -f gfm -s --toc --toc-depth=2 --metadata title="$3" --metadata lang=en -c style.css -B site/nav.html \
    -V document-css=false -o "$OUT/$2"
  sed -i 's/<body>/<body class="doc">/' "$OUT/$2"
}
page README.md docs.html "SAMPire documentation"
page CHANGELOG.md changelog.html "SAMPire changelog"
for f in docs/*.md; do
  b="$(basename "$f" .md)"
  case "$b" in
    KEYS_AND_COMMANDS) d=keys ;;
    *) d="$(echo "$b" | tr 'A-Z_' 'a-z-')" ;;
  esac
  page "$f" "$d.html" "SAMPire: $(echo "$b" | tr '_' ' ' | sed 's/.*/\L&/; s/^./\U&/')"
done
[ -f RELEASING.md ] && page RELEASING.md releasing.html "Releasing SAMPire"

cp LICENSE "$OUT/LICENSE.txt"
touch "$OUT/.nojekyll"
echo "Built site for SAMPire ${VERSION} in ${OUT}/"
