# issue #1: ダークモードに対応する (表示 → 外観: システムに合わせる / ライト / ダーク)

- 状態: 完了 (2026-11-28) <!-- レビュー待ち | 承認済み (YYYY-MM-DD) | 実行中 | 完了 (YYYY-MM-DD) | 中止 -->
- issue: https://github.com/cbtks/xviewer/issues/1
- ブランチ: `feature/issue1-dark-mode`
- 作成: 2026-11-28

## 背景と目的

xviewer は配色を指定しておらず、ttk の既定のテーマ (Linux は `default`、Windows は `vista`) で描かれる。
そのため OS がダークモードでも明るい画面のままになる。

「表示」メニューに「外観」のサブメニューを追加し、「システムに合わせる (既定) / ライト / ダーク」を選べるようにする。
選ぶとその場で切り替わり、選択は `config.json` に保存して次回の起動でも使う。
見た目と作りは、利用者の別のアプリ memo の tkinter 版 (Windows 版) に揃える。

完了条件:

- 3 つの選択肢がメニューから選べ、再起動せずに切り替わる。
- ライトもダークも `clam` テーマに自前の配色を当てる。配色の値は memo と同じにする。
- 「システムに合わせる」は Linux (GNOME) と Windows の設定を見て決める。起動中に OS の設定を変えても 2 秒ほどで追従する。
- ダークのとき、次のものが暗い配色になり、文字が読める:
  メイン ウィンドウ、メニュー (Linux)、右クリック メニュー、リソースの追加・編集ダイアログ、
  `simpledialog`、Linux の `messagebox`、Windows のタイトル バー。
- 選択が `config.json` の `appearance` に保存される。

## 現状の調査結果

### xviewer

- メニュー: `xviewer/app.py:91-118` の `_build_menu()`。「表示」(`vm`) には「再読み込み」と
  「隠しファイルを表示」(checkbutton、`self.var_hidden`) がある。右クリック メニューは `app.py:159` の `self.file_menu`。
- 使っているウィジェット:
  - `app.py`: `tk.Menu`、`ttk.Frame` / `Label` / `Button` / `PanedWindow` / `Scrollbar` / `Treeview`
  - `dialogs.py`: `tk.Toplevel`、`ttk.Frame` / `Label` / `Entry` / `Button` / `Radiobutton`
  - `tkinter.messagebox` と `simpledialog.askstring` (`app.py:234, 250, 275, 398, 639`)
    - `simpledialog` は、どの OS でも Tk の classic ウィジェットで描かれる。
    - `messagebox` は、Linux では classic ウィジェット、Windows では OS のダイアログで描かれる。
    - classic ウィジェットは `tk_setPalette` / option database の配色が効く。
- 色を直接書いている箇所:
  - `app.py:28-61` の `_make_icon()`: 16x16 のアイコン。ファイルのアイコンの本体は `#ffffff`
  - `app.py:271`: ステータスバーのエラー色 `#b00020` (暗い背景では読みにくい)
  - `dialogs.py:58, 72, 79, 87`: 補足ラベルの `foreground="gray"`
- ttk のテーマ: この環境で使えるのは `('clam', 'alt', 'default', 'classic')` で、今は `default`。
- 設定: `xviewer/config.py` の `Config.__init__` / `load()` / `save()`。`show_hidden` と同じ形で項目を足す。
  テストは `tests/test_config.py:test_roundtrip`。
- 非同期の仕組み:
  - `App._async()` (`app.py:176`) と `_poll()` (`app.py:198`、キューを見る `after` のループ) がある。
  - `_async()` は `_busy` (ステータスの「処理中」表示) と `_gen` (表示の世代) に関わる。
    そのため外観の定期的な判定には使わず、別の仕組みにする (S4)。
- システムの設定 (この環境は GNOME / Wayland):
  - `gsettings get org.gnome.desktop.interface color-scheme` → `'prefer-dark'`
  - `gsettings get org.gnome.desktop.interface gtk-theme` → `'Yaru-dark'`
- Markdown のプレビュー (`opener.py:88-103`) は、既に `prefers-color-scheme` でダークに対応している。
- 関連する issue / PR: 無い。

### memo の実装 (揃える相手)

memo は Linux 版 (GTK4 + libadwaita、`main`) と、tkinter の Windows 版 (`origin/windows`) がある。
xviewer と同じ tkinter の作りなのは Windows 版なので、こちらに揃える。
以下は `~/git/memo` の `origin/windows` のファイルを指す。

- `memo/theme.py` (GUI 非依存):
  - `APPEARANCES = ("system", "light", "dark")`
  - `normalize_appearance(value)`: 不明な値は `"system"` にする
  - Linux 版と共通のファイル
- `memo/osdep.py:74` の `system_prefers_dark()`:
  - Windows では `AppsUseLightTheme` を読み、ダークなら True、ライトなら False を返す。
  - 判定できないとき (Windows 以外を含む) は None を返す。
- `memo/tkui/theme.py`:
  - 配色 `LIGHT` / `DARK` (dict)。`palette(dark)` で選ぶ。
  - `resolve_dark(appearance, system_dark)`: `"dark"` なら True、`"light"` なら False。
    `"system"` なら `bool(system_dark)` (None はライト)。
  - `apply_ttk_style(root, pal)`: `clam` に切り替え、`"."`、`TFrame`、`TLabel`、`TEntry`、`TCombobox`、`TButton`、
    `Vertical/Horizontal.TScrollbar` などを `configure` / `map` する。
  - `set_title_bar_dark(root, dark)`: Windows だけ動く。
    `DwmSetWindowAttribute(GetParent(winfo_id()), 20 → 19, BOOL, 4)` を呼び、成功したら True を返す。
- `memo/tkui/window.py:1088-1126`:
  - `set_appearance()` → `_apply_dark()` の順で呼ぶ。
  - `_apply_dark()` では次をする:
    - `root.configure(bg=bar_bg)` と `apply_ttk_style`
    - Windows 以外では、メニューに `bg` / `fg` / `activebackground` / `activeforeground` を `configure` する
    - `set_title_bar_dark`
  - `POLL_MS = 2000` ごとの `_poll()` で、`"system"` のときだけ判定し直し、変わっていれば切り替える (Windows だけ)。
  - `app.py:48-49`: `deiconify()` の後に `reapply_title_bar()` を呼ぶ (表示前の設定が効かない場合に備える)。
- 配色の値:

| キー | LIGHT | DARK | 用途 (memo) |
|---|---|---|---|
| `bg` / `fg` | `#ffffff` / `#1e1e1e` | `#1e1e1e` / `#dddddd` | 編集領域 |
| `sel_bg` | `#b5d5ff` | `#264f78` | 選択 |
| `cursor` | `#000000` | `#ffffff` | カーソル、焦点の枠 |
| `bar_bg` / `bar_fg` | `#f0f0f0` / `#1e1e1e` | `#2b2b2b` / `#d4d4d4` | 帯、ダイアログの地 |
| `tab_bg` | `#e4e4e4` | `#2b2b2b` | タブ、ボタンの地 |
| `trough` / `scroll` / `scroll_active` | `#f0f0f0` / `#c2c2c2` / `#a0a0a0` | `#252526` / `#4d4d4d` / `#6b6b6b` | スクロールバー |
| `border` | `#c8c8c8` | `#3c3c3c` | 枠 |
| `entry_bg` | `#ffffff` | `#3c3c3c` | 入力欄 |
| `close_fg` / `close_hot_fg` / `close_hot_bg` | `#8a8a8a` / `#1e1e1e` / `#d0d0d0` | `#808080` / `#ffffff` / `#4a4a4a` | 淡い文字、ホバー |

## プロジェクトの流儀

出典: `CLAUDE.md`、`Makefile`、`git log`

- テスト:
  - 全件は `make test` (`python3 -m pytest -q`)
  - 部分実行は `python3 -m pytest -q tests/<ファイル>.py`
  - 静的確認は `make check`
  - `python3` は venv (`~/.local/share/venv/myenv`) のものを使う
- GUI のテスト (`tests/test_gui.py`) は `root` フィクスチャで `withdraw()` したウィンドウを使う。
  表示環境が無ければスキップされる。
- **`app.py` と `dialogs.py` 以外は tkinter を import しない。**
  - 判定処理と配色の定義は、tkinter 非依存の `appearance.py` に置く。
  - ttk のスタイルを当てる処理は `app.py` に置く。
    memo は `tkui/theme.py` に置いているが、xviewer にはこの決まりがあるので揃えない。
- **ssh / git / ファイル取得以外でも、時間のかかりうる外部コマンドは Tk のスレッドで待たない**
  (`CLAUDE.md` の「別スレッドに出す」の趣旨)。`gsettings` の定期的な判定は別スレッドで行う。
- Tk のウィジェットを別スレッドから触らない。
- 設定の項目を足すときは、`Config.load()` / `save()` と `tests/test_config.py` を揃える。
- 外部コマンドは端末から入力させない。Windows ではコンソール窓を出さない (`proc.popen_kwargs()`)。
- 画面の文言、エラーメッセージ、コメント、ドキュメントは日本語で書く。
- コミット: メッセージは日本語。1 行目に要約を書き、末尾に `(#1)` を付ける。
- push と PR の作成の前に、利用者の承認を得る。
- 既定のブランチは `main`。過去の PR が無いので、PR 本文は次の構成にする:
  `## 概要` / `## 変更内容` / `## テスト` / `Closes #1`
- sudo は不要。

## 方式

決定: **A (2026-11-28 利用者が決定)**。標準の `clam` テーマに自前の配色を当てる。

- ライトもネイティブのテーマ (`default` / `vista`) をやめ、`clam` のライト配色にする。配色の値は memo と同じにする。
- 関数と定数の名前も memo に揃える: `APPEARANCES`、`normalize_appearance`、`system_prefers_dark`、`resolve_dark`、`palette`。
- Windows のタイトル バーのダーク化と、システムの設定への追従 (2 秒ごと) を memo と同じように取り込む。
  memo は Windows だけで追従しているが、xviewer は `gsettings` も見るので、Linux でも追従する。

検討して採らなかった案:

- B: 任意の外部パッケージ (`sv-ttk` など) と、無いときの代わり。結局 A も要り、作業が倍になる。
- C: `ttkbootstrap` などへの全面的な移行。必須の依存になり、プロジェクトの方針に反する。

## スコープ

### 対象

- 「表示」→「外観」のサブメニュー (radiobutton 3 つ) と、その場での切り替え
- 「システムに合わせる」の判定 (Linux の GNOME 系と Windows) と、2 秒ごとの追従
- ttk ウィジェット、`tk.Menu` (Windows のメニュー バーを除く)、`Toplevel`、`simpledialog`、Linux の `messagebox` の配色
- Windows のタイトル バーのダーク化
- 直接書いている色の見直し (エラー色、補足ラベル、アイコン)
- 設定 `appearance` の追加と、テストとドキュメント

### 非スコープ

- Windows のメニュー バーと `messagebox` のダーク化。OS が描くので、tkinter から配色を変えられないため (memo も同じ)。
- Linux のタイトル バー。ウィンドウ マネージャー (GNOME では mutter) が描くので、アプリからは変えられないため。
- KDE など GNOME 以外のデスクトップの判定。判定の手段がデスクトップごとに違うため。
  当面は環境変数 `GTK_THEME` と `gtk-theme` の名前で拾える範囲にとどめ、拾えなければライトにする。
- Markdown のプレビュー。既に `prefers-color-scheme` で対応しているため。
- Windows の `simpledialog` などメイン ウィンドウとリソースのダイアログ以外のタイトル バー (S8 のレビューで判明)。`messagebox` は OS のダイアログで変えられず、`simpledialog` は Toplevel を作る箇所に手を入れる必要があるため。
- memo と配色の定義を共有すること (共通のパッケージにするなど)。リポジトリが別で、配布の仕組みも無いため。値の複製にとどめる。

## ステップ

### S1. 準備  [x] 完了
- 担当: メイン
- 依存: なし
- 作業:
  - `git switch main && git pull --ff-only`
  - `git switch -c feature/issue1-dark-mode`
  - `docs/issue/1/PLANS.md` をコミットする (メッセージ: `ダークモード対応の計画を追加 (#1)`)
- 完了条件: `git status` がクリーンで、`feature/issue1-dark-mode` にいる

### S2. 判定処理と配色の定義 (tkinter 非依存)  [x] 完了
- 担当: general-purpose
- 依存: S1
- 対象: 新規 `xviewer/appearance.py`
- 作業:
  - 名前と意味は memo (`memo/theme.py`、`memo/osdep.py`、`memo/tkui/theme.py`) に揃える。
  - `APPEARANCES = ("system", "light", "dark")` と、メニューの表示名
    `APPEARANCE_LABELS = {"system": "システムに合わせる", "light": "ライト", "dark": "ダーク"}` を定義する。
  - `normalize_appearance(value) -> str`: `APPEARANCES` にある文字列ならそのまま返し、それ以外は `"system"` を返す。
  - `system_prefers_dark() -> bool | None`: ダークなら True、ライトなら False、判定できなければ None を返す。例外は外に出さない。
    - Windows: `winreg` で `HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize` の `AppsUseLightTheme` を読み、`not value` を返す。
    - それ以外は、次の順に見る:
      1. 環境変数 `GTK_THEME` があれば、`:dark` で終わるか名前に `-dark` を含むときは True、それ以外は False を返す。
      2. `gsettings get org.gnome.desktop.interface color-scheme` が `'prefer-dark'` なら True、`'prefer-light'` なら False を返す。
         `'default'` のときや取れないときは 3 へ進む。
      3. `gsettings get org.gnome.desktop.interface gtk-theme` が取れれば、名前に `dark` を含む (大文字・小文字を区別しない) かを返す。
      4. どれも取れなければ None を返す。
    - `gsettings` は `subprocess.run(..., capture_output=True, text=True, timeout=2, **proc.popen_kwargs())` で呼ぶ。
      `OSError` (`FileNotFoundError` を含む)、`subprocess.TimeoutExpired`、終了コードが 0 以外のときは「取れない」とみなす。
  - `resolve_dark(appearance, system_dark) -> bool`: memo と同じ。
    `"dark"` なら True、`"light"` なら False、それ以外は `bool(system_dark)` を返す。
  - 配色 `LIGHT` / `DARK` (dict) と `palette(dark: bool) -> dict`:
    - 「現状の調査結果」の表のキーと値を、**memo からそのまま写す** (`bg`、`fg`、`sel_bg`、`cursor`、`bar_bg`、`bar_fg`、`tab_bg`、
      `trough`、`scroll`、`scroll_active`、`border`、`entry_bg`、`close_fg`、`close_hot_fg`、`close_hot_bg`)。
      memo だけで使う `ln_*`、`tab_sel_bg`、`tab_fg` は写さない。
    - xviewer だけで使うキーを足す:
      - `hint_fg`: 補足ラベル。LIGHT `#6e6e6e`、DARK `#9a9a9a`
      - `error_fg`: ステータスのエラー。LIGHT `#b00020` (今と同じ)、DARK `#ff7b72`
    - モジュールの docstring に「配色の値は memo (tkui/theme.py) と揃えている」と書く。
- 完了条件:
  - `python3 -c "import xviewer.appearance"` が通る
  - `grep -n tkinter xviewer/appearance.py` が何も出さない
  - `make check` が通る

### S3. 設定 `appearance` の追加  [x] 完了
- 担当: general-purpose
- 依存: S2
- 対象: `xviewer/config.py`
- 作業:
  - `Config.__init__` に `self.appearance = "system"` を足す。
  - `load()`: `appearance.normalize_appearance(data.get("appearance"))` の結果を入れる。
  - `save()`: `"appearance": self.appearance` を書く。
- 完了条件: `python3 -m pytest -q tests/test_config.py` が PASS (既存のテストを壊さない)

### S4. 画面への適用 (app.py / dialogs.py)  [x] 完了
- 担当: general-purpose
- 依存: S2, S3
- 対象: `xviewer/app.py`、`xviewer/dialogs.py`
- 作業:
  - `app.py` に、モジュールの関数として次を追加する (memo の `tkui/theme.py` を参考にする)。
    - `apply_ttk_style(root, pal)`:
      - `clam` に切り替え、次のスタイルを設定する。
        - `"."`: `background=bar_bg`、`foreground=bar_fg`、`bordercolor=border`、`troughcolor=trough`、
          `selectbackground=sel_bg`、`selectforeground=fg`、`insertcolor=cursor`、`fieldbackground=entry_bg`
        - `TFrame`、`TLabel`、`TPanedwindow`、`TRadiobutton` (地は `bar_bg`)
        - `TEntry`: memo と同じ。readonly と disabled の配色も含める。
        - `TButton`: memo と同じ。`padding` は memo の `(14, 4)` ではなく、今の xviewer の幅 (`width=4/5`) が崩れない値にする。
        - `Treeview`: `background=bg`、`fieldbackground=bg`、`foreground=fg`。
          `map` で `background=[("selected", sel_bg)]`、`foreground=[("selected", fg)]` にする。
        - `Vertical.TScrollbar`: memo と同じ。
        - `Hint.TLabel`: `foreground=hint_fg`
      - classic ウィジェット (Toplevel、simpledialog、Linux の messagebox) のために、`root.tk_setPalette()` を呼ぶ。
        引数は `background=bar_bg`、`foreground=bar_fg`、`activeBackground=close_hot_bg`、`activeForeground=close_hot_fg`、
        `selectBackground=sel_bg`、`selectForeground=fg`、`highlightBackground=bar_bg`、`insertBackground=cursor`。
    - `set_title_bar_dark(root, dark) -> bool`: memo からそのまま写す。
      `sys.platform == "win32"` 以外では何もせず False を返す。
  - `App`:
    - 属性として `self.dark` と `self.palette` を持つ。
    - `self.var_appearance = tk.StringVar(value=cfg.appearance)` を作る。
    - `_build_menu()` の「表示」に区切り線と「外観」のサブメニューを足す。
      `APPEARANCES` の順に `add_radiobutton(label=APPEARANCE_LABELS[a], value=a, variable=self.var_appearance, command=self._on_appearance)` を並べる。
      メニューは、後で配色を当て直せるよう `self.menus` (list) に集める (右クリック メニューも含む)。
    - `set_appearance(value)`:
      `cfg.appearance` を正規化した値にし、`var_appearance` を合わせ、
      `_apply_dark(resolve_dark(cfg.appearance, system_prefers_dark()))` を呼んで `_schedule_save()` する。
      `_on_appearance()` からは `set_appearance(self.var_appearance.get())` を呼ぶ。
    - `_apply_dark(dark)`: memo の `_apply_dark` と同じ流れにする。
      1. `self.dark` と `self.palette` を更新する。
      2. `root.configure(bg=bar_bg)`、`apply_ttk_style()` を呼ぶ。
      3. Windows 以外では `self.menus` の各メニューに `bg` / `fg` / `activebackground=sel_bg` / `activeforeground=fg` を `configure` する。
      4. `set_title_bar_dark()` を呼ぶ。
      5. ステータスがエラー表示中なら、文字の色を新しい `error_fg` にする。
    - 起動時は `__init__` の中で、`_build_menu()` の後に `_apply_dark(resolve_dark(cfg.appearance, system_prefers_dark()))` を呼ぶ。
      起動時の判定は 1 回だけで、Tk のスレッドで待ってよい (`gsettings` は数十ミリ秒で終わる。最悪でも 2 秒のタイムアウト)。
    - **追従**: 2 秒ごと (`APPEARANCE_POLL_MS = 2000`) に判定し直す。
      - `self.root.after()` のループで、`cfg.appearance == "system"` で判定中でないときに限り、
        `threading.Thread(target=..., daemon=True)` で `system_prefers_dark()` を呼ぶ。
      - 結果は `self.root.after(0, ...)` ではなく、既存のキュー (`self._q`) か専用の `queue.Queue` 経由で Tk のスレッドに戻す
        (別スレッドから Tk を触らない)。
      - `_busy` と `_gen` には関わらせない。
      - Tk のスレッドで結果を受け取り、`self.dark` と違えば `_apply_dark()` を呼ぶ。
      - `quit()` ではループを止める (`after_cancel`)。
    - `_status()` のエラー色を `self.palette["error_fg"]` にする (`app.py:271`)。
  - `main()`: `root.mainloop()` の前に、memo の `reapply_title_bar` と同じく `set_title_bar_dark(root, app.dark)` を `root.after_idle` で呼ぶ。
    ウィンドウを表示した後でないと効かない場合に備える。
  - `dialogs.py`:
    - 補足ラベル 4 か所の `foreground="gray"` を `style="Hint.TLabel"` に置き換える。
    - `ResourceDialog` の `__init__` で、親の配色に合わせて `self.configure(bg=...)` する。
      `tk_setPalette` で済んでいれば不要。S7 の確認で判断する。
    - Windows では、ダイアログにも `set_title_bar_dark` を呼ぶ。
      `dialogs.py` から `app.py` を import すると循環するので、ダイアログを作る側 (`App.add_resource` / `edit_resource`) から呼ぶ。
  - `_make_icon()`: ダークの背景 (`bg` = `#1e1e1e`) で見えにくいアイコンがあれば、色を調整する。配色ごとにアイコンを作り分けることはしない。
- 完了条件:
  - `make check` が通る
  - `python3 -m pytest -q tests/test_gui.py` が PASS (既存のテストを壊さない)

### S5. テストの追加  [x] 完了
- 担当: general-purpose
- 依存: S4
- 対象: 新規 `tests/test_appearance.py`、`tests/test_config.py`、`tests/test_gui.py`
- 作業: 次のケースを追加する。
  - `test_appearance.py`: tkinter を使わない。`monkeypatch` で `subprocess.run`、`sys.platform`、環境変数を差し替える。
    - `normalize_appearance`: 3 つの値はそのまま返す。`"blue"`、`None`、`1` は `"system"` になる。
    - `color-scheme` が `'prefer-dark'` なら `system_prefers_dark()` が True、`'prefer-light'` なら False。
    - `color-scheme` が `'default'` で、`gtk-theme` が `'Yaru-dark'` なら True、`'Yaru'` なら False。
    - `gsettings` が無い (`FileNotFoundError`)、またはタイムアウトなら None で、例外を出さない。
    - `GTK_THEME=Adwaita:dark` なら True。このとき `gsettings` は呼ばれない。
    - Windows: `sys.platform` を `"win32"` にし、偽の `winreg` を `sys.modules` に入れる。
      `AppsUseLightTheme` が 0 なら True、1 なら False、キーが無ければ None。
    - `resolve_dark`: `("dark", False)` は True、`("light", True)` は False、`("system", None)` は False、`("system", True)` は True。
    - `LIGHT` と `DARK` が同じキーを持ち、値がすべて `#rrggbb` の形。
    - memo と揃えた値を固定するテスト: `DARK["bar_bg"] == "#2b2b2b"`、`DARK["sel_bg"] == "#264f78"`、`LIGHT["bar_bg"] == "#f0f0f0"`。
  - `test_config.py`:
    - `test_roundtrip` に `appearance = "dark"` を足す。
    - 不明な値 (`"blue"`) を読むと `"system"` になる。
  - `test_gui.py`:
    - `appearance.system_prefers_dark` を差し替えて固定する (実際の `gsettings` に左右されないように)。
    - `cfg.appearance = "dark"` で `App` を作ると、次のようになる。
      - テーマが `clam`
      - `ttk.Style().lookup("Treeview", "background") == DARK["bg"]`
      - `app.dark is True`
    - `set_appearance("light")` で、`lookup` が `LIGHT["bg"]` になり、`cfg.appearance == "light"` になる。テーマは `clam` のまま。
    - `"system"` にして差し替えた判定を True に変え、追従の処理 (判定の結果を受け取る関数) を直接呼ぶと、`app.dark` が True になる。
      スレッドとタイマーは `_pump` で待つ。
    - 「表示」メニューに「外観」があり、3 つの項目が `APPEARANCE_LABELS` の順に並ぶ。
    - `set_title_bar_dark` が、Windows 以外では False を返す。
- 完了条件: `python3 -m pytest -q tests/test_appearance.py tests/test_config.py tests/test_gui.py` が PASS

### S6. テストの全件実行  [x] 完了
- 担当: メイン
- 依存: S5
- 作業: `make check && make test`
- 完了条件: 全件 PASS (スキップは表示環境と paramiko によるものだけ)。失敗があれば原因を特定し、該当するステップに戻る

### S7. 見た目の確認  [x] 完了
- 担当: メイン
- 依存: S6
- 作業:
  - 利用者に `make run` で起動してもらう。「表示 → 外観」を 3 つとも切り替え、次の箇所が読めるか、浮いた色が無いか、
    memo と見た目が揃っているかを見てもらう:
    - メイン ウィンドウ、メニュー、右クリック メニュー
    - リソースの追加・編集ダイアログ、削除の確認ダイアログ
    - 「テキストを開くコマンド...」の入力ダイアログ
    - エラー表示 (存在しないパスのリソースを開くなど)
    - ツリーのアイコン、ボタンの幅
  - 「システムに合わせる」のまま、GNOME の設定でスタイルをライトとダークに切り替え、2 秒ほどで追従するか見てもらう。
  - 指摘があれば S4 に戻って直し、S6 をやり直す。
- ⏸ 利用者確認: 見た目に問題が無いこと (この環境では画面を撮れないため、利用者に見てもらう)。Windows で確かめられるなら、タイトル バーも見てもらう
- 完了条件: 利用者が見た目を了承した

### S8. レビュー  [x] 完了
- 担当: メイン (`/code-review`)
- 依存: S7
- 作業: `main` との差分をレビューする。指摘は修正するか、採らない理由を進捗ログに記録する
- 完了条件: 未対応の指摘が無い。修正した場合は S6 をやり直して全件 PASS

### S9. ドキュメント  [x] 完了
- 担当: general-purpose
- 依存: S8
- 対象: `README.md`、`CLAUDE.md`
- 作業:
  - `README.md` の使い方に「表示 → 外観」について書く:
    - 3 つの選択肢と既定値
    - 「システムに合わせる」の判定方法 (Windows はアプリのモード、Linux は GNOME のスタイル)
    - 起動中の変更に 2 秒ほどで追従すること
    - Windows ではメニュー バーと確認のダイアログ (`messagebox`) が明るいままになること
    - 設定ファイルの説明があれば `appearance` を足す
  - `CLAUDE.md`:
    - 「構成」に `xviewer/appearance.py` (tkinter 非依存。外観の判定と配色。値は memo と揃えている) を足す
    - 「設定ファイル」の項目に `appearance` (`system` / `light` / `dark`) を足す
    - 「守ること」に「色は `appearance.palette()` から引き、直接書かない。配色の値は memo (`tkui/theme.py`) と揃える」を足す
- 完了条件: 記載が実装と一致している (メニュー名、設定の値、判定の順番、追従の間隔)

### S10. PR の作成  [x] 完了
- 担当: メイン
- 依存: S9
- 作業:
  - コミットを整理する。1 行目は日本語の要約で、末尾に `(#1)` を付ける
    (例: `外観 (システムに合わせる / ライト / ダーク) を選べるようにする (#1)`)
  - `git push -u origin feature/issue1-dark-mode`
  - `gh pr create --base main` で PR を作る。本文は `## 概要` / `## 変更内容` / `## テスト` / `Closes #1` の構成にする
- ⏸ 利用者確認: push と PR の作成の前に、コミットの一覧と PR 本文の案を示して承認を得る
- 完了条件: PR の URL をこのファイルに記録した

### S11. 後始末  [x] 完了
- 担当: メイン
- 依存: S10
- 作業: 非スコープの項目 (GNOME 以外のデスクトップの判定など) と、作業中に見つけた別件について、issue にするかを利用者に確認する。承認されたものを起票する
- ⏸ 利用者確認: 起票する項目
- 完了条件: 起票した issue の番号をこのファイルに記録した

## リスクと未決事項

1. `tk_setPalette` は既存の classic ウィジェットを再帰的に塗り直すが、`tk.Menu` の一部の属性は作った後に効かないことがある。
   memo と同じく、メニューは `self.menus` を個別に `configure` する (S4)。
2. Windows の `messagebox` は OS のダイアログなので、ダークにならない。また Windows では動作を確かめられない。
   そのため、レジストリの判定とタイトル バーはテストの差し替えでしか確かめていない。
   memo で実績のある処理を写すことで、危険を下げる。
3. `clam` に切り替えると、ボタンや Treeview の行の高さ、ボタンの幅が少し変わる。ライトでも見た目が変わる。S7 で確かめる。
4. 追従のために、Linux では 2 秒ごとに `gsettings` のプロセスを起動する。負荷は小さいが、気になる場合は代わりの方法がある:
   - `gsettings monitor org.gnome.desktop.interface color-scheme` を 1 本だけ常駐させ、出力を読む
   - 間隔を延ばす
5. 起動時の `gsettings` の呼び出し (最大 2 秒のタイムアウト) で、起動が遅れるかもしれない。普通は数十ミリ秒で終わる。

## 進捗ログ

<!-- plans-exec が追記する。YYYY-MM-DD S<番号>: <結果・判明したこと> -->
- 2026-11-28 S1: main (7f51e9e) から feature/issue1-dark-mode を作成し、PLANS.md をコミット
- 2026-11-28 S2: xviewer/appearance.py を追加。配色 15 キーは memo (origin/windows の tkui/theme.py) とスクリプトで突き合わせて一致。この環境の system_prefers_dark() は True
- 2026-11-28 S3: config.py に appearance を追加 (load で normalize_appearance)。tests/test_config.py 7 passed
- 2026-11-28 S4: app.py に apply_ttk_style / set_title_bar_dark / 外観メニュー / 追従 (専用キュー _appearance_q。_q は取り出すたびに _busy を減らすため流用しない) を追加。dialogs.py の補足ラベルを Hint.TLabel に。TButton の padding は clam 既定の 5 (「追加」の幅 51→56px)。remote アイコンの青を #4a85c5 に明るく。ResourceDialog は __init__ で wait_visibility するので withdraw した root では自動確認できない。make test 41 passed
- 2026-11-28 S5: tests/test_appearance.py (9 件) を追加、test_config.py に 1 件、test_gui.py に 5 件を追加。GUI テストは xviewer.app.system_prefers_dark を差し替え
- 2026-11-28 S6: make check 通過、make test 56 passed (スキップなし)
- 2026-11-28 S7: 利用者の確認で 2 点の指摘 → S4 の範囲で修正。(1) ダークで外観メニューのラジオボタンの印が黒く見づらい → メニューに selectcolor=bar_fg を当てる。(2) Windows でプルダウンが黒い (memo は白) → tk_setPalette が塗ったメニューを Windows では OS の色 (SystemMenu など) に戻す (menu_colors())。追従と Windows のタイトルバーは OK。テスト 2 件追加、make test 58 passed
- 2026-11-28 S7: 利用者が修正後の 2 点 (Linux のメニューの印、Windows のプルダウン) を確認し、見た目を了承
- 2026-11-28 S8: /code-review の指摘 8 件。修正 2 件: (1) 追従中に判定が None (gsettings のタイムアウトなど) だとダーク→ライトに戻る → None は無視して今の外観を保つ。(2) 外観で「システムに合わせる」を選ぶと Tk のスレッドで gsettings を待つ → 最後に取れた値で切り替え、すぐに別スレッドで調べ直す (起動時だけは同期。未決事項 5 のとおり)。テスト 2 件追加、make test 60 passed。tk_setPalette の後にメニューの色を当てる順序の注意をコメントに追加。見送り: messagebox など他のダイアログの Windows タイトルバー (messagebox は OS のダイアログで変えられない。S11 で issue 化を確認)、切り替え時のタイトルバーの再描画 (利用者が Windows で OK を確認済み)、未使用の ttk ウィジェットのスタイル (使っていないため)、ライトでの remote アイコンの色の変更 (S7 で了承済み)、ドキュメント (S9 で対応)
- 2026-11-28 S9: README.md (使い方に「表示 → 外観」、構成に appearance.py)、CLAUDE.md (構成、守ること、設定ファイルの appearance) を更新。構成の一覧の桁を appearance.py に合わせて揃え直した
- 2026-11-28 S10: 利用者の承認を得て push し、PR を作成: https://github.com/cbtks/xviewer/pull/2
- 2026-11-28 S11: 利用者の承認を得て起票: #3 (Windows で simpledialog などのタイトル バー)、#4 (GNOME 以外のデスクトップの判定)、#5 (Linux の追従を常駐の監視に)

## 改訂履歴

- 2026-11-28 初版
- 2026-11-28 改訂 1: 利用者の決定を反映した。
  - 方式を A に決定。
  - ライトも `clam` にし、配色の値と関数の名前を memo (`origin/windows` の `tkui/theme.py` ほか) に揃える。
  - Windows のタイトル バーのダーク化と、システムの設定への 2 秒ごとの追従 (Linux を含む) をスコープに入れる。
  - 「現状の調査結果」に memo の実装を追記。未決事項 (ライトのテーマ、方式) を解消。
