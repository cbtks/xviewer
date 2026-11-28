"""設定ファイル (リソース一覧・リソースごとの最後の位置・各種オプション) の読み書き。

保存先:
  - 環境変数 XVIEWER_DIR があればその下 (テスト用)
  - Windows: %APPDATA%\\xviewer\\config.json
  - それ以外: $XDG_CONFIG_HOME/xviewer/config.json (既定 ~/.config)
キャッシュ (git の bare clone、取り寄せたファイル、変換した HTML):
  - XVIEWER_DIR/cache
  - Windows: %LOCALAPPDATA%\\xviewer\\cache
  - それ以外: $XDG_CACHE_HOME/xviewer (既定 ~/.cache)
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .appearance import normalize_appearance

RESOURCE_TYPES = ("local", "ssh", "git")

# Markdown 内の HTML の扱い: text (文字として表示) / safe (CSP で守って描画) / raw (そのまま描画)
MARKDOWN_HTML_MODES = ("text", "safe", "raw")
DEFAULT_MARKDOWN_HTML = "safe"


def normalize_markdown_html(value) -> str:
    """正しい値の str はそのまま、それ以外 (None、bool、不明な文字列) は safe にする。"""
    if isinstance(value, str) and value in MARKDOWN_HTML_MODES:
        return value
    return DEFAULT_MARKDOWN_HTML


def config_dir() -> Path:
    base = os.environ.get("XVIEWER_DIR")
    if base:
        return Path(base)
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "xviewer"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "xviewer"


def cache_dir() -> Path:
    base = os.environ.get("XVIEWER_DIR")
    if base:
        return Path(base) / "cache"
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "xviewer" / "cache"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "xviewer"


def data_dir() -> Path:
    """利用者が置くデータ (mermaid.min.js など) の場所。cache_dir() と違い、消えてよいものではない。"""
    base = os.environ.get("XVIEWER_DIR")
    if base:
        return Path(base) / "data"
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "xviewer"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "xviewer"


@dataclass
class Resource:
    """参照対象 1 件。type により使う項目が異なる。

    local: path (ローカルのディレクトリ)
    ssh:   host (ssh の接続先。user@host や ~/.ssh/config の別名)、port (空なら既定)、path (リモートのディレクトリ)
    git:   url (https / ssh の URL)
    """

    type: str
    name: str = ""
    path: str = ""
    host: str = ""
    port: str = ""
    url: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def display_name(self) -> str:
        if self.name:
            return self.name
        if self.type == "local":
            return self.path
        if self.type == "ssh":
            return f"{self.host}:{self.path or '~'}"
        return self.url

    @classmethod
    def from_dict(cls, d: dict) -> "Resource":
        known = {k: str(d[k]) for k in ("type", "name", "path", "host", "port", "url", "id") if k in d and d[k] is not None}
        if known.get("type") not in RESOURCE_TYPES:
            raise ValueError(f"不明なリソース種別: {known.get('type')!r}")
        return cls(**known)


@dataclass
class Location:
    """リソースごとに記憶する最後の位置。path はリソースのルートからの相対パス ("/" 区切り、ルートは "")。"""

    path: str = ""
    branch: str = ""


class Config:
    def __init__(self, path: Path | None = None):
        self.path = path or (config_dir() / "config.json")
        self.resources: list[Resource] = []
        self.locations: dict[str, Location] = {}
        self.show_hidden = False
        # Markdown を開くとき行番号を付けるか。
        self.markdown_line_numbers = True
        # Markdown 内の HTML の扱い: text / safe / raw
        self.markdown_html = DEFAULT_MARKDOWN_HTML
        # テキストファイルを渡すコマンド。{file} があればそこへ、無ければ末尾にファイルを付ける。
        self.memo_command = "memo"
        self.geometry = ""
        self.sash = 0
        # 外観: system (OS に合わせる) / light / dark
        self.appearance = "system"

    # ---- 読み書き ----
    def load(self) -> "Config":
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return self
        except (OSError, ValueError) as e:
            print(f"xviewer: 設定ファイルを読めません ({self.path}): {e}", file=sys.stderr)
            return self
        for d in data.get("resources", []):
            try:
                self.resources.append(Resource.from_dict(d))
            except (TypeError, ValueError) as e:
                print(f"xviewer: リソース定義を無視します: {e}", file=sys.stderr)
        for rid, loc in (data.get("locations") or {}).items():
            if isinstance(loc, dict):
                self.locations[rid] = Location(path=str(loc.get("path", "")), branch=str(loc.get("branch", "")))
        self.show_hidden = bool(data.get("show_hidden", False))
        ln = data.get("markdown_line_numbers")
        self.markdown_line_numbers = ln if isinstance(ln, bool) else True
        self.markdown_html = normalize_markdown_html(data.get("markdown_html"))
        self.memo_command = str(data.get("memo_command") or "memo")
        self.geometry = str(data.get("geometry") or "")
        self.appearance = normalize_appearance(data.get("appearance"))
        try:
            self.sash = int(data.get("sash") or 0)
        except (TypeError, ValueError):
            self.sash = 0
        return self

    def save(self) -> None:
        ids = {r.id for r in self.resources}
        data = {
            "resources": [asdict(r) for r in self.resources],
            "locations": {k: asdict(v) for k, v in self.locations.items() if k in ids},
            "show_hidden": self.show_hidden,
            "markdown_line_numbers": self.markdown_line_numbers,
            "markdown_html": self.markdown_html,
            "memo_command": self.memo_command,
            "geometry": self.geometry,
            "sash": self.sash,
            "appearance": self.appearance,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # 書きかけで壊れないよう一時ファイルへ書いてから置き換える
        fd, tmp = tempfile.mkstemp(prefix=".config-", suffix=".json", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                f.write("\n")
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    # ---- リソース操作 ----
    def get(self, rid: str) -> Resource | None:
        return next((r for r in self.resources if r.id == rid), None)

    def add(self, res: Resource) -> None:
        self.resources.append(res)

    def replace(self, res: Resource) -> None:
        for i, r in enumerate(self.resources):
            if r.id == res.id:
                self.resources[i] = res
                return
        self.resources.append(res)

    def remove(self, rid: str) -> None:
        self.resources = [r for r in self.resources if r.id != rid]
        self.locations.pop(rid, None)

    def move(self, rid: str, delta: int) -> None:
        idx = next((i for i, r in enumerate(self.resources) if r.id == rid), None)
        if idx is None:
            return
        j = max(0, min(len(self.resources) - 1, idx + delta))
        self.resources.insert(j, self.resources.pop(idx))

    def location(self, rid: str) -> Location:
        return self.locations.setdefault(rid, Location())
