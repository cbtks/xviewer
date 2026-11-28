"""外観 (appearance.py) の判定と配色。tkinter は使わない。"""

import re
import subprocess
import sys
import types

import pytest

from xviewer import appearance
from xviewer.appearance import DARK, LIGHT, normalize_appearance, resolve_dark, system_prefers_dark


@pytest.fixture(autouse=True)
def no_gtk_theme(monkeypatch):
    """環境の GTK_THEME に結果が左右されないようにする。"""
    monkeypatch.delenv("GTK_THEME", raising=False)


def fake_gsettings(monkeypatch, values, calls=None):
    """gsettings get の結果をキーごとに差し替える。values に無いキーは失敗 (returncode 1)。"""

    def run(cmd, **kw):
        if calls is not None:
            calls.append(cmd)
        key = cmd[-1]
        if key in values:
            return subprocess.CompletedProcess(cmd, 0, stdout=f"'{values[key]}'\n", stderr="")
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="err")

    monkeypatch.setattr(appearance.subprocess, "run", run)


def test_normalize_appearance():
    for v in ("system", "light", "dark"):
        assert normalize_appearance(v) == v
    for v in ("blue", None, 1, ""):
        assert normalize_appearance(v) == "system"


def test_color_scheme(monkeypatch):
    fake_gsettings(monkeypatch, {"color-scheme": "prefer-dark"})
    assert system_prefers_dark() is True
    fake_gsettings(monkeypatch, {"color-scheme": "prefer-light"})
    assert system_prefers_dark() is False


def test_gtk_theme_fallback(monkeypatch):
    fake_gsettings(monkeypatch, {"color-scheme": "default", "gtk-theme": "Yaru-dark"})
    assert system_prefers_dark() is True
    fake_gsettings(monkeypatch, {"color-scheme": "default", "gtk-theme": "Yaru"})
    assert system_prefers_dark() is False


def test_gsettings_missing_or_timeout(monkeypatch):
    def missing(cmd, **kw):
        raise FileNotFoundError("gsettings")

    def timeout(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, 2)

    monkeypatch.setattr(appearance.subprocess, "run", missing)
    assert system_prefers_dark() is None
    monkeypatch.setattr(appearance.subprocess, "run", timeout)
    assert system_prefers_dark() is None


def test_gtk_theme_env_skips_gsettings(monkeypatch):
    calls = []
    fake_gsettings(monkeypatch, {"color-scheme": "prefer-light"}, calls)
    monkeypatch.setenv("GTK_THEME", "Adwaita:dark")
    assert system_prefers_dark() is True
    assert calls == []


def _fake_winreg(monkeypatch, value=None, no_key=False):
    m = types.ModuleType("winreg")
    m.HKEY_CURRENT_USER = 1

    def open_key(root, path):
        if no_key:
            raise OSError("キーが無い")
        return object()

    m.OpenKey = open_key
    m.QueryValueEx = lambda key, name: (value, 4)
    m.CloseKey = lambda key: None
    monkeypatch.setitem(sys.modules, "winreg", m)
    monkeypatch.setattr(sys, "platform", "win32")


def test_windows_registry(monkeypatch):
    _fake_winreg(monkeypatch, value=0)
    assert system_prefers_dark() is True
    _fake_winreg(monkeypatch, value=1)
    assert system_prefers_dark() is False
    _fake_winreg(monkeypatch, no_key=True)
    assert system_prefers_dark() is None


def test_resolve_dark():
    assert resolve_dark("dark", False) is True
    assert resolve_dark("light", True) is False
    assert resolve_dark("system", None) is False
    assert resolve_dark("system", True) is True


def test_palettes_shape():
    assert LIGHT.keys() == DARK.keys()
    for pal in (LIGHT, DARK):
        for k, v in pal.items():
            assert re.fullmatch(r"#[0-9a-f]{6}", v), (k, v)


def test_palette_matches_memo():
    """memo (tkui/theme.py) と揃えた値。"""
    assert DARK["bar_bg"] == "#2b2b2b"
    assert DARK["sel_bg"] == "#264f78"
    assert LIGHT["bar_bg"] == "#f0f0f0"
