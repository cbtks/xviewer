# xviewer

ローカル ディレクトリ、リモート ディレクトリ (SSH)、git リポジトリ (GitHub / GitLab ほか、https / ssh) を
ひとつの一覧で管理し、ツリーで中身を見るためのビューアです。Python + tkinter で書かれ、Windows と Linux で動きます。

## 必要なもの

| もの | 用途 | 必須か |
|---|---|---|
| Python 3.10 以降 (tkinter 入り) | 本体 | 必須 (Linux では `python3-tk` が要ることがある) |
| git コマンド | git リポジトリの参照 | git を使うなら必須 (Windows は Git for Windows) |
| paramiko | SSH (パスワード認証、接続の使い回し) | 任意。無ければ OpenSSH の `ssh` コマンドを使う (鍵認証のみ) |
| markdown-it-py | Markdown → HTML 変換 | 任意。無ければ Markdown も memo (テキストを開くコマンド) で開く |
| memo | テキスト ファイルを開くエディタ | 任意。無ければ Windows はメモ帳、Linux は関連付けられたアプリ |

```sh
pip install -r requirements.txt
```

## 起動

```sh
python3 -m xviewer          # Linux / Windows
make run                    # 同じ (PYTHON=... で Python を指定できる)
```

Windows では `xviewer.pyw` をダブルクリックしても起動できます (コンソール窓は出ません)。
`make install` で `~/.local/bin/xviewer` を作れます (sudo 不要、`PREFIX` で導入先を変更可)。
同時にアプリ一覧用の `~/.local/share/applications/xviewer.desktop` とアイコンも入るので、
アプリ一覧から起動し、ドックのアイコンを右クリックして「お気に入りに追加」でピン止めできます
(一覧に出ないときはログインし直してください)。`make uninstall` でまとめて削除します。

アイコンは `tools/make_icon.py` で作っています (`xviewer/icons/` に書き出す)。

## 使い方

- 左の一覧の「追加」でリソースを登録します。
  - ローカル: フォルダを指定
  - SSH: 接続先 (`user@host` や `~/.ssh/config` の Host 名)、ポート、フォルダ (空ならホーム)
  - git: URL (`https://github.com/owner/repo.git`、`git@gitlab.com:group/repo.git` など)
- ローカル / SSH のリソースを選ぶと、右にフォルダのツリーが出ます。
- git リポジトリを選ぶとブランチの一覧が出ます。ブランチを選ぶと右にツリーが出ます。
  - ブランチの一覧は、リポジトリの行で ← / Enter / Space を押すか、開閉の印 (▾) をクリックすると閉じます。ブランチの行からは ← を 2 回押します (1 回目でリポジトリの行へ移ります)。
  - 閉じた一覧は、開閉の印 (▸) のクリックか → / Enter で開きます。表示中のリポジトリの行をクリックし直しても開きません (別のリソースから移ってきたときは開いて、前回のブランチまで進みます)。
  - リポジトリの行を右クリック →「ブランチ一覧を更新」で、ブランチの一覧を取り直します (リモートで増えたブランチや消えたブランチを反映します)。右の表示はそのままです。
  - 表示中のブランチがリモートで消えていたときは、前回の内容を表示したまま、一覧の行に「(リモートにありません)」が付きます。
- ファイルはダブルクリック (または Enter) で開きます。
  - Markdown (`.md` など): HTML に変換してブラウザで開く (markdown-it-py が無いときは、テキストとして `memo` に渡す)
    - 元の Markdown の行番号を各ブロック (コードは各行) の左に出します。「表示」→「Markdown に行番号を付ける」で切り替えます (既定はオン、設定に保存。次に開いたときから反映)。
    - 相対パスの画像とリンクは、文書のフォルダが基準です (リモートのファイルはキャッシュに取り寄せたフォルダが基準)。
    - ```` ```mermaid ```` のブロックは Mermaid の図として描きます (言語名の大文字小文字は問いません)。行番号を付けるときは、図には開始行の番号だけを付けます。
      - mermaid.js は、xviewer のデータ用ディレクトリの `mermaid.min.js` (Linux は `${XDG_DATA_HOME:-~/.local/share}/xviewer/`、Windows は `%LOCALAPPDATA%\xviewer\`) があればそれを使い、無ければ CDN (jsDelivr、版は 11.4.1 に固定し SRI で検証) から読みます。CDN から読むのは Mermaid を含む文書を開くときだけで、そのときは外部と通信します。
      - オフラインで使うときは、先に置いておきます。
        - Linux: `mkdir -p ~/.local/share/xviewer && curl -L -o ~/.local/share/xviewer/mermaid.min.js https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js`
        - Windows (PowerShell): `New-Item -ItemType Directory -Force "$env:LOCALAPPDATA\xviewer"; curl.exe -L -o "$env:LOCALAPPDATA\xviewer\mermaid.min.js" https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js`
      - Linux の場所は `make install` の導入先と同じです。`make uninstall` は入れたファイルだけを消すので、`mermaid.min.js` は残ります。
      - mermaid.js を読めないとき (オフラインなど) は、図にならず原文が表示されます。
      - 図の配色は、開いたときのブラウザの明暗に合わせます (表示した後に変えても描き直しません。開き直すと反映されます)。
      - ブラウザの拡張機能 (Markdown を表示するものなど) が、xviewer と関係なく Mermaid のブロックを図にすることがあります。
    - 文書の中に書いた HTML タグの扱いを、「表示」→「Markdown の HTML タグ」で 3 つから選びます (既定は「安全なタグのみHTML表示」、設定に保存。次に開いたときから反映)。
      - 「テキスト表示」: HTML タグをすべて文字として表示します。
      - 「安全なタグのみHTML表示」(既定): `<details>`、`<br>`、`<img width="...">` などは HTML として描きます。`<script>`、`onerror` などのイベント属性、`javascript:` の URL、`<iframe>` / `<object>`、フォームの送信は、ブラウザに止めさせます。外部の画像 (`<img src="https://...">`) は読み込むので、そのとき外部と通信します。
      - 「全てのタグをHTML表示(危険)」: HTML タグをすべてそのまま描きます。`<script>` やイベント属性も実行されるので、信頼できる文書にだけ使ってください。選ぶときに確認は出ません。他人のリポジトリやリモートの文書を開く前に、元の設定へ戻してください。
      - 「テキスト表示」と「安全なタグのみHTML表示」では、文書の中の `<meta` / `<base` を、タグとして働かせず文字として表示します (meta refresh で移動しません)。`<style>` などの中に書いた `<meta` も `&lt;meta` という文字になります。
      - どの設定でも、Markdown の記法で書いたリンクの `javascript:` などは無効になります。Mermaid の図と行番号は動きます。
  - その他のテキスト: `memo` に渡す (設定 → 「テキストを開くコマンド」で変更可。`{file}` がファイルのパスに置き換わる)
  - テキスト以外: 拡張子に関連付けられたアプリで開く (Windows は `os.startfile`、Linux は `xdg-open`)
- 最後に選んでいたフォルダ (git はブランチも) をリソースごとに記憶し、次に選んだときにそこまで開きます。
- 「表示」→「外観」で配色を選べます。「システムに合わせる」(既定)、「ライト」、「ダーク」。選ぶとすぐ切り替わり、次回以降も保たれます。
  - 「システムに合わせる」は OS の設定に従い、起動中に OS 側を切り替えても 2 秒ほどで追従します。
    Windows は「アプリのモード」(設定 → 個人用設定 → 色)。Linux は環境変数 `GTK_THEME`、GNOME の `color-scheme`、GTK テーマ名 (`dark` を含むか) の順に調べます。判定できないときはライトです。
  - Windows のメニュー バーと確認のダイアログは OS が描くので、ダークでも明るいままです (プルダウン メニューも OS の色)。
    タイトル バーはダークに合わせます。Linux のタイトル バーはウィンドウ マネージャーの設定に従います。
  - Markdown のプレビュー (ブラウザ) は外観の設定に関係なく、ブラウザ側の設定に従います。
- F5 で再読み込み (git は表示中のブランチの最新を取得し直す。ブランチの一覧は右クリックの「ブランチ一覧を更新」で取り直す)。「表示」メニューで隠しファイルの表示を切り替えられます。

SSH や git のファイルは手元のキャッシュに取り寄せてから開きます。開いた先で編集しても元には反映されません (閲覧用)。

## SSH について

- paramiko がある場合: ssh-agent → 鍵ファイル (`~/.ssh/config` の IdentityFile を含む) → パスワードの順に試します。
  パスワードが要るときはダイアログで尋ねます (メモリ上にだけ保持)。
  未登録のホスト鍵は指紋を表示して確認し、了承すると xviewer 専用の `known_hosts` に記録します。
  `~/.ssh/known_hosts` も参照します (こちらには書き込みません)。
- `ProxyJump` を使う接続先、paramiko が無い場合、環境変数 `XVIEWER_SSH=openssh` を設定した場合は
  `ssh` コマンドを使います。このときはパスワードを入力できないので、鍵認証で繋がる必要があります。
- リモートは POSIX の環境 (Linux など) を想定しています。

## git について

キャッシュに作業ツリーなしの clone (`git clone --bare --filter=blob:none`) を作り、ファイルの中身は開いたものだけ取り寄せます。
認証は git に任せます (ssh は鍵 / ssh-agent、https は credential helper。Windows は Git Credential Manager)。
GUI から呼ぶため、端末でのパスワード入力は無効にしています。

## 設定とキャッシュの場所

| | Linux | Windows |
|---|---|---|
| 設定 (`config.json`, `known_hosts`) | `~/.config/xviewer/` | `%APPDATA%\xviewer\` |
| キャッシュ (git clone、取り寄せたファイル、HTML) | `~/.cache/xviewer/` | `%LOCALAPPDATA%\xviewer\cache\` |
| データ (`mermaid.min.js`) | `${XDG_DATA_HOME:-~/.local/share}/xviewer/` | `%LOCALAPPDATA%\xviewer\` |

環境変数 `XVIEWER_DIR` を設定すると、すべてその下になります (データは `$XVIEWER_DIR/data/`。テスト用)。キャッシュは消しても構いません。

## 開発

```sh
make test      # pytest (GUI テストはウィンドウを隠して実行。表示環境が無ければスキップ)
make check     # 構文確認
```

構成:

```
xviewer/app.py        メインウィンドウ (リソース一覧、ファイル ツリー、非同期実行)
xviewer/dialogs.py    リソースの追加・編集ダイアログ
xviewer/config.py     設定の読み書き (リソース、リソースごとの最後の位置、外観)、データの場所
xviewer/appearance.py 外観の判定 (システム / ライト / ダーク) と配色
xviewer/backends.py   ローカル / SSH (ssh コマンド) / git の読み出し (共通の list_dir / fetch)
xviewer/sshconn.py    SSH (paramiko / SFTP)
xviewer/gitrepo.py    git (URL の判定、ブランチ一覧、bare clone、ls-tree / cat-file)
xviewer/opener.py     ファイルを開く (Markdown → HTML、Mermaid、memo、関連付けアプリ)
xviewer/proc.py       外部コマンドの実行
```

## ライセンス

MIT License。詳細は [LICENSE](LICENSE) を参照。
