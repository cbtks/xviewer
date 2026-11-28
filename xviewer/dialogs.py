"""リソースの追加・編集ダイアログ。"""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import gitrepo
from .config import Resource

TYPE_LABELS = {"local": "ローカル ディレクトリ", "ssh": "リモート ディレクトリ (SSH)", "git": "git リポジトリ"}


def default_name(res: Resource) -> str:
    if res.type == "local":
        p = os.path.normpath(os.path.expanduser(res.path))
        return os.path.basename(p) or p
    if res.type == "ssh":
        tail = res.path.rstrip("/").rsplit("/", 1)[-1] if res.path.strip("/~") else "~"
        return f"{res.host}:{tail}"
    return gitrepo.repo_name(res.url)


class ResourceDialog(tk.Toplevel):
    """結果は self.result (Resource または None)。"""

    def __init__(self, master, res: Resource | None = None):
        super().__init__(master)
        self.title("リソースの編集" if res else "リソースの追加")
        self.transient(master)
        self.resizable(True, False)
        self.result: Resource | None = None
        self._orig = res

        self.var_type = tk.StringVar(value=res.type if res else "local")
        self.var_name = tk.StringVar(value=res.name if res else "")
        self.var_path = tk.StringVar(value=res.path if res and res.type == "local" else "")
        self.var_host = tk.StringVar(value=res.host if res else "")
        self.var_port = tk.StringVar(value=res.port if res else "")
        self.var_rpath = tk.StringVar(value=res.path if res and res.type == "ssh" else "")
        self.var_url = tk.StringVar(value=res.url if res else "")
        self.var_info = tk.StringVar()

        body = ttk.Frame(self, padding=12)
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)

        ttk.Label(body, text="種別").grid(row=0, column=0, sticky="nw", pady=2)
        tf = ttk.Frame(body)
        tf.grid(row=0, column=1, columnspan=2, sticky="w")
        for t in ("local", "ssh", "git"):
            ttk.Radiobutton(tf, text=TYPE_LABELS[t], value=t, variable=self.var_type,
                            command=self._update_fields).pack(anchor="w")

        ttk.Label(body, text="表示名").grid(row=1, column=0, sticky="w", pady=2)
        ttk.Entry(body, textvariable=self.var_name, width=50).grid(row=1, column=1, columnspan=2, sticky="ew")
        ttk.Label(body, text="(空なら自動)", style="Hint.TLabel").grid(row=2, column=1, sticky="w")

        # local
        self.f_local = ttk.Frame(body)
        self.f_local.columnconfigure(1, weight=1)
        ttk.Label(self.f_local, text="フォルダ").grid(row=0, column=0, sticky="w")
        ttk.Entry(self.f_local, textvariable=self.var_path).grid(row=0, column=1, sticky="ew", padx=(8, 4))
        ttk.Button(self.f_local, text="参照...", command=self._browse).grid(row=0, column=2)

        # ssh
        self.f_ssh = ttk.Frame(body)
        self.f_ssh.columnconfigure(1, weight=1)
        ttk.Label(self.f_ssh, text="接続先").grid(row=0, column=0, sticky="w")
        ttk.Entry(self.f_ssh, textvariable=self.var_host).grid(row=0, column=1, sticky="ew", padx=(8, 0))
        ttk.Label(self.f_ssh, text="user@host または ~/.ssh/config の Host 名", style="Hint.TLabel").grid(
            row=1, column=1, sticky="w", padx=(8, 0))
        ttk.Label(self.f_ssh, text="ポート").grid(row=2, column=0, sticky="w")
        ttk.Entry(self.f_ssh, textvariable=self.var_port, width=8).grid(row=2, column=1, sticky="w", padx=(8, 0))
        ttk.Label(self.f_ssh, text="フォルダ").grid(row=3, column=0, sticky="w")
        ttk.Entry(self.f_ssh, textvariable=self.var_rpath).grid(row=3, column=1, sticky="ew", padx=(8, 0))
        ttk.Label(self.f_ssh, text="空なら ~ (ホーム)。鍵認証で接続できる必要があります",
                  style="Hint.TLabel").grid(row=4, column=1, sticky="w", padx=(8, 0))

        # git
        self.f_git = ttk.Frame(body)
        self.f_git.columnconfigure(1, weight=1)
        ttk.Label(self.f_git, text="URL").grid(row=0, column=0, sticky="w")
        ttk.Entry(self.f_git, textvariable=self.var_url).grid(row=0, column=1, sticky="ew", padx=(8, 0))
        ttk.Label(self.f_git, text="例: https://github.com/owner/repo.git / git@gitlab.com:group/repo.git",
                  style="Hint.TLabel").grid(row=1, column=1, sticky="w", padx=(8, 0))
        ttk.Label(self.f_git, textvariable=self.var_info).grid(row=2, column=1, sticky="w", padx=(8, 0))
        self.var_url.trace_add("write", lambda *_: self._update_info())

        btns = ttk.Frame(body)
        btns.grid(row=9, column=0, columnspan=3, sticky="e", pady=(12, 0))
        ttk.Button(btns, text="OK", command=self._ok, default="active").pack(side="left", padx=4)
        ttk.Button(btns, text="キャンセル", command=self.destroy).pack(side="left")

        self.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self.destroy())
        self._update_fields()
        self._update_info()
        self.minsize(560, 0)
        self.wait_visibility()
        self.grab_set()

    def _update_fields(self):
        for f in (self.f_local, self.f_ssh, self.f_git):
            f.grid_forget()
        f = {"local": self.f_local, "ssh": self.f_ssh, "git": self.f_git}[self.var_type.get()]
        f.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(8, 0))

    def _update_info(self):
        url = self.var_url.get().strip()
        if not url:
            self.var_info.set("")
            return
        info = gitrepo.parse_url(url)
        self.var_info.set(f"判定: {info.service} / {info.protocol}" + (f" / {info.host}" if info.host else ""))

    def _browse(self):
        d = filedialog.askdirectory(parent=self, initialdir=self.var_path.get() or os.path.expanduser("~"))
        if d:
            self.var_path.set(d)

    def _ok(self):
        t = self.var_type.get()
        res = Resource(type=t, name=self.var_name.get().strip())
        if self._orig:
            res.id = self._orig.id
        if t == "local":
            res.path = self.var_path.get().strip()
            if not res.path:
                return self._error("フォルダを指定してください。")
            if not os.path.isdir(os.path.expanduser(res.path)):
                if not messagebox.askyesno("確認", f"フォルダが見つかりません:\n{res.path}\n\nこのまま登録しますか?",
                                           parent=self):
                    return
        elif t == "ssh":
            res.host = self.var_host.get().strip()
            res.port = self.var_port.get().strip()
            res.path = self.var_rpath.get().strip()
            if not res.host:
                return self._error("接続先を指定してください。")
            if res.port and not res.port.isdigit():
                return self._error("ポートは数字で指定してください。")
        else:
            res.url = self.var_url.get().strip()
            if not res.url:
                return self._error("URL を指定してください。")
        if not res.name:
            res.name = default_name(res)
        self.result = res
        self.destroy()

    def _error(self, msg: str):
        messagebox.showerror("入力エラー", msg, parent=self)
