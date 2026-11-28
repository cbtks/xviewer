"""外観 (system / light / dark) の判定と配色。画面の部品 (GUI ライブラリ) には依存しない。

配色の値は memo (tkui/theme.py) と揃えている。キーの用途:
  bg / fg                  本文 (ツリー、一覧、プレビューなど) の背景・文字
  sel_bg                   選択行の背景
  cursor                   入力欄のカーソル、フォーカスの枠
  bar_bg / bar_fg          ツールバー、ステータス、ダイアログなどの地・文字
  tab_bg                   ボタンなどの地
  trough / scroll / scroll_active  スクロールバーの溝・つまみ・つまみ (マウスが乗ったとき)
  border                   枠線
  entry_bg                 入力欄の背景
  close_fg / close_hot_fg / close_hot_bg  ボタンの乗った・押したときの文字色と背景
  hint_fg                  補足の文字 (xviewer 独自)
  error_fg                 エラーの文字 (xviewer 独自)
"""

from __future__ import annotations

import os
import subprocess
import sys

from . import proc

APPEARANCES = ("system", "light", "dark")
APPEARANCE_LABELS = {"system": "システムに合わせる", "light": "ライト", "dark": "ダーク"}

LIGHT = {
    "bg": "#ffffff", "fg": "#1e1e1e", "sel_bg": "#b5d5ff", "cursor": "#000000",
    "bar_bg": "#f0f0f0", "bar_fg": "#1e1e1e",
    "tab_bg": "#e4e4e4",
    "trough": "#f0f0f0", "scroll": "#c2c2c2", "scroll_active": "#a0a0a0",
    "border": "#c8c8c8", "entry_bg": "#ffffff",
    "close_fg": "#8a8a8a", "close_hot_fg": "#1e1e1e", "close_hot_bg": "#d0d0d0",
    "hint_fg": "#6e6e6e", "error_fg": "#b00020",
}
DARK = {
    "bg": "#1e1e1e", "fg": "#dddddd", "sel_bg": "#264f78", "cursor": "#ffffff",
    "bar_bg": "#2b2b2b", "bar_fg": "#d4d4d4",
    "tab_bg": "#2b2b2b",
    "trough": "#252526", "scroll": "#4d4d4d", "scroll_active": "#6b6b6b",
    "border": "#3c3c3c", "entry_bg": "#3c3c3c",
    "close_fg": "#808080", "close_hot_fg": "#ffffff", "close_hot_bg": "#4a4a4a",
    "hint_fg": "#9a9a9a", "error_fg": "#ff7b72",
}


def normalize_appearance(value) -> str:
    """設定値を APPEARANCES のいずれかにする。不正な値は "system"。"""
    if isinstance(value, str) and value in APPEARANCES:
        return value
    return "system"


def _gsettings(key: str) -> str | None:
    """gsettings で org.gnome.desktop.interface の key を読む。取れなければ None。"""
    try:
        p = subprocess.run(
            ["gsettings", "get", "org.gnome.desktop.interface", key],
            capture_output=True, text=True, timeout=2, **proc.popen_kwargs(),
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if p.returncode != 0:
        return None
    return p.stdout.strip().strip("'").strip()


def system_prefers_dark() -> bool | None:
    """システムが暗い配色なら True、明るければ False。判定できなければ None。例外は出さない。"""
    try:
        if sys.platform == "win32":
            import winreg  # テストで差し替えられるよう関数内で import する

            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            )
            try:
                value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            finally:
                winreg.CloseKey(key)
            return not value
        theme = os.environ.get("GTK_THEME")
        if theme:
            return theme.endswith(":dark") or "-dark" in theme
        scheme = _gsettings("color-scheme")
        if scheme == "prefer-dark":
            return True
        if scheme == "prefer-light":
            return False
        gtk_theme = _gsettings("gtk-theme")
        if gtk_theme:
            return "dark" in gtk_theme.lower()
        return None
    except Exception:
        return None


def resolve_dark(appearance: str, system_dark) -> bool:
    """外観 (正規化済み) と、システムが暗いか (True / False / None) から、暗くするかを決める。"""
    if appearance == "dark":
        return True
    if appearance == "light":
        return False
    return bool(system_dark)  # system: 判定できない (None) ときは明るい


def palette(dark: bool) -> dict:
    return DARK if dark else LIGHT
