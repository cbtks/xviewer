"""git リポジトリ (https / ssh、GitHub / GitLab ほか) を git コマンドで読む。

作業ツリーは作らない。キャッシュに blob を遅延取得する bare clone
(`git clone --bare --filter=blob:none`) を置き、フォルダの一覧は `git ls-tree`、
ファイルの中身は `git cat-file` で取り出す。中身は開いたファイルの分だけ取り寄せられる。

認証は git に任せる (ssh は鍵 / ssh-agent、https は credential helper)。
GUI から呼ぶので、端末でのパスワード入力は禁止しておく (GIT_TERMINAL_PROMPT=0 など)。
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import threading
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from .config import cache_dir
from .proc import BackendError, run

_SCP_LIKE = re.compile(r"^(?:(?P<user>[^@/]+)@)?(?P<host>[^:/]+):(?P<path>(?!/).*|/.*)$")


@dataclass(frozen=True)
class UrlInfo:
    protocol: str  # "https" / "http" / "ssh" / "git" / "file" / "local"
    host: str  # 例 "github.com"。ローカルなら ""
    service: str  # "GitHub" / "GitLab" / "git"
    path: str  # 例 "owner/repo"

    def label(self) -> str:
        return f"{self.service}/{self.protocol}"


def parse_url(url: str) -> UrlInfo:
    url = url.strip()
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://", url):
        u = urlsplit(url)
        protocol = u.scheme.lower()
        if protocol == "git+ssh" or protocol == "ssh+git":
            protocol = "ssh"
        host = u.hostname or ""
        path = u.path
    else:
        m = _SCP_LIKE.match(url)
        # "C:\..." のような Windows のドライブ文字は scp 形式ではない
        if m and not re.match(r"^[A-Za-z]:[\\/]", url):
            protocol, host, path = "ssh", m.group("host"), m.group("path")
        else:
            protocol, host, path = "local", "", url
    path = path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    h = host.lower()
    if "github" in h:
        service = "GitHub"
    elif "gitlab" in h:
        service = "GitLab"
    else:
        service = "git"
    return UrlInfo(protocol, host, service, path)


def repo_name(url: str) -> str:
    info = parse_url(url)
    return info.path.replace("\\", "/").rstrip("/").split("/")[-1] or url


def git_env() -> dict:
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "never"
    env["LC_ALL"] = "C"
    # ssh もパスワードを聞かずに失敗させる (GIT_SSH_COMMAND が設定済みならそれを尊重する)
    env.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes -o ConnectTimeout=15")
    return env


_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()
# このプロセスで取得 (fetch) 済みのブランチ。(キャッシュの場所, ブランチ名)
_fetched: set[tuple[str, str]] = set()


def _lock_for(key: str) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(key, threading.Lock())


class Repo:
    def __init__(self, url: str):
        self.url = url.strip()
        h = hashlib.sha1(self.url.encode("utf-8")).hexdigest()[:16]
        self.dir = cache_dir() / "git" / f"{repo_name(self.url)}-{h}"

    def _git(self, *args: str, cwd: bool = True) -> bytes:
        cmd = ["git"]
        if cwd:
            cmd += ["--git-dir", str(self.dir)]
        cmd += list(args)
        return run(cmd, env=git_env())

    # ---- ブランチ一覧 (clone 不要) ----
    def branches(self) -> list[str]:
        out = self._git("ls-remote", "--heads", "--", self.url, cwd=False).decode("utf-8", "replace")
        names = []
        for line in out.splitlines():
            parts = line.split("\t", 1)
            if len(parts) == 2 and parts[1].startswith("refs/heads/"):
                names.append(parts[1][len("refs/heads/"):])
        return sorted(names, key=lambda s: (s not in ("main", "master"), s.lower()))

    def default_branch(self) -> str:
        try:
            out = self._git("ls-remote", "--symref", "--", self.url, "HEAD", cwd=False).decode("utf-8", "replace")
        except BackendError:
            return ""
        for line in out.splitlines():
            if line.startswith("ref: refs/heads/"):
                return line[len("ref: refs/heads/"):].split("\t", 1)[0]
        return ""

    # ---- clone / fetch ----
    def _ensure_clone(self) -> None:
        if (self.dir / "HEAD").exists():
            return
        if self.dir.exists():
            shutil.rmtree(self.dir, ignore_errors=True)  # 前回の clone が途中で失敗した残り
        self.dir.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.dir.with_name(self.dir.name + ".part")
        shutil.rmtree(tmp, ignore_errors=True)
        run(
            ["git", "clone", "--bare", "--filter=blob:none", "--no-tags", "--", self.url, str(tmp)],
            env=git_env(),
            timeout=600,
        )
        os.replace(tmp, self.dir)

    def ensure_branch(self, branch: str, refresh: bool = False) -> None:
        """ブランチのツリーを読めるようにする。プロセス内で 1 度だけ fetch する (refresh で再取得)。"""
        key = (str(self.dir), branch)
        with _lock_for(str(self.dir)):
            if key in _fetched and not refresh and (self.dir / "HEAD").exists():
                return
            self._ensure_clone()
            self._git(
                "fetch", "--filter=blob:none", "--no-tags", "--prune", "origin",
                f"+refs/heads/{branch}:refs/heads/{branch}",
            )
            _fetched.add(key)

    def invalidate(self) -> None:
        with _lock_for(str(self.dir)):
            for k in [k for k in _fetched if k[0] == str(self.dir)]:
                _fetched.discard(k)

    # ---- 読み出し ----
    def ls_tree(self, branch: str, rel: str) -> list[tuple[str, str]]:
        """(種類, 名前) の一覧。種類は "tree" / "blob" / "commit"。"""
        self.ensure_branch(branch)
        args = ["ls-tree", "-z", f"refs/heads/{branch}"]
        if rel:
            args += ["--", rel + "/"]
        out = self._git(*args)
        result = []
        for rec in out.split(b"\0"):
            if not rec:
                continue
            meta, _, path = rec.partition(b"\t")
            fields = meta.split()
            if len(fields) < 3:
                continue
            kind = fields[1].decode("ascii", "replace")
            name = path.decode("utf-8", "replace").rsplit("/", 1)[-1]
            result.append((kind, name))
        return result

    def cat_file(self, branch: str, rel: str) -> bytes:
        self.ensure_branch(branch)
        return self._git("cat-file", "blob", f"refs/heads/{branch}:{rel}")
