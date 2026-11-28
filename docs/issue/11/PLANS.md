# issue #11: Markdown の中の HTML タグの扱いを選べるようにする (文字 / 安全なタグのみ / 全て。memo と同様)

- 状態: 完了 (2026-11-29) <!-- レビュー待ち | 承認済み (YYYY-MM-DD) | 実行中 | 完了 (YYYY-MM-DD) | 中止 -->
- issue: https://github.com/cbtks/xviewer/issues/11
- ブランチ: `feature/issue11-html-mode`
- 作成: 2026-11-29

## 背景と目的

xviewer は、Markdown の中に書かれた生の HTML タグを、今は 1 通りにだけ扱う。これは memo の「安全なタグのみHTML表示」に当たる。
memo の「プレビューの HTML タグ」と同じく、次の 3 つから選べるようにする。

- **テキスト表示 (`text`)**: HTML タグをすべて文字として表示する。
- **安全なタグのみHTML表示 (`safe`、既定)**: 今の動作。
  - タグは HTML として描く。
  - CSP で、スクリプト、イベント属性、`javascript:`、iframe / object、フォームの送信を止める。
  - `<meta` / `<base` は文字にする。
- **全てのタグをHTML表示(危険) (`raw`)**: タグをすべてそのまま描く。`<script>` やイベント属性も動く。

完了条件:

- 「表示」→「Markdown の HTML タグ」のサブメニューで 3 つから選べる。
- 選んだ値は `config.json` の `markdown_html` に保存する。
  - 既定は `safe`。
  - 不明な値は `safe` にする。
- 次に Markdown を開いたときから、選んだ扱いになる。
- どの扱いでも、Mermaid の図と行番号は今までどおり動く。
- どの扱いでも、Markdown の記法で書いたリンクの `javascript:` などは無効のまま (markdown-it-py の `validateLink`)。

## 現状の調査結果

### xviewer

- `xviewer/opener.py`
  - `markdown_to_html_parts(text, *, line_numbers=False)`
    - `MarkdownIt("commonmark", {"html": True, "linkify": False}).enable(["table", "strikethrough"])` を使う。
    - `html` は常に True。
  - `CSP_TEMPLATE`: `default-src 'none'; script-src 'nonce-%s'; img-src * data: file:; style-src 'unsafe-inline'; font-src data: file:; base-uri 'none'; form-action 'none'`
  - `sanitize_body()`: `<meta` / `<base` の `<` を `&lt;` にする。
  - `markdown_to_html(text, title, base_dir=None, *, line_numbers=False, mermaid_src=None, nonce=None)`
    - head の並び: charset → base → CSP → (Mermaid のとき) nonce 付きの script 2 つ → viewport → title → style。
    - body には `sanitize_body()` を当てる。
  - `open_markdown(path, base_dir=None, *, line_numbers=False)`、`open_file(path, *, memo_command, base_dir, md_line_numbers=True)`
- `xviewer/app.py`
  - `:179` `self.var_md_ln`。
  - `:208` 「表示」メニューの checkbutton「Markdown に行番号を付ける」。
  - `:210-213` 「外観」のサブメニュー (`am`)。radiobutton で、`self.menus` に入れて色を当てている (`:225`)。
  - `_open_item()`: 設定を Tk のスレッドで取り出して `work()` に渡す (`md_ln = self.cfg.markdown_line_numbers`)。
- `xviewer/config.py`
  - `appearance` は `appearance.normalize_appearance()` で正規化している。
  - `markdown_line_numbers` は bool 以外なら True。
  - `opener.py` が `config.py` を import するので、`config.py` から `opener.py` は import できない (循環)。
- `tests/test_opener.py`: Mermaid、nonce、CSP、行番号、`<meta` / `<base` のテストがある (140 件中の多く)。
- `tests/test_gui.py`: `test_markdown_line_numbers_menu`、`test_appearance_menu` がメニューのテストの例になる。

### memo (移植元)

- `~/git/memo/memo/preview.py`
  - `HTML_MODES = ("text", "safe", "raw")`、`DEFAULT_HTML_MODE = "safe"`。
  - `normalize_html_mode()`: 正しい値はそのまま、それ以外は safe。
  - `render_html(..., html_mode=..., nonce=None)`
    - `text`: `MarkdownIt` の `html` を False にする。
    - `safe` のときだけ、CSP、nonce、`<meta` の置き換えを行う。
    - `text` / `raw` の head は charset → title → base → script → style で、CSP は無い。script に nonce は付けない。
- `~/git/memo/memo/window.py:62-65`
  - メニューは「プレビューの HTML タグ」。
  - 選択肢は「テキスト表示」「安全なタグのみHTML表示」「全てのタグをHTML表示(危険)」。
- memo の README (182〜186 行目): 3 つの説明と、「どの設定でも、Markdown の記法で書いたリンクの `javascript:` などは無効になる」。
- テスト (`~/git/memo/tests/test_preview.py`)
  - `test_raw_mode_keeps_tags` (39)、`test_text_mode_escapes_html` (45)、`test_text_mode_keeps_mermaid_script` (54)
  - `test_line_numbers_text_and_raw` (318)、`test_normalize_html_mode` (458)
  - `test_mermaid_script_in_head` (578)、`test_no_script_after_body_content` (585)
  - `test_default_is_safe` (604)、`test_raw_and_text_have_no_csp_or_nonce` (619)
  - `test_invalid_html_mode_falls_back_to_safe` (631)、`test_nonce_invalid` (657)

### 関連

- #8 (行番号、PR #9)、#10 (Mermaid、PR #12)。
- cbtks/memo#76、#83 (memo での導入と引数の整理)。

## プロジェクトの流儀

出典: `CLAUDE.md`、`git log`、PR #9 / #12。

- テスト
  - 静的確認: `make check`
  - 全件: `make test`
  - 部分実行: `python3 -m pytest -q tests/<ファイル>.py`
  - `python3` は venv のものを使う。
- `opener.py` / `config.py` は tkinter を import しない。
- ファイルを開く処理は `App._async()` で別スレッドに出す。設定値は Tk のスレッドで取り出して渡す。
- メニューの色は `self.menus` に入れて当てる。
- 設定の項目を足すときは、`Config.load()` / `save()`、`tests/test_config.py`、CLAUDE.md の「設定ファイル」を揃える。
- 画面の文言、コメント、ドキュメントは日本語で書く。
- コミット
  - 日本語で、1 行目に要約を書き、末尾に `(#11)` を付ける。
  - push の前に余分なコミットを足さない。PLANS.md の進捗は、修正のコミットか、PR の URL の記録と一緒にコミットする。
- PR
  - 本文は「概要」「変更内容」「テスト」の節に分け、`Closes #11` を書く。
  - push と PR の作成の前に、利用者の承認を得る。

## 方式

memo の 3 つの扱いと同じ名前・同じ意味にする。値の正規化は、循環 import を避けるため `config.py` に置く。
次の 2 点は、利用者に決めていただく。

### A. 「テキスト表示」のときの CSP と `<meta` の置き換え

| 案 | 内容 | 利点 | 欠点 |
|---|---|---|---|
| A1 | memo と同じにする。CSP と `<meta` の置き換えは safe のときだけで、text では無し。Mermaid の script に nonce を付けない | memo と同じ作り | 守りが MarkdownIt の `html: False` だけになる |
| A2 | text でも safe と同じ CSP (nonce) と置き換えを当てる。raw だけ CSP 無し | 二重に守る。HTML は文字になるので、表示は A1 と変わらない。CSP を外すのが raw だけになり、条件が単純 | memo と作りが違う |

推奨は A2 だった。xviewer は他人のリポジトリやリモートの文書を開くことが多いので、外せる守りは「危険」と明示した raw だけにしたい。

**決定 (2026-11-29): A2。** text でも safe と同じ CSP (nonce) と置き換えを当てる。raw だけ CSP 無し。

### B. 「全てのタグをHTML表示(危険)」を選ぶときの確認

| 案 | 内容 | 利点 | 欠点 |
|---|---|---|---|
| B1 | memo と同じく、メニューの文言に「(危険)」と付けるだけ | memo と同じ。操作が増えない | 誤って選んだまま、他人の文書を開くことがある |
| B2 | raw を選んだときに `messagebox.askyesno` で確かめる。「いいえ」なら元の値に戻す | 誤操作を防ぐ | memo と違う。選ぶたびに 1 回操作が増える |

推奨は B1 だった。メニューは毎回選ぶものではなく、文言で十分に伝わる。

**決定 (2026-11-29): B1。** 文言の「(危険)」だけで、確認のダイアログは出さない。

## スコープ

### 対象

- `xviewer/config.py`
  - `MARKDOWN_HTML_MODES`、`DEFAULT_MARKDOWN_HTML`、`normalize_markdown_html()`
  - 設定 `markdown_html`
- `xviewer/opener.py`
  - `html_mode` 引数 (`markdown_to_html_parts`、`markdown_to_html`、`open_markdown`、`open_file`)
  - 扱いごとの CSP、置き換え、script の nonce
- `xviewer/app.py`: 「表示」→「Markdown の HTML タグ」のサブメニュー、保存、`open_file` への受け渡し。
- `tests/test_opener.py`、`tests/test_config.py`、`tests/test_gui.py`
- `README.md`、`CLAUDE.md`

### 非スコープ

- 文書やリソースごとに扱いを変えること (例: ローカルは raw、リモートは safe): 要望に無い。memo も全体で 1 つ。
- 「安全なタグ」をタグの許可リストで絞ること (サニタイザの導入): CSP で止める今の方式を変えることになり、別の設計になる。
- raw のときにローカルのファイルを読まれる危険への追加の対策: Chrome は `file://` のページから他の `file://` を fetch できない (既定)。危険は「(危険)」の文言と README で伝える。

## ステップ

### S1. 準備  [x] 完了
- 担当: メイン
- 依存: なし
- 作業:
  - `git switch main && git pull --ff-only`
  - `git switch -c feature/issue11-html-mode`
  - `docs/issue/11/PLANS.md` をコミットする。メッセージは `issue #11 の対応計画を追加 (#11)`。
- 完了条件: `git status` がクリーンで、`feature/issue11-html-mode` 上にいる。

### S2. 修正: config.py と opener.py  [x] 完了
- 担当: general-purpose
- 依存: S1
- 対象: `xviewer/config.py`、`xviewer/opener.py`
- 作業:
  - **`config.py`**
    - `MARKDOWN_HTML_MODES = ("text", "safe", "raw")` と `DEFAULT_MARKDOWN_HTML = "safe"` を足す。
    - `normalize_markdown_html(value) -> str` を足す。正しい値の str ならそのまま、それ以外 (None、bool、不明な文字列) は `"safe"` を返す。
    - `Config`
      - `self.markdown_html = DEFAULT_MARKDOWN_HTML` を足す。
      - `load()` では `normalize_markdown_html(data.get("markdown_html"))` にする。
      - `save()` に `"markdown_html"` を足す。
  - **`opener.py`**
    - `config` から `normalize_markdown_html` を import する。
    - `markdown_to_html_parts(text, *, line_numbers=False, html_mode="safe")`: `html_mode == "text"` のとき、`MarkdownIt` の `html` を False にする。
    - `markdown_to_html(..., html_mode="safe", ...)`
      - 最初に `html_mode = normalize_markdown_html(html_mode)` にする。
      - nonce の検証 (`_NONCE_RE`) は、どの扱いでも行う (memo と同じ)。
      - **raw**
        - CSP の `<meta>` を置かず、`sanitize_body()` も当てない。
        - Mermaid の script は nonce を付けずに置く (場所は head、CSP の位置を除いて同じ並び)。
      - **safe**: 今のまま。
      - **text** (A2): safe と同じく、CSP、nonce、`sanitize_body()` を当てる。
    - `open_markdown(..., html_mode="safe")` と `open_file(..., md_html="safe")` を足し、`markdown_to_html` まで渡す。
    - `CSP_TEMPLATE` と `sanitize_body` の上のコメントに、safe と text のときだけ当てること (raw では外すこと) を書き足す。
- 完了条件:
  - `make check` が通る。
  - `make test` が通る (既存のテストは既定の safe のままで変わらない)。
  - その場の python で、次を確かめる。
    - `markdown_to_html("<b>x</b>\n\n<script>alert(1)</script>\n", "t", html_mode=...)` の body
      - text: `&lt;b&gt;` と `&lt;script&gt;` がある。
      - raw: `<b>x</b>` と `<script>alert(1)</script>` がそのままある。
    - raw の head に `Content-Security-Policy` が無い。

### S3. 修正: app.py  [x] 完了
- 担当: general-purpose
- 依存: S2
- 対象: `xviewer/app.py`
- 作業:
  - **メニュー**
    - `self.var_md_html = tk.StringVar(value=cfg.markdown_html)` を足す。
    - 「表示」メニューの「Markdown に行番号を付ける」の次に、サブメニュー「Markdown の HTML タグ」(`hm_html = tk.Menu(vm, tearoff=False)`) を足す。
    - 選択肢は radiobutton で、ラベルは memo と同じ「テキスト表示」「安全なタグのみHTML表示」「全てのタグをHTML表示(危険)」。値は `text` / `safe` / `raw`。
    - `command=self._on_md_html` にする。
    - サブメニューを `self.menus` に足す (色を当てるため)。
  - **`_on_md_html()`**
    - `self.cfg.markdown_html = normalize_markdown_html(self.var_md_html.get())` にして、`self._schedule_save()` を呼ぶ。
    - (B1) 確認のダイアログは出さない。
  - **`_open_item()`**
    - Tk のスレッドで `md_html = self.cfg.markdown_html` を取り出す。
    - `opener.open_file(..., md_html=md_html)` に渡す。
- 完了条件:
  - `make check` が通る。
  - `python3 -m pytest -q tests/test_gui.py` が通る。

### S4. テストの追加  [x] 完了
- 担当: general-purpose
- 依存: S3
- 対象: `tests/test_opener.py`、`tests/test_config.py`、`tests/test_gui.py`
- 作業: memo の `tests/test_preview.py` の該当するテスト (「現状の調査結果」の一覧) を元に、次を書く。
  - **`test_opener.py`**
    - raw: タグとスクリプトがそのまま残る。CSP も nonce も無い。`<meta` は置き換えない。
    - text
      - HTML が文字になる (`&lt;b&gt;`、`&lt;script&gt;`)。
      - Mermaid の図と script は残る。
      - (A2) safe と同じ CSP (nonce) があり、`<meta` が置き換えられる。
    - safe が既定。不明な値 (`None`、`"bogus"`、`True`) は safe と同じ出力になる (nonce を固定して比べる)。
    - 行番号: text と raw でも番号が付く (memo の `test_line_numbers_text_and_raw`)。
    - Mermaid の script
      - どの扱いでも head にあり、`</head>` の後に無い (memo の `test_mermaid_script_in_head`、`test_no_script_after_body_content` を 3 つの扱いで)。
      - raw では nonce が付かない。
    - 不正な nonce は、どの扱いでも `ValueError` になる。
    - どの扱いでも、Markdown の記法のリンク `[x](javascript:alert(1))` は `href="javascript:` にならない。
    - `open_file(..., md_html="raw")` が `markdown_to_html` まで渡る (`webbrowser.open` を差し替えて、書いた HTML に CSP が無いことを見る)。
  - **`test_config.py`**
    - `test_roundtrip` に `markdown_html = "raw"` を足す。
    - 項目が無いときと不正な値 (`"bogus"`、`1`、`null`) のときは `"safe"` になる。
    - `normalize_markdown_html` の単体テスト。
  - **`test_gui.py`**
    - 「表示」に「Markdown の HTML タグ」のサブメニューがあり、3 つのラベルが並ぶ。
    - `invoke` で切り替えると `cfg.markdown_html` が変わり、`_schedule_save` が呼ばれる。
- 完了条件: `python3 -m pytest -q tests/test_opener.py tests/test_config.py tests/test_gui.py` が通る。

### S5. テスト全件  [x] 完了
- 担当: メイン
- 依存: S4
- 作業: `make check && make test`
- 完了条件: 全件が通る。

### S6. 手動確認  [x] 完了
- 担当: メイン (確認は利用者)
- 依存: S5
- 作業:
  - 確認用の Markdown を作る。中身は次のとおり。
    - `<details><summary>開く</summary>中身</details>`
    - `<b>太字</b>`
    - `<script>document.title='raw で実行された'</script>`
    - `<img src=x onerror="document.body.style.background='red'">`
    - Mermaid の図
    - `[リンク](javascript:alert(1))`
  - 3 つの扱いで HTML を作る。ブラウザのダイアログで確認作業が止まらないよう、`alert` は使わない。
  - Chrome で開いて確かめる (拡張機能の影響を避けるため、シークレット ウィンドウで)。
    - text: タグが文字で見える。図は描かれる。
    - safe: details が開閉できる。タイトルが変わらず、背景も赤くならない。図は描かれる。
    - raw: タイトルが変わり、背景が赤くなる。図は描かれる。
    - どれでも、リンクが javascript: として働かない。
  - `make run` で、メニューから 3 つを選べること、再起動後も選択が残ることを確かめる。
- ⏸ 利用者確認: 3 つの扱いの表示と、メニューの操作を見ていただく。
- 完了条件: 確認の結果を進捗ログに記録した。

### S7. レビュー  [x] 完了
- 担当: メイン (`/code-review`)
- 依存: S6
- 作業: `main` との差分をレビューする。指摘は修正するか、採らない理由を進捗ログに記録する。
- 完了条件: 対応していない指摘が無い。修正したときは S5 をやり直して全件が通る。

### S8. ドキュメント  [x] 完了
- 担当: general-purpose
- 依存: S7
- 対象: `README.md`、`CLAUDE.md`
- 作業:
  - **`README.md`**: Markdown の説明に「表示」→「Markdown の HTML タグ」の 3 つを足す。
    - 書き方は memo の README の 182〜186 行目に倣う。
    - 既定は safe で、設定に保存し、次に開いたときから反映すること。
    - raw は `<script>` やイベント属性も動くので、信頼できる文書にだけ使うこと。
    - どの設定でも、Markdown の記法のリンクの `javascript:` は無効になること。
    - 既存の `<meta` / `<base` の説明が「テキスト表示」と「安全なタグのみ」のときの話であることが分かるよう、位置を整える。
  - **`CLAUDE.md`**
    - 「設定ファイル」に `markdown_html` (`text` / `safe` / `raw`。不明な値は `safe`) を足す。
    - 「守ること」の script の行に、raw のときだけ CSP と置き換えを外すことを足す。
- 完了条件: 記載が実装と合っている。

### S9. PR の作成  [x] 完了
- 担当: メイン
- 依存: S8
- 作業:
  - `git push -u origin feature/issue11-html-mode` で push する。
  - `gh pr create` で PR を作る。
    - 題は `Markdown の中の HTML タグの扱いを選べるようにする (#11)`。
    - 本文は「概要」「変更内容」「テスト」の節に分け、`Closes #11` を書く。
  - PR の URL を PLANS.md に記録してコミットし、push する。
- ⏸ 利用者確認: push と PR の作成の前に、コミットの一覧と PR の本文の案を示して承認を得る。
- 完了条件: PR の URL を記録した。

### S10. 後始末  [x] 完了
- 担当: メイン
- 依存: S9
- 作業:
  - 非スコープの項目と作業中に見つけた別件を issue にするかどうか、利用者に確認する。承認されたものを起票する。
  - PLANS.md を完了にする。
- ⏸ 利用者確認: 起票する項目
- 完了条件: 起票した issue の番号を記録した。

## リスクと未決事項

- **決定 A (2026-11-29)**: A2 (text でも safe と同じ CSP と置き換え)。
- **決定 B (2026-11-29)**: B1 (文言の「(危険)」だけ)。
- リスク: raw では、他人の文書のスクリプトがブラウザで動く。
  - Chrome の `file://` のページは、既定では他の `file://` を fetch できない。
  - ただし、外部への通信 (画像の読み込みや `fetch`) はできる。
  - 文言の「(危険)」と README で伝える。
- リスク: 設定は全体で 1 つなので、raw にしたまま他人のリポジトリの Markdown を開くことがある。B1 に決めたので、README で注意を促す。

## 進捗ログ

<!-- plans-exec が追記する。YYYY-MM-DD S<番号>: <結果・判明したこと> -->
- 2026-11-29 S1: ブランチ feature/issue11-html-mode を作り、計画をコミットした
- 2026-11-29 S2: config に markdown_html と normalize_markdown_html を、opener に html_mode を足した。text は HTML を文字にし CSP と置き換えも当てる (A2)、raw は CSP・nonce・置き換えなし。既存の 140 件は通る
- 2026-11-29 S3: 「表示」→「Markdown の HTML タグ」のサブメニュー (memo と同じ 3 つのラベル) を足し、self.menus に入れた。開くときに Tk のスレッドで値を取り出して渡す。make test 140 passed
- 2026-11-29 S4: 3 つの扱い (raw はタグがそのまま・CSP と nonce なし、text は文字になり CSP あり)、既定と不明な値、行番号、Mermaid の script の位置、不正な nonce、javascript: のリンク、open_file からの受け渡し、設定、メニューのテストを追加した
- 2026-11-29 S5: make check と make test が通った (185 passed)
- 2026-11-29 S6: headless Chrome と、利用者のシークレット ウィンドウで確認。text はタグが文字、safe は details が動きスクリプトとイベント属性が止まる、raw はタイトルと背景が変わる、3 つとも図が描かれ javascript: のリンクは動かない。make run でメニューの選択と再起動後の保存も問題なし
- 2026-11-29 S7: /code-review (medium) の指摘 4 件。(1) raw を確認なしで保存する → 方式 B で利用者が B1 (確認なし) に決めたので採らない。README で注意を促す (S8)。(2) markdown_to_html_parts が html_mode を正規化しない → 正規化するように直し、テストを追加。(3) markdown_to_html の docstring の文がつながっている → 直した。(4) CLAUDE.md と README に markdown_html が無い → S8 で書く (markdown_line_numbers は記載済みで、指摘は誤り)。make test 188 passed
- 2026-11-29 S8: README に「Markdown の HTML タグ」の 3 つの扱いと raw の注意を書き、<meta / <base の説明を text と safe の話にした。CLAUDE.md の設定ファイルに markdown_html を、守ることに raw のときだけ CSP を外すことを足した
- 2026-11-29 S9: PR #13 を作成した (https://github.com/cbtks/xviewer/pull/13)
- 2026-11-29 S10: 非スコープの項目 (文書・リソースごとの扱い、許可リストのサニタイザ、raw での追加の対策) は起票しない (利用者の判断)

## 改訂履歴

- 2026-11-29 初版
- 2026-11-29 承認。A2 と B1 に決め、S2 / S3 / S4 / S8 をそれに合わせた
