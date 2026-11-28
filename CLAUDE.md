# CLAUDE.md

ローカル ディレクトリ、リモート ディレクトリ (SSH)、git リポジトリ (GitHub / GitLab、https / ssh) を一覧で管理し、ツリーで中身を見るファイルビューア (Python + tkinter、Windows / Linux)。利用者向けの説明は `README.md`、当初の要件は `TODO.md` を参照。

## 実行とテスト

- 実行: `make run` (中身は `python3 -m xviewer`)
- 全件テスト: `make test` (中身は `python3 -m pytest -q`)
- テストの部分実行: `python3 -m pytest -q tests/<ファイル>.py`
- 静的確認: `make check` (`python3 -m compileall -q xviewer tests`)
- 導入と削除: `make install` / `make uninstall` (sudo 不要。`PREFIX` の既定は `~/.local`。試すときは `PREFIX=<一時ディレクトリ>` を渡して実環境を汚さない)

### `python3` (venv) を使う理由

普段の `python3` は venv (`~/.local/share/venv/myenv`) で、paramiko と markdown-it-py はそこに入っている。`/usr/bin/python3` には paramiko が無い。`/usr/bin/python3` でも動くが、SSH が `ssh` コマンド版になり、`tests/test_sshconn.py` はスキップされる。Makefile は `PYTHON ?= python3` で、`make install` が作る起動スクリプトはその絶対パスを使う。

### テスト

- `tests/conftest.py` が `XVIEWER_DIR` を一時ディレクトリへ向ける (autouse)。実際の `~/.config/xviewer`、`~/.cache/xviewer` に触れない。新しく設定やキャッシュの場所を足すときも `config_dir()` / `cache_dir()` / `data_dir()` を通す。
- `tests/test_gui.py` は Tk のウィンドウを `withdraw()` して実行する (画面には出ない)。表示環境が無ければスキップ。
- git のテストは一時ディレクトリに作ったリポジトリを `file://` URL で使う。ネットワークには出ない。
- SSH (paramiko) は `sshconn._connect` を偽の SFTP に差し替えてテストする。実機の sshd には繋がない。この環境の `~/.ssh/known_hosts` の localhost の項目は鍵が一致しない状態なので、確認に使うなら `127.0.0.1` を宛先にし、`XVIEWER_DIR` を一時ディレクトリにする。`~/.ssh` の中身は変更しない。

## 構成

```
xviewer/app.py        メインウィンドウ: リソース一覧 (左)、ファイル ツリー (右)、非同期実行、状態の保存
xviewer/dialogs.py    リソースの追加・編集ダイアログ
xviewer/config.py     tkinter 非依存。config.json の読み書き (Resource、リソースごとの Location)、設定・キャッシュ・データの場所
xviewer/appearance.py tkinter 非依存。外観 (system / light / dark) の判定と配色 (値は memo の tkui/theme.py と揃えている)
xviewer/backends.py   tkinter 非依存。共通の View (list_dir / fetch / local_dir): LocalView、SSHView (ssh コマンド)、GitView
xviewer/sshconn.py    tkinter 非依存。paramiko / SFTP の ParamikoView、接続の使い回し、ホスト鍵・パスワードの Interaction
xviewer/gitrepo.py    tkinter 非依存。URL の判定、ls-remote でのブランチ一覧、bare clone、ls-tree / cat-file
xviewer/opener.py     tkinter 非依存。テキスト判定、Markdown → HTML (行番号、Mermaid)、memo、関連付けアプリ
xviewer/proc.py       外部コマンドの実行 (run)、BackendError、Interaction
xviewer/icons/        アイコン (PNG / SVG)。tools/make_icon.py で生成する
xviewer.pyw           Windows でダブルクリック起動するランチャー
tools/make_icon.py    アイコンの生成 (標準ライブラリのみ)
tests/                pytest
```

### 守ること

- **`app.py` と `dialogs.py` 以外は tkinter を import しない。** 画面なしで単体テストするため。
- **View のパスは「リソースのルートからの相対パス」で、`/` 区切り、ルートは `""`。** 受け取ったら `backends.check_rel()` で正規化し、`..` は拒否する。ファイル ツリーの iid は `d:<rel>` (フォルダ)、`f:<rel>` (ファイル)、`s:<rel>` (サブモジュールなど開けないもの)。リソース一覧の iid は `r:<id>` と `b:<id>:<branch>`。
- **ssh / git / ファイル取得は必ず `App._async()` で別スレッドに出す。** 結果はキュー経由で Tk のスレッドに戻る。表示を切り替えると `_gen` が増え、古い結果は捨てられる。Tk のウィジェットを別スレッドから触らない。
- **利用者の操作が要る失敗は `proc.Interaction` の派生を投げる** (`sshconn.NeedPassword`、`sshconn.UnknownHostKey`)。`App._interact()` が尋ねてから同じ処理をやり直す。それ以外の失敗は `BackendError` に日本語のメッセージを入れる。
- **GUI から呼ぶので、外部コマンドに端末で入力させない。** ssh は `BatchMode=yes`、git は `GIT_TERMINAL_PROMPT=0` (`gitrepo.git_env()`)。Windows では `proc.popen_kwargs()` でコンソール窓を出さない。
- SSH は paramiko を優先する。paramiko が無いとき、`~/.ssh/config` に ProxyJump があるとき、`XVIEWER_SSH=openssh` のときは `SSHView` (ssh コマンド) を使う (`backends.ssh_view()`)。ホスト鍵は xviewer 専用の `known_hosts` (設定ディレクトリ) にだけ書く。パスワードはメモリ上にだけ持つ。
- git は作業ツリーを作らない。キャッシュに `--bare --filter=blob:none` の clone を置く。ブランチの fetch はプロセスごとに 1 回で、F5 (`refresh`) で取り直す。
- **Markdown の HTML で実行してよい script は、xviewer が head に置く nonce 付きのもの (mermaid.js と初期化) だけ。** CSP の `script-src` は nonce で絞っている。body の後に script を置かない (閉じていないタグに nonce を取られる。cbtks/memo#79)。CSP と `<meta` / `<base` の置き換えを外すのは `markdown_html` が `raw` のときだけ (`text` でも外さない)。
- リモートのファイルはキャッシュ (`cache_dir()/files/...`) に元の名前で取り寄せてから開く。閲覧用で、書き戻しはしない。
- 外部の Python パッケージは任意にとどめる。無いときの代わり (paramiko → ssh コマンド、markdown-it-py → Markdown を memo で開く) を残す。必須にするなら `README.md` と `requirements.txt` を揃える。
- `Tk(className="xviewer")` で WM_CLASS を固定している。`make install` が入れる `.desktop` の `StartupWMClass=Xviewer` と対応していて、ドックへのピン止めに要る。変えるときは両方を揃える。
- 色は `appearance.palette()` から引き、直接書かない。配色の値は memo (`tkui/theme.py`) と揃える。`tk_setPalette` はメニューも塗り直すので、メニューの色 (`menu_colors()`) はその後に当てる。Windows のメニューは OS の色のままにする。
- 画面の文言、エラーメッセージ、コメント、ドキュメントは日本語。

## 設定ファイル

`config.json` (Linux は `~/.config/xviewer/`、Windows は `%APPDATA%\xviewer\`) の項目: `resources` (id、type = local / ssh / git、name、path、host、port、url)、`locations` (リソースの id → 最後のフォルダの `path`、git は `branch` も)、`show_hidden`、`markdown_line_numbers` (bool、既定 true。bool 以外は true)、`markdown_html` (`text` / `safe` / `raw`。既定 `safe`。不明な値は `safe`)、`appearance` (`system` / `light` / `dark`。不明な値は `system`)、`memo_command` (`{file}` がパスに置き換わる。無ければ末尾に付ける)、`geometry`、`sash`。保存は一時ファイルに書いてから置き換える。項目を足すときは `Config.load()` / `save()` と `tests/test_config.py` を揃える。

## コミットと push

- リモートは `https://github.com/cbtks/xviewer` (private)。既定のブランチは `main`。
- コミットメッセージは日本語で、1 行目に要約を書く。issue に対応するときは末尾に `(#issue番号)` を付ける。
- push と PR の作成の前には、利用者の承認を得る。
