#!/usr/bin/env bash
# One-time cleanup for SAMPire 0.4.1. Run from the repository root AFTER unzipping the overlay.
# Removes things that were committed by mistake. Safe to re-run (missing paths are skipped).
set -u
cd "$(git rev-parse --show-toplevel)" || exit 1
rm_path() { git rm -r -q --ignore-unmatch -- "$@"; }

# 1. A complete second copy of the project that sits inside the package folder
rm_path sampire/sampire sampire/.github sampire/assets sampire/docs sampire/site sampire/tests sampire/scripts sampire/__pycache__
for f in .gitignore CHANGELOG.md CONTRIBUTING.md Dockerfile LICENSE MANIFEST.in Makefile README.md RELEASING.md \
         mkdocs.yml pyproject.toml setup.cfg setup.py; do rm_path "sampire/$f"; done

# 2. Build outputs and stray files at the top
rm_path SAMPire.zip sampire_demo_render.wav mkdocs.yml

# 3. Placeholders left by the web uploader (it cannot upload empty folders)
rm_path docs/placeholder.txt scripts/placeholder.txt tests/placeholder.txt site/yep \
        sampire/samples/machines/yep sampire/samples/packs/yep sampire/samples/packs/drum-machines/yep sampire/samples/packs/kenney/yep

# 4. A copy of samples/README.md that landed in packs/, and 93 flat duplicates of Kenney sounds
rm_path sampire/samples/packs/README.md
for f in sampire/samples/packs/kenney/*.ogg; do [ -e "$f" ] && rm_path "$f"; done

# 5. Leftovers that git does not track but are in the way
rm -rf sampire/sampire sampire/.github sampire/assets sampire/docs sampire/site sampire/tests sampire/scripts
find . -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null

echo
echo "Tracked files now: $(git ls-files | wc -l)"
echo "Nested copy left:  $(git ls-files sampire/sampire | wc -l) (should be 0)"
echo "Next: git add -A && git commit -m 'SAMPire 0.4.1' && git push"
