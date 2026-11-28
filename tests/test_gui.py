"""ウィンドウを出さずに (withdraw) メインウィンドウの基本動作を確かめる。"""

import os
import sys
import tkinter as tk

import pytest

from xviewer.config import Config, Resource


def _pump(root, cond, timeout=5.0):
    import time

    end = time.time() + timeout
    while time.time() < end:
        root.update()
        if cond():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture
def root():
    if sys.platform != "win32" and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        pytest.skip("表示環境がありません")
    try:
        r = tk.Tk()
    except tk.TclError as e:
        pytest.skip(f"Tk を起動できません: {e}")
    r.withdraw()
    yield r
    try:
        r.destroy()
    except tk.TclError:
        pass


def test_browse_local_and_restore(root, tmp_path):
    from xviewer.app import App

    (tmp_path / "a" / "b").mkdir(parents=True)
    (tmp_path / "a" / "b" / "x.txt").write_text("x")
    (tmp_path / ".hid").write_text("")
    cfg = Config()
    res = Resource(type="local", name="t", path=str(tmp_path))
    cfg.add(res)
    cfg.location(res.id).path = "a/b"
    app = App(root, cfg)
    ft = app.file_tree

    app.res_tree.selection_set("r:" + res.id)
    # 記憶していた a/b まで開いて選択される
    assert _pump(root, lambda: ft.selection() == ("d:a/b",))
    assert ft.exists("f:a/b/x.txt")
    assert not ft.exists("f:.hid")

    ft.selection_set("d:a")
    root.update()
    assert cfg.location(res.id).path == "a"
    app.quit()
    assert Config().load().locations[res.id].path == "a"


def test_git_branches_then_tree(root, tmp_path):
    import shutil
    import subprocess

    if not shutil.which("git"):
        pytest.skip("git がありません")
    from xviewer.app import App

    w = tmp_path / "repo"
    w.mkdir()
    for args in (["init", "-q", "-b", "main"], ["config", "user.email", "t@e"], ["config", "user.name", "t"]):
        subprocess.run(["git", "-C", str(w), *args], check=True)
    (w / "src").mkdir()
    (w / "src" / "m.py").write_text("print(1)\n")
    subprocess.run(["git", "-C", str(w), "add", "."], check=True)
    subprocess.run(["git", "-C", str(w), "commit", "-q", "-m", "i"], check=True)

    cfg = Config()
    res = Resource(type="git", url=w.as_uri())
    cfg.add(res)
    cfg.location(res.id).path = "src"
    app = App(root, cfg)
    rt, ft = app.res_tree, app.file_tree

    rt.selection_set("r:" + res.id)
    assert _pump(root, lambda: rt.exists(f"b:{res.id}:main"))
    assert ft.get_children() == ()  # ブランチを選ぶまでは空
    rt.selection_set(f"b:{res.id}:main")
    assert _pump(root, lambda: ft.selection() == ("d:src",), timeout=15)
    assert ft.exists("f:src/m.py")
    assert cfg.location(res.id).branch == "main"

    # 次回はリポジトリを選ぶだけで、記憶したブランチと位置まで開く
    app.quit()
    root2 = tk.Tk()
    root2.withdraw()
    try:
        app2 = App(root2, Config().load())
        app2.res_tree.selection_set("r:" + res.id)
        assert _pump(root2, lambda: app2.file_tree.selection() == ("d:src",), timeout=15)
    finally:
        root2.destroy()
