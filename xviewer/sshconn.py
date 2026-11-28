"""paramiko (SFTP) によるリモート ディレクトリの読み出し。

- 接続はリソースごとに 1 本を使い回す (切れていたら 1 度だけ繋ぎ直す)。
- ~/.ssh/config の HostName / User / Port / IdentityFile / ProxyCommand を読む。
  ProxyJump は paramiko が扱えないので、その場合は ssh コマンド版 (backends.SSHView) を使う。
- 認証は ssh-agent → 鍵ファイル → パスワード の順。パスワードが要るときは NeedPassword を投げ、
  GUI が尋ねてから再試行する。パスワードはメモリ上にだけ持つ。
- 未知のホスト鍵は UnknownHostKey を投げ、GUI が利用者に確認してから
  xviewer 専用の known_hosts (設定ディレクトリ) に記録する。~/.ssh/known_hosts も参照する。
"""

from __future__ import annotations

import base64
import hashlib
import os
import posixpath
import stat
import threading
from pathlib import Path

import paramiko

from .config import Resource, config_dir
from .proc import BackendError, Interaction


class NeedPassword(Interaction):
    def __init__(self, res: Resource, user: str, host: str, retry: bool):
        self.res_id = res.id
        self.user = user
        self.host = host
        self.retry = retry
        super().__init__(f"{user}@{host} の認証に失敗しました" if retry else f"{user}@{host} のパスワード")


class UnknownHostKey(Interaction):
    def __init__(self, hostname: str, key: paramiko.PKey):
        self.hostname = hostname
        self.key = key
        digest = hashlib.sha256(key.asbytes()).digest()
        self.fingerprint = "SHA256:" + base64.b64encode(digest).decode("ascii").rstrip("=")
        super().__init__(f"未知のホスト鍵: {hostname} ({key.get_name()} {self.fingerprint})")


def known_hosts_path() -> Path:
    return config_dir() / "known_hosts"


def accept_host_key(hostname: str, key: paramiko.PKey) -> None:
    path = known_hosts_path()
    hk = paramiko.HostKeys()
    if path.exists():
        hk.load(str(path))
    hk.add(hostname, key.get_name(), key)
    path.parent.mkdir(parents=True, exist_ok=True)
    hk.save(str(path))


class _AskPolicy(paramiko.MissingHostKeyPolicy):
    def missing_host_key(self, client, hostname, key):
        raise UnknownHostKey(hostname, key)


def _ssh_config() -> paramiko.SSHConfig:
    p = Path.home() / ".ssh" / "config"
    if p.is_file():
        try:
            return paramiko.SSHConfig.from_path(str(p))
        except Exception:  # 読めない設定は無視して既定値で繋ぐ
            pass
    return paramiko.SSHConfig()


def resolve(res: Resource) -> dict:
    """接続先を ~/.ssh/config と合わせて解決する。"""
    dest = res.host.strip()
    user = ""
    if "@" in dest:
        user, dest = dest.rsplit("@", 1)
    conf = _ssh_config().lookup(dest)
    port = int(res.port) if res.port.strip().isdigit() else int(conf.get("port", 22))
    return {
        "alias": dest,
        "hostname": conf.get("hostname", dest),
        "user": user or conf.get("user") or _local_user(),
        "port": port,
        "identityfile": [os.path.expanduser(p) for p in conf.get("identityfile", []) if os.path.exists(os.path.expanduser(p))],
        "proxycommand": conf.get("proxycommand"),
        "proxyjump": conf.get("proxyjump"),
    }


def needs_openssh(res: Resource) -> bool:
    """paramiko で扱えない設定 (ProxyJump) なら True。"""
    try:
        return bool(resolve(res)["proxyjump"])
    except Exception:
        return False


def _local_user() -> str:
    import getpass

    try:
        return getpass.getuser()
    except Exception:
        return ""


class _Conn:
    def __init__(self):
        self.lock = threading.Lock()
        self.client: paramiko.SSHClient | None = None
        self.sftp: paramiko.SFTPClient | None = None
        self.home = ""

    def close(self):
        for o in (self.sftp, self.client):
            try:
                if o:
                    o.close()
            except Exception:
                pass
        self.client = self.sftp = None


_pool: dict[str, _Conn] = {}
_passwords: dict[str, str] = {}
_pool_guard = threading.Lock()


def set_password(res_id: str, password: str) -> None:
    _passwords[res_id] = password


def drop(res_id: str) -> None:
    """リソースの接続と記憶したパスワードを捨てる (接続先を変えたときなど)。"""
    _passwords.pop(res_id, None)
    with _pool_guard:
        c = _pool.pop(res_id, None)
    if c:
        c.close()


def close_all() -> None:
    with _pool_guard:
        for c in _pool.values():
            c.close()
        _pool.clear()


def _conn_for(res: Resource) -> _Conn:
    with _pool_guard:
        return _pool.setdefault(res.id, _Conn())


def _connect(res: Resource, conn: _Conn) -> None:
    info = resolve(res)
    client = paramiko.SSHClient()
    client.load_system_host_keys()
    if known_hosts_path().exists():
        client.load_host_keys(str(known_hosts_path()))
    client.set_missing_host_key_policy(_AskPolicy())
    password = _passwords.get(res.id)
    target = f"{info['user']}@{info['hostname']}:{info['port']}"
    sock = None
    try:
        if info["proxycommand"]:
            sock = paramiko.ProxyCommand(info["proxycommand"])
        client.connect(
            info["hostname"], port=info["port"], username=info["user"], password=password,
            key_filename=info["identityfile"] or None, allow_agent=True, look_for_keys=True,
            timeout=15, banner_timeout=15, auth_timeout=20, sock=sock,
        )
        sftp = client.open_sftp()
        try:
            home = sftp.normalize(".")
        except BaseException:
            sftp.close()
            raise
    except BaseException as e:
        # どこで失敗しても、接続と ProxyCommand のプロセスを残さない
        _close_quietly(client, sock)
        if isinstance(e, paramiko.AuthenticationException):
            _passwords.pop(res.id, None)
            raise NeedPassword(res, info["user"], info["hostname"], retry=password is not None) from None
        if isinstance(e, (paramiko.SSHException, OSError, EOFError)):
            raise BackendError(f"{target} に接続できません: {_describe(e)}") from None
        raise
    conn.client = client
    conn.sftp = sftp
    conn.home = home


def _close_quietly(*objs) -> None:
    for o in objs:
        try:
            if o is not None:
                o.close()
        except Exception:
            pass


def _with_sftp(res: Resource, func):
    """接続済みの SFTP で func(sftp, home) を実行する。接続が切れていたら 1 度だけ繋ぎ直す。"""
    conn = _conn_for(res)
    with conn.lock:
        for attempt in (0, 1):
            if conn.sftp is None:
                _connect(res, conn)
            try:
                return func(conn.sftp, conn.home)
            except (EOFError, paramiko.SSHException, OSError) as e:
                t = conn.client.get_transport() if conn.client else None
                if isinstance(e, OSError) and t is not None and t.is_active():
                    # 接続は生きている。ファイル側のエラー (存在しない・権限など)
                    raise BackendError(_describe(e)) from None
                conn.close()
                if attempt == 1:
                    raise BackendError(f"SSH の通信に失敗しました: {_describe(e)}") from None
    raise AssertionError("unreachable")


def _describe(e: Exception) -> str:
    if isinstance(e, FileNotFoundError):
        return f"見つかりません: {e.filename or e}"
    if isinstance(e, PermissionError):
        return f"権限がありません: {e.filename or e}"
    return str(e) or type(e).__name__


class ParamikoView:
    def __init__(self, res: Resource):
        self.res = res
        self.root = res.path.strip() or "~"

    def key(self) -> str:
        return self.res.id

    def _remote(self, home: str, rel: str) -> str:
        root = self.root
        if root == "~":
            root = home
        elif root.startswith("~/"):
            root = posixpath.join(home, root[2:])
        return posixpath.join(root, rel) if rel else root

    def list_dir(self, rel: str):
        from .backends import Entry, check_rel, sort_entries

        rel = check_rel(rel)

        def op(sftp: paramiko.SFTPClient, home: str):
            path = self._remote(home, rel)
            out = []
            for a in sftp.listdir_attr(path):
                mode = a.st_mode or 0
                if stat.S_ISLNK(mode):
                    try:
                        mode = sftp.stat(posixpath.join(path, a.filename)).st_mode or 0
                    except OSError:
                        mode = 0  # 壊れたリンク
                out.append(Entry(a.filename, stat.S_ISDIR(mode)))
            return sort_entries(out)

        return _with_sftp(self.res, op)

    def fetch(self, rel: str) -> Path:
        from .backends import _files_dir, _store, check_rel

        rel = check_rel(rel)

        def op(sftp: paramiko.SFTPClient, home: str):
            with sftp.open(self._remote(home, rel), "rb") as f:
                f.prefetch()
                return f.read()

        data = _with_sftp(self.res, op)
        return _store(_files_dir("ssh", self.res.id).joinpath(*rel.split("/")), data)

    def local_dir(self, rel: str):
        return None
