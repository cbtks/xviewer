.PHONY: run test check install uninstall

# paramiko / markdown-it-py を入れた Python を使う (既定は PATH 上の python3)
PYTHON ?= python3
PREFIX ?= $(HOME)/.local
APPDIR = $(PREFIX)/share/xviewer
DESKTOPDIR = $(PREFIX)/share/applications
ICONDIR = $(PREFIX)/share/icons/hicolor
ICON_SIZES = 16 32 48 64 128 256
PYABS := $(shell command -v $(PYTHON))

run:
	$(PYTHON) -m xviewer

test:
	$(PYTHON) -m pytest -q

check:
	$(PYTHON) -m compileall -q xviewer tests

# sudo 不要。PREFIX (既定 ~/.local) の下へ導入する。
# .desktop ファイルとアイコンも入れ、ドック (お気に入り) にピン止めできるようにする。
install:
	install -d "$(APPDIR)/xviewer/icons" "$(PREFIX)/bin" "$(DESKTOPDIR)"
	install -m 644 xviewer/*.py "$(APPDIR)/xviewer/"
	install -m 644 xviewer/icons/*.png xviewer/icons/*.svg "$(APPDIR)/xviewer/icons/"
	printf '%s\n' '#!/bin/sh' \
	  'PYTHONPATH="$(APPDIR)$${PYTHONPATH:+:$$PYTHONPATH}" exec $(PYABS) -m xviewer "$$@"' \
	  > "$(PREFIX)/bin/xviewer"
	chmod 755 "$(PREFIX)/bin/xviewer"
	for s in $(ICON_SIZES); do \
	  install -D -m 644 xviewer/icons/xviewer-$$s.png "$(ICONDIR)/$${s}x$${s}/apps/xviewer.png"; \
	done
	install -D -m 644 xviewer/icons/xviewer.svg "$(ICONDIR)/scalable/apps/xviewer.svg"
	printf '%s\n' '[Desktop Entry]' 'Type=Application' 'Name=xviewer' \
	  'Comment=ローカル / SSH / git リポジトリのファイルビューア' \
	  'Exec=$(abspath $(PREFIX))/bin/xviewer' 'Icon=xviewer' 'Terminal=false' \
	  'Categories=Utility;FileTools;' 'StartupWMClass=Xviewer' \
	  > "$(DESKTOPDIR)/xviewer.desktop"
	-update-desktop-database "$(DESKTOPDIR)" 2>/dev/null

uninstall:
	rm -f "$(PREFIX)/bin/xviewer" "$(DESKTOPDIR)/xviewer.desktop"
	for s in $(ICON_SIZES); do rm -f "$(ICONDIR)/$${s}x$${s}/apps/xviewer.png"; done
	rm -f "$(ICONDIR)/scalable/apps/xviewer.svg"
	rm -f "$(APPDIR)"/xviewer/icons/xviewer-*.png "$(APPDIR)/xviewer/icons/xviewer.svg"
	find "$(APPDIR)/xviewer" -depth \( -name '*.py' -o -name '*.pyc' -o -name '__pycache__' \) -delete 2>/dev/null || true
	-rmdir "$(APPDIR)/xviewer/icons" "$(APPDIR)/xviewer" "$(APPDIR)"
	-update-desktop-database "$(DESKTOPDIR)" 2>/dev/null
