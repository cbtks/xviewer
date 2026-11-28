import sys
from pathlib import Path

import pytest

from xviewer.config import Config, Resource, config_dir, data_dir, normalize_markdown_html


def test_dir_from_env(isolated_dirs):
    assert config_dir() == isolated_dirs


def test_roundtrip(isolated_dirs):
    cfg = Config()
    a = Resource(type="local", name="home", path="/tmp")
    b = Resource(type="ssh", host="user@example", port="2222", path="~/work")
    g = Resource(type="git", url="https://github.com/owner/repo.git")
    for r in (a, b, g):
        cfg.add(r)
    cfg.location(a.id).path = "x/y"
    cfg.location(g.id).branch = "main"
    cfg.show_hidden = True
    cfg.memo_command = "memo --new {file}"
    cfg.appearance = "dark"
    cfg.markdown_line_numbers = False
    cfg.markdown_html = "raw"
    cfg.save()

    cfg2 = Config().load()
    assert [r.id for r in cfg2.resources] == [a.id, b.id, g.id]
    assert cfg2.get(b.id).port == "2222"
    assert cfg2.locations[a.id].path == "x/y"
    assert cfg2.locations[g.id].branch == "main"
    assert cfg2.show_hidden is True
    assert cfg2.memo_command == "memo --new {file}"
    assert cfg2.appearance == "dark"
    assert cfg2.markdown_line_numbers is False
    assert cfg2.markdown_html == "raw"


def test_unknown_appearance_falls_back_to_system(isolated_dirs):
    """不明な外観の値を読むと "system" になる。"""
    import json

    isolated_dirs.mkdir(parents=True, exist_ok=True)
    (isolated_dirs / "config.json").write_text(json.dumps({"appearance": "blue"}), encoding="utf-8")
    assert Config().load().appearance == "system"


def test_remove_drops_location():
    cfg = Config()
    r = Resource(type="local", path="/tmp")
    cfg.add(r)
    cfg.location(r.id).path = "a"
    cfg.remove(r.id)
    assert r.id not in cfg.locations and cfg.resources == []


def test_move():
    cfg = Config()
    rs = [Resource(type="local", path=f"/{i}") for i in range(3)]
    for r in rs:
        cfg.add(r)
    cfg.move(rs[2].id, -1)
    assert [r.path for r in cfg.resources] == ["/0", "/2", "/1"]
    cfg.move(rs[0].id, -5)
    assert cfg.resources[0].path == "/0"


def test_broken_file_is_ignored(isolated_dirs):
    isolated_dirs.mkdir(parents=True)
    (isolated_dirs / "config.json").write_text("{broken", encoding="utf-8")
    assert Config().load().resources == []


def test_unknown_type_rejected():
    with pytest.raises(ValueError):
        Resource.from_dict({"type": "ftp"})


def test_display_name():
    assert Resource(type="ssh", host="h", path="").display_name() == "h:~"
    assert Resource(type="local", name="N", path="/p").display_name() == "N"


@pytest.mark.parametrize("value", ["missing", "yes", 1, None])
def test_markdown_line_numbers_defaults_to_true(isolated_dirs, value):
    """項目が無いときと bool 以外の値のときは True になる。"""
    import json

    isolated_dirs.mkdir(parents=True, exist_ok=True)
    data = {} if value == "missing" else {"markdown_line_numbers": value}
    (isolated_dirs / "config.json").write_text(json.dumps(data), encoding="utf-8")
    assert Config().load().markdown_line_numbers is True


def test_data_dir_from_env(isolated_dirs):
    assert data_dir() == isolated_dirs / "data"


def test_data_dir_xdg(monkeypatch, tmp_path):
    monkeypatch.delenv("XVIEWER_DIR")
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    assert data_dir() == tmp_path / "xdg" / "xviewer"
    # XDG_DATA_HOME が無ければ ~/.local/share
    monkeypatch.delenv("XDG_DATA_HOME")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    assert data_dir() == tmp_path / ".local" / "share" / "xviewer"


def test_data_dir_windows(monkeypatch, tmp_path):
    monkeypatch.delenv("XVIEWER_DIR")
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))  # Windows では使わない
    assert data_dir() == tmp_path / "local" / "xviewer"


@pytest.mark.parametrize("value", ["missing", "bogus", 1, None])
def test_markdown_html_defaults_to_safe(isolated_dirs, value):
    """項目が無いときと不正な値のときは "safe" になる。"""
    import json

    isolated_dirs.mkdir(parents=True, exist_ok=True)
    data = {} if value == "missing" else {"markdown_html": value}
    (isolated_dirs / "config.json").write_text(json.dumps(data), encoding="utf-8")
    assert Config().load().markdown_html == "safe"
    assert Config().markdown_html == "safe"


def test_normalize_markdown_html():
    for m in ("text", "safe", "raw"):
        assert normalize_markdown_html(m) == m
    for bad in (None, "", "bogus", "RAW", 1, True, ["raw"]):
        assert normalize_markdown_html(bad) == "safe"
