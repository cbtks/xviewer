"""リソースの中身 (フォルダ・ファイル) を取り出す処理。

どの種別も「ルートからの相対パス ("/" 区切り、ルートは "")」で扱う。
  list_dir(rel) -> list[Entry]   フォルダの中身
  fetch(rel)    -> Path          ファイルを読めるローカルのパス (リモートならキャッシュへ取り寄せる)
  local_dir(rel)-> Path | None   実体がローカルにあるならそのフォルダ (Markdown の相対リンク解決用)

GUI からは別スレッドで呼ばれる。時間のかかる処理 (ssh / git) はここで同期的に実行する。
"""

from __future__ import annotations

import hashlib
import os
import posixpath
import shlex
import sys
from dataclasses import dataclass
from pathlib import Path

from . import gitrepo
from .config import Resource, cache_dir
from .proc import BackendError, run

__all__ = ["BackendError", "Entry", "LocalView", "SSHView", "GitView", "make_view", "join", "check_rel"]


@dataclass(frozen=True)
class Entry:
    name: str
    is_dir: bool
    # git のサブモジュールなど、開けない項目
    special: bool = False


def sort_entries(entries: list[Entry]) -> list[Entry]:
    return sorted(entries, key=lambda e: (not e.is_dir, e.name.lower(), e.name))


def join(rel: str, name: str) -> str:
    return f"{rel}/{name}" if rel else name


def check_rel(rel: str) -> str:
    """相対パスを検査して正規化する。ルートの外を指すものは拒否する。
    区切りは "/" だけ。"\\" は Linux / SSH / git ではファイル名に使える文字なので変換しない。"""
    rel = rel.strip("/")
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise BackendError(f"不正なパスです: {rel}")
    return "/".join(parts)


def _store(dest: Path, data: bytes) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    tmp.write_bytes(data)
    os.replace(tmp, dest)
    return dest


def _files_dir(*keys: str) -> Path:
    h = hashlib.sha1("\0".join(keys).encode("utf-8")).hexdigest()[:16]
    return cache_dir() / "files" / h


# ---------------------------------------------------------------- ローカル
class LocalView:
    def __init__(self, res: Resource):
        self.res = res
        self.root = Path(os.path.expanduser(res.path))

    def key(self) -> str:
        return self.res.id

    def _abs(self, rel: str) -> Path:
        rel = check_rel(rel)
        if sys.platform == "win32" and any(c in rel for c in "\\:"):
            # Windows では "\\" や "C:" が区切りやドライブとして解釈され、ルートの外を指しうる
            raise BackendError(f"不正なパスです: {rel}")
        return self.root.joinpath(*rel.split("/")) if rel else self.root

    def list_dir(self, rel: str) -> list[Entry]:
        p = self._abs(rel)
        out = []
        try:
            with os.scandir(p) as it:
                for de in it:
                    try:
                        is_dir = de.is_dir()  # シンボリックリンク先がフォルダならフォルダ扱い
                    except OSError:
                        is_dir = False
                    out.append(Entry(de.name, is_dir))
        except OSError as e:
            raise BackendError(f"{p}: {e.strerror or e}") from None
        return sort_entries(out)

    def fetch(self, rel: str) -> Path:
        p = self._abs(rel)
        if not p.is_file():
            raise BackendError(f"ファイルがありません: {p}")
        return p

    def local_dir(self, rel: str) -> Path | None:
        return self._abs(rel)


# ---------------------------------------------------------------- SSH
def _remote_quote(path: str) -> str:
    """リモートの sh へ渡すためにパスを引用する。先頭の ~ は $HOME に展開させる。"""
    if path == "~" or path == "":
        return '"$HOME"'
    if path.startswith("~/"):
        rest = path[2:]
        return '"$HOME"/' + shlex.quote(rest) if rest else '"$HOME"'
    return shlex.quote(path)


class SSHView:
    """OpenSSH の ssh コマンドでリモートを読む。対話的なパスワード入力はできないので、
    鍵認証 (ssh-agent や ~/.ssh/config) で接続できる必要がある。リモートは POSIX の sh を想定する。"""

    def __init__(self, res: Resource):
        self.res = res
        self.root = res.path.strip() or "~"

    def key(self) -> str:
        return self.res.id

    def _remote(self, rel: str) -> str:
        rel = check_rel(rel)
        if not rel:
            return self.root
        if self.root == "/":
            return "/" + rel
        return posixpath.join(self.root, rel)

    def ssh_cmd(self, remote_cmd: str) -> list[str]:
        cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15"]
        if self.res.port.strip():
            cmd += ["-p", self.res.port.strip()]
        cmd += ["--", self.res.host.strip(), remote_cmd]
        return cmd

    def list_dir(self, rel: str) -> list[Entry]:
        q = _remote_quote(self._remote(rel))
        # -p: フォルダに / を付ける。-L: シンボリックリンクは指す先で判断する。
        remote = f"cd -- {q} || exit 1; LC_ALL=C ls -1ApL 2>/dev/null; exit 0"
        out = run(self.ssh_cmd(remote)).decode("utf-8", "replace")
        entries = []
        for line in out.splitlines():
            if not line or line in ("./", "../"):
                continue
            if line.endswith("/"):
                entries.append(Entry(line[:-1], True))
            else:
                entries.append(Entry(line, False))
        return sort_entries(entries)

    def fetch(self, rel: str) -> Path:
        rel = check_rel(rel)
        data = run(self.ssh_cmd(f"cat -- {_remote_quote(self._remote(rel))}"))
        dest = _files_dir("ssh", self.res.id).joinpath(*rel.split("/"))
        return _store(dest, data)

    def local_dir(self, rel: str) -> Path | None:
        return None


# ---------------------------------------------------------------- git
class GitView:
    """git リポジトリの 1 ブランチ。"""

    def __init__(self, repo: gitrepo.Repo, branch: str):
        self.repo = repo
        self.branch = branch

    def key(self) -> str:
        return f"{self.repo.url}\0{self.branch}"

    def list_dir(self, rel: str) -> list[Entry]:
        rel = check_rel(rel)
        entries = []
        for kind, name in self.repo.ls_tree(self.branch, rel):
            if kind == "tree":
                entries.append(Entry(name, True))
            elif kind == "commit":
                entries.append(Entry(name, False, special=True))
            else:
                entries.append(Entry(name, False))
        return sort_entries(entries)

    def fetch(self, rel: str) -> Path:
        rel = check_rel(rel)
        data = self.repo.cat_file(self.branch, rel)
        dest = _files_dir("git", self.repo.url, self.branch).joinpath(*rel.split("/"))
        return _store(dest, data)

    def local_dir(self, rel: str) -> Path | None:
        return None


def ssh_view(res: Resource):
    """paramiko があればそれを使う。無いとき、または ProxyJump が要るときは ssh コマンドを使う。"""
    if os.environ.get("XVIEWER_SSH") != "openssh":
        try:
            from . import sshconn
        except ImportError:
            return SSHView(res)
        if not sshconn.needs_openssh(res):
            return sshconn.ParamikoView(res)
    return SSHView(res)


def make_view(res: Resource, branch: str = ""):
    if res.type == "local":
        return LocalView(res)
    if res.type == "ssh":
        return ssh_view(res)
    if res.type == "git":
        return GitView(gitrepo.Repo(res.url), branch)
    raise BackendError(f"不明なリソース種別: {res.type}")
