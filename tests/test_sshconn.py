import stat
from types import SimpleNamespace

import pytest

paramiko = pytest.importorskip("paramiko")

from xviewer import backends, sshconn  # noqa: E402
from xviewer.config import Resource  # noqa: E402
from xviewer.proc import BackendError  # noqa: E402


class FakeSFTP:
    def __init__(self):
        self.files = {"/home/u/w/a.txt": b"hello", "/home/u/w/d/b.md": b"# b"}
        self.dirs = {"/home/u/w": ["a.txt", "d", "ln", "broken"], "/home/u/w/d": ["b.md"]}

    def listdir_attr(self, path):
        if path not in self.dirs:
            raise FileNotFoundError(2, "No such file", path)
        out = []
        for n in self.dirs[path]:
            full = f"{path}/{n}"
            mode = stat.S_IFLNK if n in ("ln", "broken") else (stat.S_IFDIR if full in self.dirs else stat.S_IFREG)
            out.append(SimpleNamespace(filename=n, st_mode=mode))
        return out

    def stat(self, path):
        if path.endswith("/ln"):
            return SimpleNamespace(st_mode=stat.S_IFDIR)
        raise FileNotFoundError(2, "No such file", path)

    def open(self, path, mode):
        data = self.files[path]

        class F:
            def __enter__(s):
                return s

            def __exit__(s, *a):
                return False

            def prefetch(s):
                pass

            def read(s):
                return data

        return F()


@pytest.fixture
def fake(monkeypatch):
    sftp = FakeSFTP()
    transport = SimpleNamespace(is_active=lambda: True)

    def connect(res, conn):
        conn.client = SimpleNamespace(get_transport=lambda: transport, close=lambda: None)
        conn.sftp = sftp
        conn.home = "/home/u"

    monkeypatch.setattr(sshconn, "_connect", connect)
    yield sftp
    sshconn.close_all()


def test_list_and_fetch(fake):
    v = sshconn.ParamikoView(Resource(type="ssh", host="h", path="~/w"))
    assert [(e.name, e.is_dir) for e in v.list_dir("")] == [
        ("d", True), ("ln", True), ("a.txt", False), ("broken", False)]
    assert v.fetch("d/b.md").read_bytes() == b"# b"
    with pytest.raises(BackendError, match="見つかりません"):
        v.list_dir("nope")


def test_make_view_prefers_paramiko(monkeypatch, tmp_path):
    monkeypatch.setattr(sshconn.Path, "home", lambda: tmp_path)
    r = Resource(type="ssh", host="h")
    assert isinstance(backends.make_view(r), sshconn.ParamikoView)
    (tmp_path / ".ssh").mkdir()
    (tmp_path / ".ssh" / "config").write_text("Host h\n  HostName real.example\n  User bob\n  Port 2200\n"
                                               "Host j\n  ProxyJump bastion\n")
    info = sshconn.resolve(r)
    assert (info["hostname"], info["user"], info["port"]) == ("real.example", "bob", 2200)
    assert sshconn.resolve(Resource(type="ssh", host="al@h", port="22"))["user"] == "al"
    assert isinstance(backends.make_view(Resource(type="ssh", host="j")), backends.SSHView)
    monkeypatch.setenv("XVIEWER_SSH", "openssh")
    assert isinstance(backends.make_view(r), backends.SSHView)


def test_accept_host_key(isolated_dirs):
    key = paramiko.Ed25519Key.from_private_key  # 型の存在確認だけ
    assert key
    k = paramiko.RSAKey.generate(1024)
    e = sshconn.UnknownHostKey("[h]:2200", k)
    assert e.fingerprint.startswith("SHA256:")
    sshconn.accept_host_key(e.hostname, k)
    hk = paramiko.HostKeys(str(sshconn.known_hosts_path()))
    assert hk.lookup("[h]:2200")


def test_connect_failure_after_auth_closes_everything(monkeypatch, isolated_dirs):
    """open_sftp が失敗しても、SSH 接続と ProxyCommand を閉じる。"""
    closed = []

    class FakeClient:
        def load_system_host_keys(self):
            pass

        def load_host_keys(self, p):
            pass

        def set_missing_host_key_policy(self, p):
            pass

        def connect(self, *a, **kw):
            assert kw["sock"] is proxy

        def open_sftp(self):
            raise paramiko.SSHException("subsystem request failed")

        def close(self):
            closed.append("client")

    class FakeProxy:
        def __init__(self, cmd):
            pass

        def close(self):
            closed.append("proxy")

    proxy = None

    def make_proxy(cmd):
        nonlocal proxy
        proxy = FakeProxy(cmd)
        return proxy

    monkeypatch.setattr(sshconn.paramiko, "SSHClient", FakeClient)
    monkeypatch.setattr(sshconn.paramiko, "ProxyCommand", make_proxy)
    monkeypatch.setattr(sshconn, "resolve", lambda res: {
        "hostname": "h", "user": "u", "port": 22, "identityfile": [], "proxycommand": "nc h 22",
        "proxyjump": None, "alias": "h"})
    conn = sshconn._Conn()
    with pytest.raises(BackendError, match="接続できません"):
        sshconn._connect(Resource(type="ssh", host="h"), conn)
    assert sorted(closed) == ["client", "proxy"]
    assert conn.client is None and conn.sftp is None
