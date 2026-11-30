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


def _make_git_repo(tmp_path, sub=False):
    """一時ディレクトリに main に 1 コミットある git リポジトリを作り、そのパスを返す。git が無ければ skip する。

    sub=True なら sub/a.txt もコミットに含める。
    """
    import shutil
    import subprocess

    if not shutil.which("git"):
        pytest.skip("git がありません")
    w = tmp_path / "repo"
    w.mkdir()
    for args in (["init", "-q", "-b", "main"], ["config", "user.email", "t@e"], ["config", "user.name", "t"]):
        subprocess.run(["git", "-C", str(w), *args], check=True)
    (w / "m.py").write_text("print(1)\n")
    if sub:
        (w / "sub").mkdir()
        (w / "sub" / "a.txt").write_text("a\n")
    subprocess.run(["git", "-C", str(w), "add", "."], check=True)
    subprocess.run(["git", "-C", str(w), "commit", "-q", "-m", "i"], check=True)
    return w


def _settle(root):
    """選び直しの <<TreeviewSelect>> が処理されるまで少し回す。"""
    _pump(root, lambda: False, timeout=0.3)


def _keynav(root, rt, key):
    root.tk.call("ttk::treeview::Keynav", str(rt), key)
    _settle(root)


def test_git_branch_list_close_with_left(root, tmp_path):
    """記憶したブランチがある git リソースで、← を押すと選択がリソースへ戻り、もう一度押すと閉じたままになる。"""
    from xviewer.app import App

    w = _make_git_repo(tmp_path)
    cfg = Config()
    res = Resource(type="git", url=w.as_uri())
    cfg.add(res)
    cfg.location(res.id).branch = "main"
    app = App(root, cfg)
    rt, ft = app.res_tree, app.file_tree
    r, b = "r:" + res.id, f"b:{res.id}:main"

    rt.selection_set(r)
    assert _pump(root, lambda: rt.selection() == (b,) and ft.get_children() != (), timeout=15)

    rt.focus(b)
    _keynav(root, rt, "left")
    assert rt.selection() == (r,)
    assert rt.item(r, "open")
    assert ft.get_children() != ()

    _keynav(root, rt, "left")
    assert not rt.item(r, "open")
    assert rt.selection() == (r,)
    app.quit()


def test_git_branch_list_toggle_by_indicator_and_enter(root, tmp_path):
    """開閉の印のクリックと Enter で、git リソースの一覧を閉じたり開いたりできる。"""
    from xviewer.app import App

    w = _make_git_repo(tmp_path)
    cfg = Config()
    res = Resource(type="git", url=w.as_uri())
    cfg.add(res)
    cfg.location(res.id).branch = "main"
    app = App(root, cfg)
    rt, ft = app.res_tree, app.file_tree
    r, b = "r:" + res.id, f"b:{res.id}:main"

    rt.selection_set(r)
    assert _pump(root, lambda: rt.selection() == (b,) and ft.get_children() != (), timeout=15)

    def click_indicator():
        # 開閉の印のクリックと同じ順 (選んでから開閉)
        root.tk.call("ttk::treeview::SelectOp", str(rt), r, "choose")
        root.tk.call("ttk::treeview::Toggle", str(rt), r)
        _settle(root)

    click_indicator()
    assert not rt.item(r, "open")
    click_indicator()
    assert rt.item(r, "open")

    # Enter は開いている一覧を閉じ、閉じたままにする
    rt.focus(r)
    root.tk.call("ttk::treeview::ToggleFocus", str(rt))
    _settle(root)
    assert not rt.item(r, "open")
    app.quit()


def test_git_branch_list_close_before_branch_chosen(root, tmp_path):
    """記憶したブランチが無い git リソースでも、← で閉じたままになる。"""
    from xviewer.app import App

    w = _make_git_repo(tmp_path)
    cfg = Config()
    res = Resource(type="git", url=w.as_uri())
    cfg.add(res)
    app = App(root, cfg)
    rt = app.res_tree
    r, b = "r:" + res.id, f"b:{res.id}:main"

    rt.selection_set(r)
    assert _pump(root, lambda: rt.exists(b), timeout=15)
    _settle(root)
    assert rt.item(r, "open")

    rt.focus(r)
    _keynav(root, rt, "left")
    assert not rt.item(r, "open")
    assert rt.selection() == (r,)
    app.quit()


def test_git_reopens_when_switching_from_other_resource(root, tmp_path):
    """git の一覧を閉じてから別のリソースを選び、git へ戻ったときは開き直して記憶したブランチを選ぶ。"""
    from xviewer.app import App

    w = _make_git_repo(tmp_path)
    loc = tmp_path / "loc"
    loc.mkdir()
    cfg = Config()
    local = Resource(type="local", name="l", path=str(loc))
    res = Resource(type="git", url=w.as_uri())
    cfg.add(local)
    cfg.add(res)
    cfg.location(res.id).branch = "main"
    app = App(root, cfg)
    rt, ft = app.res_tree, app.file_tree
    r, b = "r:" + res.id, f"b:{res.id}:main"

    rt.selection_set(r)
    assert _pump(root, lambda: rt.selection() == (b,) and ft.get_children() != (), timeout=15)
    rt.focus(b)
    _keynav(root, rt, "left")
    _keynav(root, rt, "left")
    assert not rt.item(r, "open")

    rt.selection_set("r:" + local.id)
    _settle(root)
    rt.selection_set(r)
    assert _pump(root, lambda: rt.item(r, "open") and rt.selection() == (b,), timeout=15)
    app.quit()


def test_git_branch_list_retried_after_failure(root, tmp_path, monkeypatch):
    """ブランチ一覧の取得に失敗したあと、同じ git リソースの行を選び直すと取り直す。"""
    from xviewer import app as appmod
    from xviewer import gitrepo
    from xviewer.app import App
    from xviewer.proc import BackendError

    w = _make_git_repo(tmp_path)
    errors = []
    monkeypatch.setattr(appmod.messagebox, "showerror", lambda *a, **kw: errors.append(a))
    real_branches = gitrepo.Repo.branches
    calls = []

    def branches(self):
        calls.append(1)
        if len(calls) == 1:
            raise BackendError("取得できません")
        return real_branches(self)

    monkeypatch.setattr(gitrepo.Repo, "branches", branches)
    cfg = Config()
    res = Resource(type="git", url=w.as_uri())
    cfg.add(res)
    app = App(root, cfg)
    rt = app.res_tree
    r, b = "r:" + res.id, f"b:{res.id}:main"

    rt.selection_set(r)
    assert _pump(root, lambda: errors, timeout=15)
    assert not rt.exists(b)

    rt.selection_set(r)  # 同じ行を選び直す (Tk 8.6 では選択が同じでも <<TreeviewSelect>> が出る)
    assert _pump(root, lambda: rt.exists(b), timeout=15)
    assert len(calls) == 2
    app.quit()


def _git(w, *args):
    import subprocess

    subprocess.run(["git", "-C", str(w), *args], check=True, capture_output=True)


def _git_app_on_branch(root, w, branch, path=None):
    """git リソースを追加した App を作り、記憶したブランチ branch を表示するところまで進める。"""
    from xviewer.app import App

    cfg = Config()
    res = Resource(type="git", url=w.as_uri())
    cfg.add(res)
    cfg.location(res.id).branch = branch
    if path:
        cfg.location(res.id).path = path
    app = App(root, cfg)
    app.res_tree.selection_set("r:" + res.id)
    assert _pump(
        root,
        lambda: app.res_tree.selection() == (f"b:{res.id}:{branch}",) and app.file_tree.get_children() != (),
        timeout=15,
    )
    _settle(root)
    return app, res


def test_git_refresh_branches_adds_and_keeps_view(root, tmp_path):
    """ブランチ一覧を取り直すと増えたブランチが入り、選択も右の表示も動かない。"""
    w = _make_git_repo(tmp_path, sub=True)
    app, res = _git_app_on_branch(root, w, "main", path="sub")
    rt, ft = app.res_tree, app.file_tree
    assert _pump(root, lambda: ft.selection() == ("d:sub",), timeout=15)
    _settle(root)
    gen = app._gen

    _git(w, "branch", "dev")
    app.refresh_branches(res)
    assert _pump(root, lambda: rt.exists(f"b:{res.id}:dev"), timeout=15)
    _settle(root)
    assert rt.selection() == (f"b:{res.id}:main",)
    assert ft.selection() == ("d:sub",)
    assert app._gen == gen
    app.quit()


def test_git_refresh_branches_removes_deleted(root, tmp_path):
    """リモートで消えたブランチ (表示中でないもの) は一覧から消える。"""
    w = _make_git_repo(tmp_path)
    _git(w, "branch", "dev")
    app, res = _git_app_on_branch(root, w, "main")
    rt = app.res_tree
    dev = f"b:{res.id}:dev"
    assert _pump(root, lambda: rt.exists(dev), timeout=15)

    _git(w, "branch", "-D", "dev")
    app.refresh_branches(res)
    assert _pump(root, lambda: not rt.exists(dev), timeout=15)
    _settle(root)
    assert rt.exists(f"b:{res.id}:main")
    assert rt.selection() == (f"b:{res.id}:main",)
    assert app.cur_branch == "main"
    assert app.file_tree.get_children() != ()
    app.quit()


def test_git_refresh_branches_keeps_shown_deleted_branch(root, tmp_path, monkeypatch):
    """表示中のブランチがリモートで消えても、行と表示を残してステータスで知らせる。作り直すと元に戻る。"""
    w = _make_git_repo(tmp_path)
    _git(w, "branch", "dev")
    app, res = _git_app_on_branch(root, w, "dev")
    rt, ft = app.res_tree, app.file_tree
    dev = f"b:{res.id}:dev"
    errors = []
    monkeypatch.setattr(app, "_show_error", lambda msg: errors.append(msg))

    _git(w, "branch", "-D", "dev")
    app.refresh_branches(res)
    assert _pump(root, lambda: "リモートにありません" in rt.item(dev, "text"), timeout=15)
    _settle(root)
    assert rt.exists(dev)
    assert rt.get_children("r:" + res.id)[-1] == dev
    assert rt.selection() == (dev,)
    assert app.cur_branch == "dev"
    assert ft.get_children() != ()
    assert not errors
    assert app.cfg.location(res.id).branch == "dev"

    _git(w, "branch", "dev")
    app.refresh_branches(res)
    assert _pump(root, lambda: rt.item(dev, "text") == " dev", timeout=15)
    assert not errors
    app.quit()


def test_git_refresh_branches_after_switch(root, tmp_path):
    """取り直している間にローカルへ移っても、一覧は更新され、表示はローカルのまま。"""
    from xviewer.app import App

    w = _make_git_repo(tmp_path)
    loc = tmp_path / "loc"
    loc.mkdir()
    (loc / "here.txt").write_text("x")
    cfg = Config()
    local = Resource(type="local", name="l", path=str(loc))
    res = Resource(type="git", url=w.as_uri())
    cfg.add(local)
    cfg.add(res)
    cfg.location(res.id).branch = "main"
    app = App(root, cfg)
    rt, ft = app.res_tree, app.file_tree
    rt.selection_set("r:" + res.id)
    assert _pump(root, lambda: rt.selection() == (f"b:{res.id}:main",) and ft.get_children() != (), timeout=15)
    _settle(root)

    _git(w, "branch", "dev")
    app.refresh_branches(res)
    rt.selection_set("r:" + local.id)
    assert _pump(root, lambda: rt.exists(f"b:{res.id}:dev"), timeout=15)
    assert _pump(root, lambda: ft.exists("f:here.txt"), timeout=15)
    _settle(root)
    assert app.cur_res is local
    assert ft.exists("f:here.txt")
    app.quit()


def test_git_refresh_branches_failure_keeps_view(root, tmp_path, monkeypatch):
    """取り直しに失敗しても、前の一覧は残り、同じ行を選び直しても表示を消さない。"""
    from xviewer import gitrepo
    from xviewer.proc import BackendError

    w = _make_git_repo(tmp_path)
    app, res = _git_app_on_branch(root, w, "main")
    rt, ft = app.res_tree, app.file_tree
    r, b = "r:" + res.id, f"b:{res.id}:main"
    errors = []
    monkeypatch.setattr(app, "_show_error", lambda msg: errors.append(msg))

    def fail(self):
        raise BackendError("取得できません")

    monkeypatch.setattr(gitrepo.Repo, "branches", fail)
    app.refresh_branches(res)
    assert _pump(root, lambda: errors, timeout=15)
    assert rt.exists(b) and res.id in app._branches_loaded
    gen = app._gen
    rt.selection_set(r)
    _settle(root)
    assert app._gen == gen and app.cur_branch == "main" and ft.get_children() != ()
    app.quit()


def test_git_refresh_branches_ignores_stale_result(root, tmp_path, monkeypatch):
    """先に始めた取得が後から終わっても、新しい一覧を上書きしない。"""
    import threading

    from xviewer import gitrepo

    w = _make_git_repo(tmp_path)
    app, res = _git_app_on_branch(root, w, "main")
    rt = app.res_tree
    release = threading.Event()
    results = iter([("slow", ["main"]), ("fast", ["main", "dev"])])

    def branches(self):
        kind, names = next(results)
        if kind == "slow":
            release.wait(5)
        return names

    monkeypatch.setattr(gitrepo.Repo, "branches", branches)
    app.refresh_branches(res)  # 古い一覧 (main だけ) を遅れて返す
    _settle(root)
    app.refresh_branches(res)
    assert _pump(root, lambda: rt.exists(f"b:{res.id}:dev"), timeout=15)
    release.set()
    assert _pump(root, lambda: app._busy == 0, timeout=15)
    root.update()
    assert rt.exists(f"b:{res.id}:dev")
    app.quit()


def test_res_menu_only_on_git_row(root, tmp_path, monkeypatch):
    """右クリックのメニューは git リソースの行だけに出る。選択は動かない。"""
    from types import SimpleNamespace

    from xviewer.app import App

    w = _make_git_repo(tmp_path)
    loc = tmp_path / "loc"
    loc.mkdir()
    cfg = Config()
    local = Resource(type="local", name="l", path=str(loc))
    res = Resource(type="git", url=w.as_uri())
    cfg.add(local)
    cfg.add(res)
    cfg.location(res.id).branch = "main"
    app = App(root, cfg)
    rt = app.res_tree
    r, b, lr = "r:" + res.id, f"b:{res.id}:main", "r:" + local.id

    rt.selection_set(r)
    assert _pump(root, lambda: rt.selection() == (b,) and app.file_tree.get_children() != (), timeout=15)
    _settle(root)
    root.update()

    popups = []
    monkeypatch.setattr(app.res_menu, "tk_popup", lambda x, y: popups.append((x, y)))
    refreshed = []
    monkeypatch.setattr(app, "refresh_branches", lambda rs: refreshed.append(rs))

    # withdraw 中は Treeview の高さが 1 で bbox が空になるので、y から行への対応を差し替える
    rows = {100 + 20 * i: iid for i, iid in enumerate([lr, r, b])}
    monkeypatch.setattr(rt, "identify_row", lambda y: rows.get(y, ""))

    def click(iid):
        y = next(k for k, v in rows.items() if v == iid)
        app._on_res_menu(SimpleNamespace(x_root=10, y_root=20, y=y))

    click(lr)
    click(b)
    app._on_res_menu(SimpleNamespace(x_root=10, y_root=20, y=0))  # 空き領域
    assert popups == []
    click(r)
    assert popups == [(10, 20)]
    assert rt.selection() == (b,)
    app.res_menu.invoke(0)
    assert refreshed == [res]
    app.quit()


def test_git_branch_list_without_view_f5(root, tmp_path):
    """ブランチを選ぶ前の F5 は、これまでどおりブランチ一覧も取り直す。"""
    from xviewer.app import App

    w = _make_git_repo(tmp_path)
    cfg = Config()
    res = Resource(type="git", url=w.as_uri())
    cfg.add(res)
    app = App(root, cfg)
    rt = app.res_tree
    r = "r:" + res.id
    rt.selection_set(r)
    assert _pump(root, lambda: rt.exists(f"b:{res.id}:main"), timeout=15)
    _settle(root)

    _git(w, "branch", "dev")
    app.refresh()
    assert _pump(root, lambda: rt.exists(f"b:{res.id}:dev"), timeout=15)
    app.quit()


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


def _make_app(root, monkeypatch, appearance, system_dark=False):
    """外観を指定して App を作る。OS の判定は差し替える (環境の gsettings に左右されない)。"""
    from xviewer import app as appmod

    state = {"dark": system_dark}
    monkeypatch.setattr(appmod, "system_prefers_dark", lambda: state["dark"])
    cfg = Config()
    cfg.appearance = appearance
    return appmod.App(root, cfg), state


def test_appearance_dark_at_start(root, monkeypatch):
    from tkinter import ttk

    from xviewer.appearance import DARK

    app, _ = _make_app(root, monkeypatch, "dark")
    assert app.dark is True
    style = ttk.Style(root)
    assert style.theme_use() == "clam"
    assert style.lookup("Treeview", "background") == DARK["bg"]
    app.quit()


def test_set_appearance_light(root, monkeypatch):
    from tkinter import ttk

    from xviewer.appearance import LIGHT

    app, _ = _make_app(root, monkeypatch, "dark")
    app.set_appearance("light")
    style = ttk.Style(root)
    assert app.dark is False
    assert app.cfg.appearance == "light"
    assert style.lookup("Treeview", "background") == LIGHT["bg"]
    assert style.theme_use() == "clam"
    app.quit()


def test_follow_system_appearance(root, monkeypatch):
    from xviewer import app as appmod

    monkeypatch.setattr(appmod, "APPEARANCE_POLL_MS", 50)
    app, state = _make_app(root, monkeypatch, "system", system_dark=False)
    assert app.dark is False
    state["dark"] = True
    if app._appearance_job:
        root.after_cancel(app._appearance_job)
    app._appearance_tick()
    assert _pump(root, lambda: app.dark is True)
    assert app._busy == 0
    # 外観を固定すると追従しない
    app.set_appearance("light")
    assert app.dark is False
    app._on_system_dark(True)
    assert app.dark is False
    app.quit()


def test_appearance_menu(root, monkeypatch):
    from xviewer.appearance import APPEARANCE_LABELS, APPEARANCES

    app, _ = _make_app(root, monkeypatch, "system")
    def entries(menu):
        """(ラベル, 項目の番号) の一覧。ティアオフやセパレータは除く。"""
        return [(menu.entrycget(i, "label"), i) for i in range(menu.index("end") + 1)
                if menu.type(i) not in ("tearoff", "separator")]

    bar = root.nametowidget(root.cget("menu"))
    top = dict(entries(bar))
    view = root.nametowidget(bar.entrycget(top["表示"], "menu"))
    vitems = dict(entries(view))
    assert "外観" in vitems
    sub = root.nametowidget(view.entrycget(vitems["外観"], "menu"))
    assert [label for label, _ in entries(sub)] == [APPEARANCE_LABELS[a] for a in APPEARANCES]
    app.quit()


def test_markdown_line_numbers_menu(root, monkeypatch):
    app, _ = _make_app(root, monkeypatch, "system")
    saved = []
    monkeypatch.setattr(app, "_schedule_save", lambda: saved.append(1))
    bar = root.nametowidget(root.cget("menu"))
    top = {bar.entrycget(i, "label"): i for i in range(bar.index("end") + 1)
           if bar.type(i) == "cascade"}
    view = root.nametowidget(bar.entrycget(top["表示"], "menu"))
    idx = [i for i in range(view.index("end") + 1)
           if view.type(i) == "checkbutton"
           and view.entrycget(i, "label") == "Markdown に行番号を付ける"]
    assert len(idx) == 1
    assert app.cfg.markdown_line_numbers is True and app.var_md_ln.get() is True
    view.invoke(idx[0])
    assert app.cfg.markdown_line_numbers is False and saved == [1]
    view.invoke(idx[0])
    assert app.cfg.markdown_line_numbers is True and saved == [1, 1]
    app.quit()


def test_markdown_html_menu(root, monkeypatch):
    app, _ = _make_app(root, monkeypatch, "system")
    saved = []
    monkeypatch.setattr(app, "_schedule_save", lambda: saved.append(1))
    bar = root.nametowidget(root.cget("menu"))
    top = {bar.entrycget(i, "label"): i for i in range(bar.index("end") + 1)
           if bar.type(i) == "cascade"}
    view = root.nametowidget(bar.entrycget(top["表示"], "menu"))
    sub = [i for i in range(view.index("end") + 1)
           if view.type(i) == "cascade" and view.entrycget(i, "label") == "Markdown の HTML タグ"]
    assert len(sub) == 1
    menu = root.nametowidget(view.entrycget(sub[0], "menu"))
    idx = {menu.entrycget(i, "label"): i for i in range(menu.index("end") + 1)
           if menu.type(i) == "radiobutton"}
    assert list(idx) == ["テキスト表示", "安全なタグのみHTML表示", "全てのタグをHTML表示(危険)"]
    assert app.cfg.markdown_html == "safe" and app.var_md_html.get() == "safe"
    menu.invoke(idx["全てのタグをHTML表示(危険)"])
    assert app.cfg.markdown_html == "raw" and saved == [1]
    menu.invoke(idx["テキスト表示"])
    assert app.cfg.markdown_html == "text" and saved == [1, 1]
    menu.invoke(idx["安全なタグのみHTML表示"])
    assert app.cfg.markdown_html == "safe" and saved == [1, 1, 1]
    app.quit()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows 以外の動作")
def test_title_bar_dark_noop_off_windows(root):
    from xviewer.app import set_title_bar_dark

    assert set_title_bar_dark(root, True) is False


def test_menu_colors():
    """ダークでもメニューの印 (selectcolor) が見え、Windows では OS の色のままにする。"""
    from xviewer.app import WINDOWS_MENU_COLORS, menu_colors
    from xviewer.appearance import DARK

    c = menu_colors(DARK, windows=False)
    assert c["bg"] == DARK["bar_bg"] and c["selectcolor"] == DARK["bar_fg"]
    assert menu_colors(DARK, windows=True) == WINDOWS_MENU_COLORS


@pytest.mark.skipif(sys.platform == "win32", reason="Windows 以外の動作")
def test_menu_indicator_visible_in_dark(root, monkeypatch):
    from xviewer.appearance import DARK, LIGHT

    app, _ = _make_app(root, monkeypatch, "dark")
    for m in app.menus:
        assert str(m.cget("selectcolor")) == DARK["bar_fg"]
    app.set_appearance("light")
    assert all(str(m.cget("selectcolor")) == LIGHT["bar_fg"] for m in app.menus)
    app.quit()


def test_system_check_failure_keeps_appearance(root, monkeypatch):
    """追従中に OS の判定が一時的に失敗 (None) しても、ダークからライトに戻さない。"""
    app, _ = _make_app(root, monkeypatch, "system", system_dark=True)
    assert app.dark is True
    app._on_system_dark(None)
    assert app.dark is True
    app.quit()


def test_choose_system_does_not_block(root, monkeypatch):
    """「システムに合わせる」を選んでも Tk のスレッドで判定を待たず、別スレッドの結果で追従する。"""
    import threading

    from xviewer import app as appmod

    app, state = _make_app(root, monkeypatch, "light", system_dark=True)
    assert app.dark is False
    calls = []
    main = threading.current_thread()

    def check():
        calls.append(threading.current_thread() is main)
        return state["dark"]

    monkeypatch.setattr(appmod, "system_prefers_dark", check)
    monkeypatch.setattr(appmod, "APPEARANCE_POLL_MS", 50)
    app.set_appearance("system")
    assert app.dark is True  # 起動時に取れた値 (True) ですぐに切り替わる
    state["dark"] = False
    assert _pump(root, lambda: app.dark is False)
    assert calls and not any(calls)  # 判定はすべて別スレッド
    app.quit()
