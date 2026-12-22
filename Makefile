# SAMPire developer shortcuts.
#   make dev            editable install with test tools
#   make test           pytest
#   make check          pytest + the built-in selftest
#   make build          sdist + wheel, checked with twine
#   make site           build the GitHub Pages site into public/ (needs pandoc)
#   make packs          rebuild the bundled sound packs from their sources (needs network, see docs/SOUND_PACKS.md)
#   make docker         build the container image
#   make release-check  verify version, changelog and clean tree before releasing
#   make bump V=0.4.1   set the version in sampire/__init__.py and add a CHANGELOG stub

PYTHON ?= python3
VERSION := $(shell $(PYTHON) -c 'import re; print(re.search(r"__version__ = \"(.+?)\"", open("sampire/__init__.py").read()).group(1))')

.PHONY: dev install test selftest check demo build site packs docker release-check bump clean

dev install:
	$(PYTHON) -m pip install -e ".[dev]"

test:
	$(PYTHON) -m pytest -q

selftest:
	$(PYTHON) -m sampire --selftest

check: test selftest

demo:
	$(PYTHON) -m sampire --demo

build:
	$(PYTHON) -m build
	$(PYTHON) -m twine check dist/*

site:
	bash site/build.sh public
	@echo "Open public/index.html in a browser"

packs:
	$(PYTHON) scripts/build_packs.py

docker:
	docker build -t sampire:$(VERSION) -t sampire:latest .

release-check:
	@echo "version in code: $(VERSION)"
	@grep -q "^## $(VERSION)" CHANGELOG.md || (echo "CHANGELOG.md has no '## $(VERSION)' section" && exit 1)
	@git diff --quiet || (echo "working tree has uncommitted changes" && exit 1)
	@echo "OK. Next: gh release create v$(VERSION) --generate-notes"

bump:
	@test -n "$(V)" || (echo "usage: make bump V=0.4.1" && exit 1)
	@$(PYTHON) scripts/bump_version.py "$(V)"
	@echo "Now edit CHANGELOG.md, commit, then: make release-check"

clean:
	rm -rf build dist *.egg-info .pytest_cache public
