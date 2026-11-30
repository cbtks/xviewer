"""メインウィンドウ。

左: リソース一覧 (git リポジトリは開くとブランチ一覧)
右: 選んだリソース / ブランチのフォルダ・ファイルのツリー

ssh / git の処理は時間がかかるので別スレッドで実行し、結果はキュー経由で Tk のスレッドへ戻す。
"""

from __future__ import annotations

import os
import queue
import sys
import threading
import tkinter as tk
import traceback
from tkinter import messagebox, simpledialog, ttk

from . import __version__, backends, gitrepo, opener
from .appearance import (APPEARANCE_LABELS, APPEARANCES, normalize_appearance, palette, resolve_dark,
                         system_prefers_dark)
from .config import Config, Resource, normalize_markdown_html
from .dialogs import ResourceDialog
from .proc import BackendError, Interaction

DUMMY = "\x1fdummy"
APPEARANCE_POLL_MS = 2000  # 「システムに合わせる」のときに OS の明暗を見直す間隔
KIND_LABEL = {"local": "ローカル", "ssh": "SSH"}
# 「Markdown の HTML タグ」メニューの (ラベル, 値)。値は config.MARKDOWN_HTML_MODES と揃える
MD_HTML_CHOICES = (("テキスト表示", "text"),
                   ("安全なタグのみHTML表示", "safe"),
                   ("全てのタグをHTML表示(危険)", "raw"))


def _make_icon(master, kind: str) -> tk.PhotoImage:
    """16x16 の簡単なアイコン (画像ファイルを持たずに済ませる)。"""
    img = tk.PhotoImage(master=master, width=16, height=16)
    if kind == "folder":
        img.put("#c99a2e", to=(1, 3, 7, 5))
        img.put("#e8b84a", to=(1, 5, 15, 14))
        img.put("#f3cd70", to=(2, 6, 14, 13))
    elif kind == "file":
        img.put("#8a8f98", to=(3, 1, 13, 15))
        img.put("#ffffff", to=(4, 2, 12, 14))
        for y in (5, 8, 11):
            img.put("#9aa3ad", to=(5, y, 11, y + 1))
    elif kind == "markdown":
        img.put("#4a77c4", to=(3, 1, 13, 15))
        img.put("#ffffff", to=(4, 2, 12, 14))
        for y in (5, 8, 11):
            img.put("#4a77c4", to=(5, y, 11, y + 1))
    elif kind == "branch":
        img.put("#5b9a5b", to=(4, 2, 6, 14))
        img.put("#5b9a5b", to=(10, 2, 12, 8))
        img.put("#5b9a5b", to=(6, 8, 12, 10))
    elif kind == "repo":
        img.put("#d0582c", to=(2, 2, 14, 14))
        img.put("#ffffff", to=(5, 5, 11, 11))
        img.put("#d0582c", to=(7, 7, 9, 9))
    elif kind == "remote":
        img.put("#4a85c5", to=(1, 2, 15, 11))
        img.put("#cfe2f7", to=(2, 3, 14, 10))
        img.put("#4a85c5", to=(6, 11, 10, 13))
        img.put("#4a85c5", to=(3, 13, 13, 14))
    elif kind == "special":
        img.put("#999999", to=(3, 3, 13, 13))
    return img


def apply_ttk_style(root, pal: dict):
    """ttk と classic ウィジェットに配色を適用する。ライトもダークも clam (再配色できるテーマ) を使う。"""
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")
    style.configure(".", background=pal["bar_bg"], foreground=pal["bar_fg"],
                    bordercolor=pal["border"], troughcolor=pal["trough"],
                    selectbackground=pal["sel_bg"], selectforeground=pal["fg"],
                    insertcolor=pal["cursor"], fieldbackground=pal["entry_bg"])
    for name in ("TFrame", "TLabel", "TPanedwindow", "TRadiobutton"):
        style.configure(name, background=pal["bar_bg"])
    style.configure("TLabel", foreground=pal["bar_fg"])
    style.configure("TRadiobutton", foreground=pal["bar_fg"])
    style.map("TRadiobutton", background=[("active", pal["bar_bg"])],
              foreground=[("active", pal["bar_fg"])])
    style.configure("Hint.TLabel", foreground=pal["hint_fg"])
    style.configure("TEntry", fieldbackground=pal["entry_bg"], foreground=pal["fg"],
                    insertcolor=pal["cursor"], bordercolor=pal["border"])
    style.map("TEntry", fieldbackground=[("readonly", pal["entry_bg"]), ("disabled", pal["entry_bg"])],
              foreground=[("readonly", pal["fg"]), ("disabled", pal["fg"])])
    # padding は clam の既定 (5) のまま。memo の (14, 4) だと「追加」「↑」などの幅が広がる
    style.configure("TButton", background=pal["tab_bg"], foreground=pal["bar_fg"],
                    bordercolor=pal["border"], lightcolor=pal["tab_bg"], darkcolor=pal["tab_bg"],
                    focuscolor=pal["cursor"], padding=5)
    style.map("TButton", background=[("active", pal["close_hot_bg"]), ("pressed", pal["close_hot_bg"])],
              foreground=[("active", pal["close_hot_fg"])],
              bordercolor=[("focus", pal["cursor"])])
    style.configure("Treeview", background=pal["bg"], fieldbackground=pal["bg"], foreground=pal["fg"],
                    bordercolor=pal["border"], lightcolor=pal["bg"], darkcolor=pal["bg"])
    style.map("Treeview", background=[("selected", pal["sel_bg"])], foreground=[("selected", pal["fg"])])
    style.configure("Vertical.TScrollbar", background=pal["scroll"], troughcolor=pal["trough"],
                    bordercolor=pal["trough"], lightcolor=pal["scroll"], darkcolor=pal["scroll"],
                    arrowcolor=pal["bar_fg"], relief="flat")
    style.map("Vertical.TScrollbar", background=[("active", pal["scroll_active"])],
              lightcolor=[("active", pal["scroll_active"])], darkcolor=[("active", pal["scroll_active"])])
    # Toplevel、simpledialog、Linux の messagebox などの classic ウィジェット
    root.tk_setPalette(background=pal["bar_bg"], foreground=pal["bar_fg"],
                       activeBackground=pal["close_hot_bg"], activeForeground=pal["close_hot_fg"],
                       selectBackground=pal["sel_bg"], selectForeground=pal["fg"],
                       highlightBackground=pal["bar_bg"], insertBackground=pal["cursor"])
    return style


# Windows のメニューの色 (OS の配色)。tk_setPalette で塗られたプルダウンを元に戻すのに使う
WINDOWS_MENU_COLORS = {"bg": "SystemMenu", "fg": "SystemMenuText",
                       "activebackground": "SystemHighlight", "activeforeground": "SystemHighlightText",
                       "selectcolor": "SystemMenuText"}


def menu_colors(pal: dict, windows: bool) -> dict:
    """メニュー (tk.Menu) に当てる色。

    Windows のメニュー バーは OS が描くので配色を変えられない。プルダウンだけ暗くすると
    ちぐはぐになるので、memo と同じく OS の色のままにする。
    それ以外では配色に合わせる。selectcolor はラジオボタン・チェックボタンの印の色
    (既定の黒のままだとダークで見えない)。
    """
    if windows:
        return dict(WINDOWS_MENU_COLORS)
    return {"bg": pal["bar_bg"], "fg": pal["bar_fg"], "activebackground": pal["sel_bg"],
            "activeforeground": pal["fg"], "selectcolor": pal["bar_fg"]}


def set_title_bar_dark(root, dark: bool) -> bool:
    """Windows のタイトルバーを暗く / 明るくする (DWMWA_USE_IMMERSIVE_DARK_MODE)。

    Windows 以外では何もしない。成功したら True。
    """
    if sys.platform != "win32":
        return False
    import ctypes

    try:
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        value = ctypes.c_int(1 if dark else 0)
        # 20 は Windows 10 20H1 以降。それ以前の 1809〜1903 は 19
        for attr in (20, 19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(value), 4) == 0:
                return True
    except (AttributeError, OSError):
        pass
    return False


class App:
    def __init__(self, root: tk.Tk, cfg: Config):
        self.root = root
        self.cfg = cfg
        self._q: queue.Queue = queue.Queue()
        self._busy = 0
        self._gen = 0  # 右側の表示を切り替えるたびに増やす。古い非同期結果を捨てるため
        self._save_job = None
        self.view = None
        self.cur_res: Resource | None = None
        self.cur_branch = ""
        self._branches_loaded: set[str] = set()
        self._branch_seq: dict[str, int] = {}  # リソースごとのブランチ一覧の取得の通し番号。古い結果で上書きしないため
        self._res_sel_rid: str | None = None  # リソース一覧で直前に選んだ項目のリソース id。同じ git リソースへ戻ったときに開き直さないため
        self.dark = False
        self.palette = palette(False)
        self.menus: list[tk.Menu] = []  # 配色を当て直すメニュー (メニューバー、各カスケード、右クリック)
        self._status_error = False
        # 外観の追従用。_q / _busy / _gen とは別にする (「読み込み中」の表示や表示の世代に影響させない)
        self._appearance_q: queue.Queue = queue.Queue()
        self._appearance_checking = False
        self._appearance_job = None
        self._system_dark = None  # 最後に取れた OS の明暗 (True / False)。取れていなければ None

        root.title("xviewer")
        root.geometry(cfg.geometry or "1000x650")
        root.protocol("WM_DELETE_WINDOW", self.quit)
        self.icons = {k: _make_icon(root, k) for k in
                      ("folder", "file", "markdown", "branch", "repo", "remote", "special")}
        self.var_hidden = tk.BooleanVar(value=cfg.show_hidden)
        self.var_md_ln = tk.BooleanVar(value=cfg.markdown_line_numbers)
        self.var_md_html = tk.StringVar(value=cfg.markdown_html)
        self.var_status = tk.StringVar(value="準備完了")
        self.var_location = tk.StringVar(value="")
        self.var_appearance = tk.StringVar(value=cfg.appearance)

        self._build_menu()
        # 起動時の判定だけは Tk のスレッドで待つ (普通は数十ミリ秒。以後は _appearance_tick が別スレッドで調べる)
        self._system_dark = system_prefers_dark()
        self._apply_dark(resolve_dark(cfg.appearance, self._system_dark))
        self._build_body()
        self._populate_resources()
        self.root.after(50, self._poll)
        self._appearance_job = self.root.after(APPEARANCE_POLL_MS, self._appearance_tick)

    # ================================================================ 画面
    def _build_menu(self):
        m = tk.Menu(self.root)
        self.menus = [m]
        fm = tk.Menu(m, tearoff=False)
        fm.add_command(label="リソースを追加...", command=self.add_resource, accelerator="Ctrl+N")
        fm.add_command(label="リソースを編集...", command=self.edit_resource)
        fm.add_command(label="リソースを削除", command=self.remove_resource)
        fm.add_separator()
        fm.add_command(label="終了", command=self.quit, accelerator="Ctrl+Q")
        m.add_cascade(label="ファイル", menu=fm)

        vm = tk.Menu(m, tearoff=False)
        vm.add_command(label="再読み込み", command=self.refresh, accelerator="F5")
        vm.add_checkbutton(label="隠しファイルを表示", variable=self.var_hidden, command=self._toggle_hidden)
        vm.add_checkbutton(label="Markdown に行番号を付ける", variable=self.var_md_ln, command=self._toggle_md_line_numbers)
        htm = tk.Menu(vm, tearoff=False)
        for label, value in MD_HTML_CHOICES:
            htm.add_radiobutton(label=label, value=value, variable=self.var_md_html,
                                command=self._on_md_html)
        vm.add_cascade(label="Markdown の HTML タグ", menu=htm)
        vm.add_separator()
        am = tk.Menu(vm, tearoff=False)
        for a in APPEARANCES:
            am.add_radiobutton(label=APPEARANCE_LABELS[a], value=a, variable=self.var_appearance,
                               command=self._on_appearance)
        vm.add_cascade(label="外観", menu=am)
        m.add_cascade(label="表示", menu=vm)

        sm = tk.Menu(m, tearoff=False)
        sm.add_command(label="テキストを開くコマンド...", command=self._set_memo_command)
        m.add_cascade(label="設定", menu=sm)

        hm = tk.Menu(m, tearoff=False)
        hm.add_command(label="xviewer について", command=lambda: messagebox.showinfo(
            "xviewer", f"xviewer {__version__}\nローカル / SSH / git リポジトリのファイルビューア", parent=self.root))
        m.add_cascade(label="ヘルプ", menu=hm)
        self.menus += [fm, vm, htm, am, sm, hm]
        self.root.config(menu=m)

        self.root.bind_all("<Control-n>", lambda e: self.add_resource())
        self.root.bind_all("<Control-q>", lambda e: self.quit())
        self.root.bind_all("<F5>", lambda e: self.refresh())

    def _build_body(self):
        self.paned = ttk.PanedWindow(self.root, orient="horizontal")
        self.paned.pack(fill="both", expand=True)

        # ---- 左: リソース ----
        left = ttk.Frame(self.paned)
        bar = ttk.Frame(left)
        bar.pack(fill="x", padx=2, pady=2)
        for text, cmd in (("追加", self.add_resource), ("編集", self.edit_resource),
                          ("削除", self.remove_resource), ("↑", lambda: self.move_resource(-1)),
                          ("↓", lambda: self.move_resource(1))):
            ttk.Button(bar, text=text, command=cmd, width=4 if len(text) == 1 else 5).pack(side="left", padx=1)
        self.res_tree = ttk.Treeview(left, show="tree", columns=("kind",), selectmode="browse")
        self.res_tree.column("#0", width=200, stretch=True)
        self.res_tree.column("kind", width=95, stretch=False, anchor="w")
        sb = ttk.Scrollbar(left, orient="vertical", command=self.res_tree.yview)
        self.res_tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.res_tree.pack(fill="both", expand=True)
        self.res_tree.bind("<<TreeviewSelect>>", self._on_res_select)
        self.res_tree.bind("<<TreeviewOpen>>", self._on_res_open)
        self.res_tree.bind("<Double-1>", self._on_res_double)
        self.res_tree.bind("<Button-3>", self._on_res_menu)
        self.paned.add(left, weight=1)

        # ---- 右: ファイル ----
        right = ttk.Frame(self.paned)
        ttk.Label(right, textvariable=self.var_location, anchor="w", padding=(4, 3)).pack(fill="x")
        self.file_tree = ttk.Treeview(right, show="tree", selectmode="browse")
        sb2 = ttk.Scrollbar(right, orient="vertical", command=self.file_tree.yview)
        self.file_tree.configure(yscrollcommand=sb2.set)
        sb2.pack(side="right", fill="y")
        self.file_tree.pack(fill="both", expand=True)
        self.file_tree.bind("<<TreeviewOpen>>", self._on_file_open_node)
        self.file_tree.bind("<<TreeviewSelect>>", self._on_file_select)
        self.file_tree.bind("<Double-1>", self._on_file_double)
        self.file_tree.bind("<Return>", lambda e: self._open_selected())
        self.file_tree.bind("<Button-3>", self._on_file_menu)
        self.paned.add(right, weight=3)

        self.file_menu = tk.Menu(self.root, tearoff=False)
        self.file_menu.add_command(label="開く", command=self._open_selected)
        self.file_menu.add_command(label="パスをコピー", command=self._copy_path)
        self.menus.append(self.file_menu)
        self.res_menu = tk.Menu(self.root, tearoff=False)
        self.res_menu.add_command(label="ブランチ一覧を更新")
        self.menus.append(self.res_menu)
        self._color_menus()

        status = ttk.Label(self.root, textvariable=self.var_status, anchor="w", relief="sunken", padding=(4, 1))
        status.pack(fill="x", side="bottom")
        self.status_label = status
        if self.cfg.sash:
            self.root.after(100, lambda: self._set_sash(self.cfg.sash))

    def _set_sash(self, pos: int):
        try:
            self.paned.sashpos(0, pos)
        except tk.TclError:
            pass

    # ================================================================ 外観
    def _on_appearance(self):
        self.set_appearance(self.var_appearance.get())

    def set_appearance(self, value):
        """外観 (system / light / dark) を切り替えて保存する。"""
        self.cfg.appearance = normalize_appearance(value)
        self.var_appearance.set(self.cfg.appearance)
        # OS の判定は Tk のスレッドで待たない。最後に取れた値で切り替え、すぐに別スレッドで調べ直す
        self._apply_dark(resolve_dark(self.cfg.appearance, self._system_dark))
        self._schedule_save()
        if self.cfg.appearance == "system":
            if self._appearance_job:
                self.root.after_cancel(self._appearance_job)
            self._appearance_tick()

    def _color_menus(self):
        """メニューに配色を当てる。"""
        colors = menu_colors(self.palette, sys.platform == "win32")
        for m in self.menus:
            m.configure(**colors)

    def _apply_dark(self, dark: bool):
        self.dark = bool(dark)
        self.palette = pal = palette(self.dark)
        self.root.configure(bg=pal["bar_bg"])
        apply_ttk_style(self.root, pal)
        # apply_ttk_style の tk_setPalette はメニューも塗り直すので、必ずその後でメニューの色を当てる
        self._color_menus()
        set_title_bar_dark(self.root, self.dark)
        if self._status_error and hasattr(self, "status_label"):
            self.status_label.configure(foreground=pal["error_fg"])

    def _appearance_tick(self):
        """2 秒ごと。「システムに合わせる」のとき、OS の明暗を別スレッドで調べる (gsettings などは遅れうるため)。"""
        self._appearance_job = None
        try:
            if self.cfg.appearance == "system" and not self._appearance_checking:
                self._appearance_checking = True
                q = self._appearance_q

                def work():
                    q.put(system_prefers_dark())  # Tk には触らない。結果はキューで返す

                threading.Thread(target=work, daemon=True).start()
            self._drain_appearance()
            self._appearance_job = self.root.after(APPEARANCE_POLL_MS if not self._appearance_checking else 100,
                                                   self._appearance_tick)
        except tk.TclError:
            pass  # 終了後

    def _drain_appearance(self):
        try:
            value = self._appearance_q.get_nowait()
        except queue.Empty:
            return
        self._appearance_checking = False
        self._on_system_dark(value)

    def _on_system_dark(self, value):
        """判定結果 (True / False / None) を受け取る。Tk のスレッドで呼ぶ。"""
        if value is None:
            return  # 一時的に判定できなかった (gsettings のタイムアウトなど)。今の外観を保つ
        self._system_dark = bool(value)
        if self.cfg.appearance != "system":
            return  # 判定中に利用者が選び直した
        dark = resolve_dark("system", value)
        if dark != self.dark:
            self._apply_dark(dark)

    # ================================================================ 非同期
    def _async(self, func, ok, err=None, gen: int | None = None):
        """func を別スレッドで実行し、結果を ok(結果) / err(メッセージ) として Tk のスレッドで呼ぶ。
        gen を渡すと、その間に表示が切り替わっていた場合は結果を捨てる。"""
        self._busy += 1
        self._update_busy()

        def retry():
            self._async(func, ok, err, gen)

        def work():
            try:
                self._q.put((ok, func(), gen, True, None))
            except Interaction as e:
                self._q.put((None, e, gen, False, retry))
            except BackendError as e:
                self._q.put((err, str(e), gen, False, None))
            except Exception as e:  # 想定外の失敗も GUI へ伝える
                traceback.print_exc()
                self._q.put((err, f"{type(e).__name__}: {e}", gen, False, None))

        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        try:
            while True:
                try:
                    cb, value, gen, success, retry = self._q.get_nowait()
                except queue.Empty:
                    break
                self._busy -= 1
                self._update_busy()
                if gen is not None and gen != self._gen:
                    continue
                # 1 つのコールバックの失敗で、以降の結果の受け取りを止めない
                try:
                    if retry:
                        self._interact(value, retry)
                    elif cb:
                        cb(value)
                    elif not success:
                        self._show_error(value)
                except Exception as e:
                    traceback.print_exc()
                    try:
                        self._show_error(f"内部エラー: {type(e).__name__}: {e}")
                    except Exception:
                        traceback.print_exc()
        finally:
            try:
                self.root.after(50, self._poll)
            except tk.TclError:
                pass  # 終了後

    def _interact(self, exc: Interaction, retry):
        """パスワード入力やホスト鍵の確認を利用者に尋ね、了承されたら処理をやり直す。"""
        from . import sshconn  # paramiko がある場合だけここへ来る

        if isinstance(exc, sshconn.UnknownHostKey):
            ok = messagebox.askyesno(
                "ホスト鍵の確認",
                f"{exc.hostname} のホスト鍵は未登録です。\n\n{exc.key.get_name()}\n{exc.fingerprint}\n\n"
                "この鍵を信頼して接続しますか?\n(xviewer の known_hosts に記録します)",
                icon="warning", parent=self.root)
            if not ok:
                self._status("接続を取りやめました", error=True)
                return
            try:
                sshconn.accept_host_key(exc.hostname, exc.key)
            except OSError as e:
                return self._show_error(f"known_hosts に書けません: {e}")
            retry()
        elif isinstance(exc, sshconn.NeedPassword):
            prompt = (f"{exc.user}@{exc.host}\n" + ("パスワードが違います。もう一度入力してください:" if exc.retry
                                                    else "鍵で認証できませんでした。パスワード (または鍵のパスフレーズ):"))
            pw = simpledialog.askstring("SSH 認証", prompt, show="*", parent=self.root)
            if pw is None:
                self._status("接続を取りやめました", error=True)
                return
            sshconn.set_password(exc.res_id, pw)
            retry()
        else:
            self._show_error(str(exc))

    def _update_busy(self):
        cursor = "watch" if self._busy > 0 else ""
        for w in (self.root, self.res_tree, self.file_tree):
            try:
                w.configure(cursor=cursor)
            except tk.TclError:
                pass
        if self._busy > 0:
            self._status("読み込み中...")

    def _status(self, msg: str, error: bool = False):
        self.var_status.set(msg)
        self._status_error = error
        self.status_label.configure(foreground=self.palette["error_fg"] if error else "")

    def _show_error(self, msg: str):
        self._status(msg.splitlines()[0] if msg else "エラー", error=True)
        messagebox.showerror("xviewer", msg, parent=self.root)

    # ================================================================ リソース一覧
    def _populate_resources(self, select: str | None = None):
        t = self.res_tree
        t.delete(*t.get_children())
        self._branches_loaded.clear()
        self._res_sel_rid = None
        for r in self.cfg.resources:
            iid = "r:" + r.id
            if r.type == "git":
                info = gitrepo.parse_url(r.url)
                t.insert("", "end", iid=iid, text=" " + r.display_name(), image=self.icons["repo"],
                         values=(info.label(),))
                t.insert(iid, "end", iid=iid + DUMMY, text="...")
            else:
                icon = self.icons["folder" if r.type == "local" else "remote"]
                t.insert("", "end", iid=iid, text=" " + r.display_name(), image=icon,
                         values=(KIND_LABEL[r.type],))
        if select and t.exists(select):
            t.selection_set(select)
            t.see(select)

    def _selected_resource(self) -> Resource | None:
        sel = self.res_tree.selection()
        if not sel:
            return None
        rid = sel[0][2:].split(":", 1)[0]
        return self.cfg.get(rid)

    def _on_res_select(self, _event=None):
        sel = self.res_tree.selection()
        if not sel:
            return
        iid = sel[0]
        rid = iid[2:].split(":", 1)[0]
        prev = self._res_sel_rid
        self._res_sel_rid = rid
        if iid.startswith("r:"):
            res = self.cfg.get(iid[2:])
            if not res:
                return
            if res.type == "git":
                if prev == rid and res.id in self._branches_loaded:
                    # Tk の ← キーとクリックは最後に選び直すので、同じリソースのままなら開閉も表示も触らない。
                    # ブランチ一覧の取得に失敗していたときは、選び直しで取り直す
                    return
                self._clear_view(f"{res.display_name()}  —  ブランチを選んでください")
                self.res_tree.item(iid, open=True)
                if res.id not in self._branches_loaded:
                    self._load_branches(res, restore=True)
                else:
                    self._select_remembered_branch(res)
            else:
                self.show_view(res)
        elif iid.startswith("b:"):
            rid, branch = iid[2:].split(":", 1)
            res = self.cfg.get(rid)
            if res:
                self.show_view(res, branch)

    def _on_res_open(self, _event=None):
        iid = self.res_tree.focus()
        if iid.startswith("r:"):
            res = self.cfg.get(iid[2:])
            if res and res.type == "git" and res.id not in self._branches_loaded:
                self._load_branches(res, restore=False)

    def _on_res_double(self, event):
        if self.res_tree.identify_row(event.y) == "":
            self.add_resource()

    def _load_branches(self, res: Resource, restore: bool):
        repo = gitrepo.Repo(res.url)
        self._branches_loaded.add(res.id)
        seq = self._branch_seq[res.id] = self._branch_seq.get(res.id, 0) + 1

        def ok(branches):
            iid = "r:" + res.id
            if seq != self._branch_seq.get(res.id) or not self.res_tree.exists(iid):
                return  # あとから始めた取得がある (古い一覧で上書きしない)
            keep = self._set_branches(res, branches)
            self.res_tree.item(iid, open=True)
            self._status(f"{res.display_name()}: ブランチ {len(branches)} 件")
            if keep:
                self._status(f"ブランチ {keep} はリモートにありません (表示は前回の内容です)", error=True)
            if restore:
                self._select_remembered_branch(res)

        def err(msg):
            if seq != self._branch_seq.get(res.id):
                return
            iid = "r:" + res.id
            if not (self.res_tree.exists(iid)
                    and any(c.startswith("b:") for c in self.res_tree.get_children(iid))):
                # 一覧がまだ無いときだけ未読み込みに戻す (選び直しで取り直す)。
                # 取り直しに失敗しただけなら前の一覧を残し、選び直しで表示を消さない
                self._branches_loaded.discard(res.id)
            self._show_error(f"ブランチ一覧を取得できません: {res.url}\n\n{msg}")

        self._async(repo.branches, ok, err)

    def _set_branches(self, res: Resource, branches: list[str]) -> str | None:
        """git リソースのブランチの行を差分で更新する。

        子を全部消して入れ直すと、選択中のブランチの行も消えて選択が外れ、<<TreeviewSelect>> が
        余計に起きる。同じ名前の行は残し、増えた行を入れ、消えた行だけ消し、move で並びを揃える
        (insert / move は選択も <<TreeviewSelect>> も動かさない)。
        表示中のブランチがリモートから消えていたときは、選択を外さないために行を
        「(リモートにありません)」を付けて末尾に残し、そのブランチ名を返す。無ければ None。
        """
        t = self.res_tree
        iid = "r:" + res.id
        if not t.exists(iid):
            return None
        keep = None
        if self.cur_res and self.cur_res.id == res.id and self.cur_branch and self.cur_branch not in branches:
            keep = self.cur_branch
        keep_iid = f"b:{res.id}:{keep}" if keep else None
        wanted = {f"b:{res.id}:{b}" for b in branches}
        for child in t.get_children(iid):
            if child not in wanted and child != keep_iid:
                t.delete(child)  # 読み込み前のダミーもここで消える
        for i, b in enumerate(branches):
            b_iid = f"b:{res.id}:{b}"
            if t.exists(b_iid):
                t.move(b_iid, iid, i)
                t.item(b_iid, text=" " + b, image=self.icons["branch"])  # 「リモートにありません」からの復活
            else:
                t.insert(iid, i, iid=b_iid, text=" " + b, image=self.icons["branch"])
        if keep:
            text = f" {keep} (リモートにありません)"
            if t.exists(keep_iid):
                t.move(keep_iid, iid, "end")
                t.item(keep_iid, text=text, image=self.icons["branch"])
            else:
                t.insert(iid, "end", iid=keep_iid, text=text, image=self.icons["branch"])
        return keep

    def refresh_branches(self, res: Resource):
        """ブランチ一覧だけを取り直す (右クリックのメニュー)。右の表示には触れない。"""
        if res.type != "git":
            return
        self._status(f"{res.display_name()}: ブランチ一覧を取得しています...")
        self._load_branches(res, restore=False)

    def _on_res_menu(self, event):
        """git リソースの行の右クリック。選択は移さない (右の表示を切り替えないため)。"""
        iid = self.res_tree.identify_row(event.y)
        if not iid.startswith("r:"):
            return
        res = self.cfg.get(iid[2:])
        if not res or res.type != "git":
            return
        self.res_menu.entryconfigure(0, command=lambda: self.refresh_branches(res))
        self.res_menu.tk_popup(event.x_root, event.y_root)

    def _select_remembered_branch(self, res: Resource):
        b = self.cfg.location(res.id).branch
        iid = f"b:{res.id}:{b}"
        if b and self.res_tree.exists(iid):
            self.res_tree.selection_set(iid)
            self.res_tree.see(iid)

    def add_resource(self):
        dlg = ResourceDialog(self.root)
        set_title_bar_dark(dlg, self.dark)
        self.root.wait_window(dlg)
        if dlg.result:
            self.cfg.add(dlg.result)
            self._save_now()
            self._populate_resources(select="r:" + dlg.result.id)

    def edit_resource(self):
        res = self._selected_resource()
        if not res:
            return
        dlg = ResourceDialog(self.root, res)
        set_title_bar_dark(dlg, self.dark)
        self.root.wait_window(dlg)
        if dlg.result:
            changed = (dlg.result.type, dlg.result.path, dlg.result.host, dlg.result.port, dlg.result.url) != (
                res.type, res.path, res.host, res.port, res.url)
            self.cfg.replace(dlg.result)
            if changed:
                self.cfg.locations.pop(res.id, None)
                if "xviewer.sshconn" in sys.modules:
                    sys.modules["xviewer.sshconn"].drop(res.id)
            self._save_now()
            self._clear_view("")
            self._populate_resources(select="r:" + res.id)

    def remove_resource(self):
        res = self._selected_resource()
        if not res:
            return
        if not messagebox.askyesno("確認", f"「{res.display_name()}」を一覧から削除しますか?\n"
                                   "(ファイルそのものは削除しません)", parent=self.root):
            return
        self.cfg.remove(res.id)
        self._save_now()
        self._clear_view("")
        self._populate_resources()

    def move_resource(self, delta: int):
        res = self._selected_resource()
        if not res:
            return
        self.cfg.move(res.id, delta)
        self._save_now()
        sel = self.res_tree.selection()[0]
        idx = self.res_tree.index("r:" + res.id)
        self.res_tree.move("r:" + res.id, "", max(0, idx + delta))
        self.res_tree.see(sel)

    # ================================================================ ファイル ツリー
    def _clear_view(self, label: str):
        self._gen += 1
        self.view = None
        self.cur_res = None
        self.cur_branch = ""
        self.file_tree.delete(*self.file_tree.get_children())
        self.var_location.set(label)

    def show_view(self, res: Resource, branch: str = "", *, restore_path: str | None = None):
        """リソース (git ならブランチ) の中身を右側に表示し、記憶していた位置まで開く。"""
        self._clear_view("")
        gen = self._gen
        try:
            self.view = backends.make_view(res, branch)
        except BackendError as e:
            return self._show_error(str(e))
        self.cur_res = res
        self.cur_branch = branch
        loc = self.cfg.location(res.id)
        if res.type == "git":
            loc.branch = branch
            self._schedule_save()
        target = loc.path if restore_path is None else restore_path
        self._update_location_label("")

        def ok(entries):
            self._fill("", "", entries)
            self._status(f"{self._title()}  ({len(entries)} 件)")
            if target:
                self._expand_to(target, gen)

        def err(msg):
            self._show_error(f"{self._title()} を読めません\n\n{msg}")

        view = self.view
        self._async(lambda: view.list_dir(""), ok, err, gen)

    def _title(self) -> str:
        if not self.cur_res:
            return ""
        name = self.cur_res.display_name()
        return f"{name} [{self.cur_branch}]" if self.cur_branch else name

    def _update_location_label(self, rel: str):
        self.var_location.set(f"{self._title()}  /{rel}")

    def _fill(self, parent: str, rel: str, entries):
        t = self.file_tree
        t.delete(*t.get_children(parent))
        for e in entries:
            if not self.var_hidden.get() and e.name.startswith("."):
                continue
            path = backends.join(rel, e.name)
            if e.is_dir:
                iid = "d:" + path
                t.insert(parent, "end", iid=iid, text=" " + e.name, image=self.icons["folder"])
                t.insert(iid, "end", iid=iid + DUMMY, text="...")
            else:
                if e.special:
                    icon = self.icons["special"]
                elif opener.is_markdown(e.name):
                    icon = self.icons["markdown"]
                else:
                    icon = self.icons["file"]
                t.insert(parent, "end", iid=("s:" if e.special else "f:") + path, text=" " + e.name, image=icon)

    def _load_dir(self, rel: str, then=None, quiet: bool = False):
        iid = "d:" + rel
        view, gen = self.view, self._gen
        if view is None:
            return

        def ok(entries):
            if self.file_tree.exists(iid):
                self._fill(iid, rel, entries)
                if then:
                    then()

        def err(msg):
            if self.file_tree.exists(iid + DUMMY):
                self.file_tree.item(iid + DUMMY, text="(読めません)")
            if quiet:
                self._status(f"/{rel}: {msg.splitlines()[0] if msg else ''}", error=True)
            else:
                self._show_error(f"/{rel} を読めません\n\n{msg}")

        self._async(lambda: view.list_dir(rel), ok, err, gen)

    def _expand_to(self, rel: str, gen: int):
        """記憶していたフォルダまで順に開いて選択する。途中で無くなっていたらそこで止める。"""
        parts = [p for p in rel.split("/") if p]

        def step(i: int):
            if gen != self._gen:
                return
            if i >= len(parts):
                iid = "d:" + "/".join(parts)
                if self.file_tree.exists(iid):
                    self.file_tree.selection_set(iid)
                    self.file_tree.focus(iid)
                    self.file_tree.see(iid)
                return
            sub = "/".join(parts[: i + 1])
            iid = "d:" + sub
            if not self.file_tree.exists(iid):
                # 途中までは開けた。そこを選んでおく
                if i > 0:
                    step_back = "d:" + "/".join(parts[:i])
                    self.file_tree.selection_set(step_back)
                    self.file_tree.see(step_back)
                return
            self.file_tree.item(iid, open=True)
            if self.file_tree.exists(iid + DUMMY):
                self._load_dir(sub, then=lambda: step(i + 1), quiet=True)
            else:
                step(i + 1)

        step(0)

    def _on_file_open_node(self, _event=None):
        iid = self.file_tree.focus()
        if iid.startswith("d:") and self.file_tree.exists(iid + DUMMY):
            self._load_dir(iid[2:])

    def _on_file_select(self, _event=None):
        sel = self.file_tree.selection()
        if not sel or not self.cur_res:
            return
        iid = sel[0]
        rel = iid[2:]
        folder = rel if iid.startswith("d:") else rel.rpartition("/")[0]
        self._update_location_label(rel)
        loc = self.cfg.location(self.cur_res.id)
        if loc.path != folder:
            loc.path = folder
            self._schedule_save()

    def _on_file_double(self, event):
        iid = self.file_tree.identify_row(event.y)
        if iid and not iid.startswith("d:"):
            self._open_item(iid)
            return "break"
        return None

    def _open_selected(self):
        sel = self.file_tree.selection()
        if not sel:
            return
        iid = sel[0]
        if iid.startswith("d:"):
            self.file_tree.item(iid, open=not self.file_tree.item(iid, "open"))
            if self.file_tree.item(iid, "open"):
                self.file_tree.focus(iid)
                self._on_file_open_node()
        else:
            self._open_item(iid)

    def _open_item(self, iid: str):
        if iid.startswith("s:"):
            self._status("サブモジュールは開けません", error=True)
            return
        if not iid.startswith("f:") or self.view is None:
            return
        rel = iid[2:]
        view = self.view
        memo = self.cfg.memo_command
        md_ln = self.cfg.markdown_line_numbers
        md_html = self.cfg.markdown_html
        name = rel.rpartition("/")[2]

        def work():
            path = view.fetch(rel)
            base = view.local_dir(rel.rpartition("/")[0])
            return opener.open_file(path, memo_command=memo, base_dir=base, md_line_numbers=md_ln,
                                    md_html=md_html)

        self._status(f"{name} を開いています...")
        self._async(work, lambda how: self._status(f"{name} を {how} で開きました"),
                    lambda msg: self._show_error(f"{name} を開けません\n\n{msg}"))

    def _on_file_menu(self, event):
        iid = self.file_tree.identify_row(event.y)
        if iid:
            self.file_tree.selection_set(iid)
            self.file_tree.focus(iid)
            self.file_menu.tk_popup(event.x_root, event.y_root)

    def _copy_path(self):
        sel = self.file_tree.selection()
        if sel:
            self.root.clipboard_clear()
            self.root.clipboard_append(sel[0][2:])

    def _current_folder(self) -> str:
        sel = self.file_tree.selection()
        if not sel:
            return self.cfg.location(self.cur_res.id).path if self.cur_res else ""
        rel = sel[0][2:]
        return rel if sel[0].startswith("d:") else rel.rpartition("/")[0]

    def refresh(self):
        res, branch = self.cur_res, self.cur_branch
        sel = self._selected_resource()
        if res is None:
            if sel and sel.type == "git":  # ブランチ一覧の再取得
                self._load_branches(sel, restore=False)
            return
        folder = self._current_folder()
        if res.type == "git":
            gitrepo.Repo(res.url).invalidate()
            view = backends.make_view(res, branch)
            # 取得中に別のリソースへ切り替えたら、結果を捨てて表示を戻さない
            self._async(lambda: view.repo.ensure_branch(branch, refresh=True),
                        lambda _: self.show_view(res, branch, restore_path=folder), gen=self._gen)
        else:
            self.show_view(res, branch, restore_path=folder)

    def _toggle_md_line_numbers(self):
        self.cfg.markdown_line_numbers = self.var_md_ln.get()
        self._schedule_save()

    def _on_md_html(self):
        # 確認のダイアログは出さない。次に開くファイルから反映される
        self.cfg.markdown_html = normalize_markdown_html(self.var_md_html.get())
        self._schedule_save()

    def _toggle_hidden(self):
        self.cfg.show_hidden = self.var_hidden.get()
        self._schedule_save()
        if self.cur_res:
            self.show_view(self.cur_res, self.cur_branch, restore_path=self._current_folder())

    def _set_memo_command(self):
        v = simpledialog.askstring(
            "テキストを開くコマンド",
            "テキストファイルを渡すコマンド ({file} がファイルに置き換わります。無ければ末尾に付けます)",
            initialvalue=self.cfg.memo_command, parent=self.root)
        if v is not None and v.strip():
            self.cfg.memo_command = v.strip()
            self._save_now()

    # ================================================================ 保存・終了
    def _schedule_save(self):
        if self._save_job:
            self.root.after_cancel(self._save_job)
        self._save_job = self.root.after(1000, self._save_now)

    def _save_now(self):
        self._save_job = None
        try:
            self.cfg.save()
        except OSError as e:
            self._status(f"設定を保存できません: {e}", error=True)

    def quit(self):
        try:
            self.cfg.geometry = self.root.geometry()
            self.cfg.sash = int(self.paned.sashpos(0))
        except tk.TclError:
            pass
        if self._save_job:
            self.root.after_cancel(self._save_job)
        if self._appearance_job:
            self.root.after_cancel(self._appearance_job)
            self._appearance_job = None
        self._save_now()
        if "xviewer.sshconn" in sys.modules:
            sys.modules["xviewer.sshconn"].close_all()
        self.root.destroy()


# ドックやタスクバーがウィンドウと .desktop ファイルを結び付けるためのクラス名。
# WM_CLASS は ("xviewer", "Xviewer") になる。
WM_CLASS = "xviewer"
ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")


def set_icon(root: tk.Tk) -> bool:
    """ウィンドウのアイコンを設定する。画像が無い・読めないときは何もせず False を返す。"""
    images = []
    for size in (256, 64, 48, 32, 16):
        path = os.path.join(ICON_DIR, f"xviewer-{size}.png")
        if os.path.isfile(path):
            try:
                images.append(tk.PhotoImage(master=root, file=path))
            except tk.TclError:
                pass
    if not images:
        return False
    root.iconphoto(True, *images)
    root._xviewer_icons = images  # PhotoImage が回収されないように持っておく
    return True


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in ("-h", "--help"):
        print("使い方: python -m xviewer\n設定ファイル: " + str(Config().path))
        return 0
    if argv and argv[0] in ("-V", "--version"):
        print(f"xviewer {__version__}")
        return 0
    cfg = Config().load()
    root = tk.Tk(className=WM_CLASS)
    set_icon(root)
    app = App(root, cfg)
    # ウィンドウを表示した後でないとタイトルバーの設定が効かない場合に備える
    root.after_idle(lambda: set_title_bar_dark(root, app.dark))
    root.mainloop()
    return 0
