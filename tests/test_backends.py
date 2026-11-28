import pytest

from xviewer import backends
from xviewer.config import Resource
from xviewer.proc import BackendError


def test_check_rel():
    assert backends.check_rel("/a//b/./c/") == "a/b/c"
    # "\\" はファイル名に使える文字なので区切りとして扱わない
    assert backends.check_rel("a\\b.txt") == "a\\b.txt"
    with pytest.raises(BackendError):
        backends.check_rel("a/../../etc")


def test_local(tmp_path):
    (tmp_path / "B").mkdir()
    (tmp_path / "a.txt").write_text("x")
    (tmp_path / "B" / "c.md").write_text("# c")
    (tmp_path / ".hidden").write_text("")
    v = backends.make_view(Resource(type="local", path=str(tmp_path)))
    assert [(e.name, e.is_dir) for e in v.list_dir("")] == [("B", True), (".hidden", False), ("a.txt", False)]
    assert v.fetch("B/c.md") == tmp_path / "B" / "c.md"
    assert v.local_dir("B") == tmp_path / "B"
    with pytest.raises(BackendError):
        v.list_dir("nope")
    with pytest.raises(BackendError):
        v.fetch("B")


def test_ssh_command():
    v = backends.SSHView(Resource(type="ssh", host="me@host", port="2222", path="~/work dir"))
    cmd = v.ssh_cmd("true")
    assert cmd[:1] == ["ssh"] and "BatchMode=yes" in cmd
    assert cmd[cmd.index("-p") + 1] == "2222"
    assert cmd[-2:] == ["me@host", "true"]
    assert backends._remote_quote(v._remote("x/y z")) == "\"$HOME\"/'work dir/x/y z'"
    assert backends._remote_quote(backends.SSHView(Resource(type="ssh", host="h")).
                                  _remote("")) == '"$HOME"'
    assert backends._remote_quote(backends.SSHView(Resource(type="ssh", host="h", path="/")).
                                  _remote("etc")) == "/etc"


def test_ssh_parse_listing(monkeypatch):
    out = b"./\n../\nsrc/\nREADME.md\n.git/\nlink\n"
    monkeypatch.setattr(backends, "run", lambda cmd, **kw: out)
    v = backends.SSHView(Resource(type="ssh", host="h", path="/x"))
    assert [(e.name, e.is_dir) for e in v.list_dir("")] == [
        (".git", True), ("src", True), ("link", False), ("README.md", False)]


def test_ssh_fetch(monkeypatch):
    monkeypatch.setattr(backends, "run", lambda cmd, **kw: b"data")
    v = backends.SSHView(Resource(type="ssh", host="h", path="/x"))
    p = v.fetch("d/f.txt")
    assert p.read_bytes() == b"data" and p.name == "f.txt" and p.parent.name == "d"


def test_git_style_backslash_name_roundtrip(monkeypatch):
    """名前に \\ を含むファイルを、そのままの名前で取り寄せる。"""
    seen = []
    monkeypatch.setattr(backends, "run", lambda cmd, **kw: seen.append(cmd[-1]) or b"x")
    v = backends.SSHView(Resource(type="ssh", host="h", path="/x"))
    v.fetch("d/a\\b.txt")
    assert seen == ["cat -- '/x/d/a\\b.txt'"]


def test_local_rejects_windows_separators(monkeypatch, tmp_path):
    monkeypatch.setattr(backends.sys, "platform", "win32")
    v = backends.LocalView(Resource(type="local", path=str(tmp_path)))
    for bad in ("..\\..\\x", "C:x", "a\\b"):
        with pytest.raises(BackendError):
            v.list_dir(bad)
