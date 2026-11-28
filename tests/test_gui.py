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


def test_failing_callback_does_not_stop_polling(root, monkeypatch):
    from xviewer import app as appmod
    from xviewer.app import App

    errors = []
    monkeypatch.setattr(appmod.messagebox, "showerror", lambda *a, **kw: errors.append(a))
    app = App(root, Config())

    def boom(_):
        raise RuntimeError("callback failed")

    got = []
    app._async(lambda: 1, boom)
    assert _pump(root, lambda: errors)
    app._async(lambda: 2, got.append)
    assert _pump(root, lambda: got == [2])
    assert app._busy == 0


def test_git_refresh_result_dropped_after_switch(root, tmp_path, monkeypatch):
    """F5 で git を取り直している間に別のリソースへ移ったら、表示を git に戻さない。"""
    import threading

    from xviewer import gitrepo
    from xviewer.app import App

    local = tmp_path / "loc"
    local.mkdir()
    (local / "here.txt").write_text("x")
    cfg = Config()
    g = Resource(type="git", url="file:///nonexistent")
    loc = Resource(type="local", path=str(local))
    cfg.add(g)
    cfg.add(loc)
    app = App(root, cfg)

    release = threading.Event()
    monkeypatch.setattr(gitrepo.Repo, "ensure_branch", lambda self, b, refresh=False: release.wait(5))
    app.cur_res, app.cur_branch = g, "main"  # git のブランチを表示中とみなす
    app.refresh()
    app.show_view(loc)
    assert _pump(root, lambda: app.file_tree.exists("f:here.txt"))
    release.set()
    assert _pump(root, lambda: app._busy == 0)
    root.update()
    assert app.cur_res is loc and app.file_tree.exists("f:here.txt")


def test_wm_class_and_icon():
    """ドックが .desktop (StartupWMClass=Xviewer) と結び付けられるクラス名とアイコン。"""
    from xviewer import app

    if sys.platform != "win32" and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        pytest.skip("表示環境がありません")
    try:
        r = tk.Tk(className=app.WM_CLASS)
    except tk.TclError as e:
        pytest.skip(f"Tk を起動できません: {e}")
    try:
        r.withdraw()
        assert r.winfo_class() == "Xviewer"
        assert app.set_icon(r)
    finally:
        r.destroy()
