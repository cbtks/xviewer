.PHONY: run test check install uninstall

# paramiko / markdown-it-py を入れた Python を使う (既定は PATH 上の python3)
PYTHON ?= python3
PREFIX ?= $(HOME)/.local
APPDIR = $(PREFIX)/share/xviewer
PYABS := $(shell command -v $(PYTHON))

run:
	$(PYTHON) -m xviewer

test:
	$(PYTHON) -m pytest -q

check:
	$(PYTHON) -m compileall -q xviewer tests

# sudo 不要。PREFIX (既定 ~/.local) の下へ導入する。
install:
	install -d "$(APPDIR)/xviewer" "$(PREFIX)/bin"
	install -m 644 xviewer/*.py "$(APPDIR)/xviewer/"
	printf '%s\n' '#!/bin/sh' \
	  'PYTHONPATH="$(APPDIR)$${PYTHONPATH:+:$$PYTHONPATH}" exec $(PYABS) -m xviewer "$$@"' \
	  > "$(PREFIX)/bin/xviewer"
	chmod 755 "$(PREFIX)/bin/xviewer"

uninstall:
	rm -f "$(PREFIX)/bin/xviewer"
	find "$(APPDIR)/xviewer" -depth \( -name '*.py' -o -name '*.pyc' -o -name '__pycache__' \) -delete 2>/dev/null || true
	-rmdir "$(APPDIR)/xviewer" "$(APPDIR)"
