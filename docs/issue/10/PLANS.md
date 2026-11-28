# issue #10: Markdown の mermaid のコードブロックを図として表示する (memo と同様)

- 状態: 完了 (2026-11-29) <!-- レビュー待ち | 承認済み (YYYY-MM-DD) | 実行中 | 完了 (YYYY-MM-DD) | 中止 -->
- issue: https://github.com/cbtks/xviewer/issues/10
- ブランチ: `feature/issue10-mermaid`
- 作成: 2026-11-28

## 背景と目的

Markdown の ```` ```mermaid ```` のコードブロックは、今はふつうのコードとして表示している。
memo のプレビューと同じく、Mermaid の図として描く。

完了条件:

- ```` ```mermaid ```` (言語名の大文字小文字は問わない) のブロックが、ブラウザで図として描かれる。
- mermaid.js を読む場所
  - xviewer のデータ用ディレクトリに置いた `mermaid.min.js` があればそれを使う。
  - 無ければ CDN (jsDelivr、版は 11.4.1 に固定、SRI で検証) から読む。
  - Mermaid のブロックが無い文書では、`<script>` を入れない (外部と通信しない)。
- 安全性
  - 文書の `<script>`、イベント属性、`javascript:` は、今までどおり CSP で止まる。
  - 実行できるのは、xviewer が head に置く 2 つの `<script>` (nonce 付き) だけ。
- 行番号 (#8): Mermaid の図の行には、コードとしての番号を付けない。ブロックの開始行の番号だけを付ける (memo と同じ)。
- mermaid.js を読めない (オフラインなど) ときは、図にならず原文が表示される。
- ブラウザがダーク (`prefers-color-scheme: dark`) のときは、Mermaid のダークの配色 (`theme: "dark"`) で描く。

## 現状の調査結果

### xviewer

- `xviewer/opener.py`
  - `:265` `markdown_to_html_body(text, *, line_numbers=False)`
    - fence の描画規則は、行番号を付けるときだけ足している。
    - その fence 規則は、`_number_code` でコードの各行に番号を入れる。
  - `:194` `_mark_line_numbers` と `:227` `_render_numbered`: #8 で memo から移したとき、`_is_mermaid` の分岐を除いた。
    - `first.type == "fence"` と `lead.type == "fence"` の条件が、memo では `... and not _is_mermaid(...)` になっている。
  - `:316` `CSP` は `default-src 'none'; img-src * data: file:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'`。`script-src` が無いので、すべてのスクリプトを禁じている。
  - `:332` `markdown_to_html(text, title, base_dir=None, *, line_numbers=False)`
    - head は charset → `<base>` → CSP → viewport → title → style の順。
    - body は `sanitize_body()` を通す (`<meta` / `<base` の `<` を `&lt;` にする)。
  - `:351` `open_markdown()`: `cache_dir()/html/<hash>/<stem>.html` に書いて、`webbrowser.open()` で開く。
- `xviewer/config.py:28`
  - `config_dir()`: `XVIEWER_DIR` があればそこ。無ければ、Windows は `%APPDATA%\xviewer`、Linux は `$XDG_CONFIG_HOME/xviewer`。
  - `:37` `cache_dir()` も同じ作り。
  - データ用のディレクトリ (`~/.local/share/xviewer`) を返す関数は無い。
- `Makefile`: `make install` は、プログラムを `$(PREFIX)/share/xviewer/xviewer/` に入れる (`APPDIR`)。
  - `make uninstall` は、入れたファイルだけを消して `-rmdir` する。ほかのファイルがあれば、ディレクトリは残る。
- `tests/conftest.py`: autouse の fixture で `XVIEWER_DIR` を一時ディレクトリに向けている。`XDG_DATA_HOME` は変えていない。
- `tests/test_opener.py:85`: `"script-src" not in head` を確かめている。この変更で直す。

### memo (`~/git/memo/memo/preview.py`、移植元)

- 定数
  - `MERMAID_CDN = "https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js"`
  - `MERMAID_CDN_INTEGRITY = "sha384-rbtjAdnIQE/aQJGEgXrVUlMibdfTSa4PQju4HDhN3sR2PmaKFzhEafuePsl9H/9I"`
- `mermaid_local_path(env)`: `${XDG_DATA_HOME:-~/.local/share}/memo/mermaid.min.js`。
  - `mermaid_src(env)` は、そのファイルがあれば `file://` の URI を、無ければ CDN を返す。
- fence 規則
  - `_is_mermaid(tok)` (info の最初の語が `mermaid`、大文字小文字を問わない) なら、`<pre class="mermaid">エスケープした中身</pre>` を返し、見つけたことを記録する。
  - 行番号を付けるときも、Mermaid にはコードの番号を入れない。
- head (safe のとき): charset → base → CSP → script → title → style。
  - CSP は `script-src 'nonce-<nonce>'` を含む。nonce は `secrets.token_urlsafe(16)`。
  - script は次の 2 つで、Mermaid のブロックがあるときだけ置く。
    - `<script nonce=".." src=".." integrity=".." crossorigin="anonymous"></script>`。integrity と crossorigin は CDN のときだけ付ける。
    - `<script nonce="..">mermaid.initialize({startOnLoad: true});</script>`
  - script を body の後に置くと、文書の閉じていないタグ (`<script a=` など) に属性として取り込まれ、nonce を取られる (cbtks/memo#79)。そのため head に置く。
- 外観: memo の README によると、Mermaid の図は明るい配色のまま (`mermaid.initialize` に theme を渡していない)。
- テスト (`~/git/memo/tests/test_preview.py`)
  - `test_mermaid_*`: 77〜130 行目
  - `test_line_numbers_mermaid_unchanged`: 307 行目
  - `test_line_numbers_blockquote_starting_with_table_or_mermaid`: 436 行目
  - `test_safe_mermaid_*`、`test_safe_document_script_has_no_nonce`、`test_safe_head_order_mermaid`、`test_safe_mermaid_script_before_document`、`test_mermaid_script_in_head`、`test_no_script_after_body_content`: 523〜590 行目
- この環境には、memo 用の `~/.local/share/memo/mermaid.min.js` がある。

### 関連

- #8 (PR #9): 行番号。Mermaid の分岐をこの issue に回した。
- #11: HTML タグの扱いの切り替え。CSP と script の組み立てが重なるので、#10 を先に入れる。
- cbtks/memo#79: script を head に置く理由。

## プロジェクトの流儀

出典: `CLAUDE.md`、`git log`、PR #2 / #9。

- テスト
  - 静的確認: `make check`
  - 全件: `make test`
  - 部分実行: `python3 -m pytest -q tests/<ファイル>.py`
  - `python3` は venv のものを使う。
- `opener.py` / `config.py` は tkinter を import しない。
- 設定・キャッシュ・データの場所は `config.py` の関数を通す。テストでは、`XVIEWER_DIR` で一時ディレクトリに向く。
- 外部のパッケージやファイルは任意にとどめる。mermaid.js が無くても、原文の表示にとどまるようにする。
- 画面の文言、コメント、ドキュメントは日本語で書く。
- コミット: 日本語で、1 行目に要約を書き、末尾に `(#10)` を付ける。
- PR
  - 本文は「概要」「変更内容」「テスト」の節に分け、`Closes #10` を書く。
  - push と PR の作成の前に、利用者の承認を得る。
- ドキュメント: `README.md`、`CLAUDE.md`。

## 方式

作りは memo の safe のときと同じにする。nonce 付きの CSP と、head に置く 2 つの script を使う。
次の 2 点だけは、利用者に決めていただく。

### A. ローカルの `mermaid.min.js` を探す場所

| 案 | 内容 | 利点 | 欠点 |
|---|---|---|---|
| A1 | xviewer のデータ用ディレクトリだけを探す。新しく `config.data_dir()` を作る。<br>Linux: `${XDG_DATA_HOME:-~/.local/share}/xviewer/mermaid.min.js`<br>Windows: `%LOCALAPPDATA%\xviewer\mermaid.min.js`<br>`XVIEWER_DIR` があるとき: `$XVIEWER_DIR/data/mermaid.min.js` | memo と同じ考え方で、xviewer だけで完結する | memo 用に置いたファイルを使い回せない。置き場所が 2 つになる |
| A2 | A1 の場所に無ければ、memo の場所 (`${XDG_DATA_HOME:-~/.local/share}/memo/mermaid.min.js`) も探す。Linux だけ | すでに memo 用に置いてあれば、そのまま使える (この環境はこれに当たる) | 探す場所が 2 つになる。テストで実際の `~/.local/share` を見ないよう、conftest で `XDG_DATA_HOME` を一時ディレクトリに向ける必要がある |
| A3 | ローカルは探さず、CDN だけ | いちばん簡単 | オフラインで使えない。Mermaid を含む文書を開くたびに外部と通信する |

推奨は A2 だった。

**決定 (2026-11-28): A1。** xviewer のデータ用ディレクトリだけを探す。

### B. ダークのときの Mermaid の配色

| 案 | 内容 | 利点 | 欠点 |
|---|---|---|---|
| B1 | memo と同じく、明るい配色のままにする (`mermaid.initialize({startOnLoad: true})`) | memo と同じ | ブラウザがダークのとき、暗い背景に明るい図が出る |
| B2 | ブラウザのダーク設定 (`prefers-color-scheme`) を見て、`theme: "dark"` を渡す | 背景に合う | memo と違う。表示した後にブラウザの設定を変えても、図は変わらない |

推奨は B1 だった。

**決定 (2026-11-28): B2。** memo も同じにする (cbtks/memo#88 として登録した)。

## スコープ

### 対象

- `xviewer/opener.py`: Mermaid の描画、mermaid.js の場所、nonce、CSP、head の script、行番号の Mermaid の分岐。
- `xviewer/config.py`: `data_dir()` を足す。
- `tests/test_opener.py`、`tests/test_config.py`
- `README.md`、`CLAUDE.md`

### 非スコープ

- `mermaid.min.js` を自動で取り寄せる機能: 外部と通信する操作を増やすため。README に `curl` での置き方を書くにとどめる (memo と同じ)。
- `make install` で `mermaid.min.js` を入れること: 外部から取ってくる処理を Makefile に入れることになるため。
- HTML タグの扱いの切り替え: #11 で対応する。
- Mermaid 以外の図 (PlantUML など) や数式 (KaTeX など): 要望に無い。

## ステップ

### S1. 準備  [x] 完了
- 担当: メイン
- 依存: なし
- 作業:
  - `git switch main && git pull --ff-only`
  - `git switch -c feature/issue10-mermaid`
  - `docs/issue/10/PLANS.md` をコミットする。メッセージは `issue #10 の対応計画を追加 (#10)`。
- 完了条件: `git status` がクリーンで、`feature/issue10-mermaid` 上にいる。

### S2. 修正: mermaid.js の場所 (config.py と opener.py)  [x] 完了
- 担当: general-purpose
- 依存: S1
- 対象: `xviewer/config.py`、`xviewer/opener.py`
- 作業 (A1)
  - **`config.py`**: `data_dir() -> Path` を足す。`cache_dir()` と同じ作りにする。
    - `XVIEWER_DIR` があるとき: `Path(XVIEWER_DIR) / "data"`
    - Windows: `%LOCALAPPDATA%\xviewer` (`LOCALAPPDATA` が無ければ `~/AppData/Local/xviewer`)
    - それ以外: `${XDG_DATA_HOME:-~/.local/share}/xviewer`
  - **`opener.py`**
    - 定数 `MERMAID_CDN` と `MERMAID_CDN_INTEGRITY` を memo と同じ値で足す。
    - `mermaid_local_path() -> Path` を足す。`data_dir() / "mermaid.min.js"` を返す。
    - `mermaid_src() -> str` を足す。`mermaid_local_path()` がファイルならその `as_uri()` を返し、無ければ `MERMAID_CDN` を返す。
  - テストでは `XVIEWER_DIR` (conftest) により `data_dir()` が一時ディレクトリを指すので、conftest は変えない。
- 完了条件:
  - `make check` が通る。
  - `make test` が通る (既存のテストだけ)。

### S3. 修正: Mermaid の描画と script (opener.py)  [x] 完了
- 担当: general-purpose
- 依存: S2
- 対象: `xviewer/opener.py`
- 作業:
  - `_is_mermaid(tok)` を memo から移す。
  - **`markdown_to_html_body()`**
    - fence の規則は、行番号の有無にかかわらず常に足す。
      - `_is_mermaid` なら `<pre class="mermaid">{html.escape(tok.content)}</pre>\n` を返し、`env["xv_mermaid"] = True` を記録する。
      - それ以外は今までどおり。行番号を付けるときだけ `_number_code` を当てる。
    - 行番号を付けないときも、`md.parse` と `md.renderer.render` で描き、`env` を受け取れるようにする。今の `md.render(text)` と同じ出力になること。
    - 戻り値を `(body, has_mermaid)` にする。関数名は `markdown_to_html_parts` に変える。`markdown_to_html_body` は呼び出し側がテストだけなので、テストも合わせて直す (S4)。
  - **行番号**: `_mark_line_numbers` と `_render_numbered` の fence の条件に、memo と同じく `and not _is_mermaid(...)` を戻す。
  - **`markdown_to_html(..., *, line_numbers=False, mermaid_src=None, nonce=None)`**
    - `nonce` が None なら `secrets.token_urlsafe(16)` にする。渡されたときは `[A-Za-z0-9_-]+` でなければ `ValueError` にする (memo の `_NONCE_RE`)。
    - CSP は `"default-src 'none'; script-src 'nonce-%s'; img-src * data: file:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"` にする。
      - `font-src` は memo と同じく `data: file:` を足す。Mermaid の図でフォントを使うことがあるため。
      - 定数は `CSP` から `CSP_TEMPLATE` (`%s` に nonce) に変える。
    - Mermaid のブロックがあるときだけ、CSP の直後に 2 つの `<script nonce="...">` を置く。
      - src は、`mermaid_src` 引数か、None なら `mermaid_src()` の値。
      - integrity と crossorigin は CDN のときだけ付ける。
      - 初期化は (B2) `mermaid.initialize({startOnLoad: true, theme: matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "default"});` にする。
        - コメントに次の 2 点を書く。
          - ブラウザの明暗に合わせること。
          - 表示した後に設定を変えても描き直さないこと。
    - head の並びは charset → `<base>` → CSP → script → viewport → title → style にする。
    - コメントに次の理由を書く。
      - script を head に置く理由 (cbtks/memo#79)。
      - nonce で許すのは xviewer の script だけで、文書の `<script>` は CSP で止まること。
  - **`open_markdown()`**: 今までどおり `markdown_to_html()` を呼ぶ (mermaid_src と nonce は既定値)。
- 完了条件:
  - `make check` が通る。
  - ```` ```mermaid\nA --> B\n``` ```` を `markdown_to_html` に通した出力について、次を確かめる (その場の python で)。
    - `<pre class="mermaid">A --&gt; B\n</pre>` がある。
    - 2 つの script が head にある。
    - CSP に `script-src 'nonce-` がある。
  - Mermaid の無い文書の出力には `<script` が無い。

### S4. テストの追加と修正  [x] 完了
- 担当: general-purpose
- 依存: S3
- 対象: `tests/test_opener.py`、`tests/test_config.py`
- 作業: memo の `tests/test_preview.py` の該当するテストを移す (html_mode に関わるものは safe として読み替える)。
  - **Mermaid**
    - `test_mermaid_block`: `Mermaid` のような大文字でも図になる。
    - ほかの言語の fence は変わらない。
    - script は 1 回だけ置く。
    - CDN のときは integrity が付き、`file://` のときは付かない。
    - Mermaid が無ければ script も無い。
    - 初期化の script に `prefers-color-scheme: dark` と `"dark"` / `"default"` の theme が入る (B2)。
  - **mermaid.js の場所**
    - `data_dir()` が `XVIEWER_DIR` / Windows / XDG の場合に正しい場所を返す (`test_config.py`)。
    - `mermaid_src()`
      - 何も無ければ CDN を返す。
      - data_dir にあればそれを返す。
  - **nonce と CSP**
    - nonce を渡すと、script と CSP に同じ値が入る。
    - 不正な nonce は `ValueError` になる。
    - 渡さなければ毎回違う値になる。
    - 文書の `<script>` には nonce が付かない。
    - head の並びは charset < base < CSP < script < title。
    - 文書が閉じていないタグで終わっても、nonce は head の 2 か所にだけある (memo の `test_safe_mermaid_script_before_document` の 6 つの入力)。
    - `</head>` の後に `mermaid.initialize` も `mermaid.min.js` も無い。
  - **行番号**
    - `test_line_numbers_mermaid_unchanged`: 図の前にブロックの番号が 1 つだけ付き、図の中に番号が無い。
    - 引用の先頭が Mermaid のとき、番号は `[2]` (`"\n> ```mermaid\n> A\n> ```\n"`)。
  - **既存のテストの修正**
    - `test_markdown_blocks_active_content` の `"script-src" not in head` を、`"script-src 'nonce-"` が CSP にあることに替える。
    - `markdown_to_html_body` を使うテストを `markdown_to_html_parts` に合わせる。
- 完了条件: `python3 -m pytest -q tests/test_opener.py tests/test_config.py` が通る。

### S5. テスト全件  [x] 完了
- 担当: メイン
- 依存: S4
- 作業: `make check && make test`
- 完了条件: 全件が通る。

### S6. 手動確認  [x] 完了
- 担当: メイン (確認は利用者)
- 依存: S5
- 作業: 確認用の Markdown (フローチャート、シーケンス図、行番号あり / なし) から HTML を作り、Chrome で開く。次の 3 通りを用意する。
  1. ローカルの mermaid.js を使うもの
     - `mermaid_src` に、すでにある `~/.local/share/memo/mermaid.min.js` の `file://` の URI を渡して作る。
     - xviewer の実際のデータ用ディレクトリには置かない。
  2. CDN を使うもの (`mermaid_src=MERMAID_CDN` を渡して作る)
  3. 読めない src のもの (`file:///nonexistent.js`)
- 確かめること:
  - 1 と 2 で図が描かれる。
  - ライトとダークの両方で見て、図の配色がブラウザの明暗に合う。
  - 3 では原文が表示される。
  - 文書に書いた `<script>alert(1)</script>` が動かない。
  - 行番号が図の左にだけ出る。
- ⏸ 利用者確認: 図の表示を見ていただく。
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
  - **`README.md`** の Markdown の説明に次を足す。
    - ```` ```mermaid ```` は図として描くこと。
    - mermaid.js を読む場所の順。xviewer のデータ用ディレクトリ → CDN。
      - Linux: `${XDG_DATA_HOME:-~/.local/share}/xviewer/mermaid.min.js`
      - Windows: `%LOCALAPPDATA%\xviewer\mermaid.min.js`
      - Linux の既定の場所は `make install` の導入先と同じ。`make uninstall` をしても、`mermaid.min.js` は残る。
    - CDN から読むときだけ外部と通信すること。版は 11.4.1 に固定し、SRI で検証すること。
    - オフラインで使うための `curl` の例 (置き場所は Linux と Windows の両方)。
    - 読めないときは原文が出ること。
    - 図の配色は、開いたときのブラウザの明暗に合わせること。
  - **`CLAUDE.md`**
    - 構成の opener.py の行に「Mermaid」を足す。
    - 設定・キャッシュの場所の記述に `data_dir()` を足す。
    - 「守ること」に 1 行足す。内容は、Markdown の HTML で実行してよい script は、xviewer が head に置く nonce 付きのものだけであること。
- 完了条件: 記載が実装と合っている。

### S9. PR の作成  [x] 完了
- 担当: メイン
- 依存: S8
- 作業:
  - `git push -u origin feature/issue10-mermaid` で push する。
  - `gh pr create` で PR を作る。
    - 題は `Markdown の mermaid のコードブロックを図として表示する (#10)`。
    - 本文は「概要」「変更内容」「テスト」の節に分け、`Closes #10` を書く。
  - PR の URL を PLANS.md に記録してコミットし、push する。
- ⏸ 利用者確認: push と PR の作成の前に、コミットの一覧と PR の本文の案を示して承認を得る。
- 完了条件: PR の URL を記録した。

### S10. 後始末  [x] 完了
- 担当: メイン
- 依存: S9
- 作業:
  - 非スコープの項目と作業中に見つけた別件を、issue にするかどうか利用者に確認する。承認されたものを起票する。
  - PLANS.md を完了にする。
- ⏸ 利用者確認: 起票する項目
- 完了条件: 起票した issue の番号を記録した。

## リスクと未決事項

- **決定 A (2026-11-28)**: A1 (xviewer のデータ用ディレクトリだけ)。
- **決定 B (2026-11-28)**: B2 (ブラウザの明暗に合わせる)。memo は cbtks/memo#88 で揃える。
- リスク: 開いたブラウザが Chrome でないとき、`file://` のページから `file://` の script を読めるかはブラウザによる。
  - Windows の既定は Edge (Chromium) なので、Chrome と同じはず。
  - 読めないときは原文が出るだけで、危険はない。
- リスク: nonce は開くたびに変わるので、キャッシュの HTML も毎回書き換わる。今も毎回書いているので、影響はない。
- リスク: `markdown_to_html_body` の名前と戻り値を変える。呼んでいるのは `opener.py` の中とテストだけ (`grep -rn markdown_to_html_body` で S3 の前に確かめる)。

## 進捗ログ

<!-- plans-exec が追記する。YYYY-MM-DD S<番号>: <結果・判明したこと> -->
- 2026-11-28 S1: ブランチ feature/issue10-mermaid を作り、計画をコミットした
- 2026-11-28 S2・S3: 同じ opener.py を順に直すので 1 つのサブエージェントにまとめて任せた。data_dir()、mermaid_src()、Mermaid の描画、nonce 付きの CSP と head の script、行番号の Mermaid の分岐を入れた。memo の例 (引用の先頭の Mermaid → [2]、段落の後の Mermaid → [1, 3]) と同じ番号になる。既存のテスト 3 件が古い期待 (script-src が無い、markdown_to_html_body、nonce が毎回違う) で落ちる → S4 で直す
- 2026-11-28 S4: data_dir()、mermaid.js の場所、Mermaid の描画、nonce と CSP、head の並び、閉じていないタグで nonce を取られないこと、配色、行番号のテストを memo から移して追加し、落ちていた 3 件を直した (html_mode の raw / text だけのものは移さない)
- 2026-11-28 S5: make check と make test が通った (138 passed)
- 2026-11-29 S6: 利用者が Chrome で確認。ローカル / CDN で図が描かれる、配色がブラウザの明暗に合う、文書の <script> が動かない、行番号は図の左に 1 つだけ。読めない src のときは、普段の Chrome では拡張機能 (Local Markdown Viewer) が独自に図にした。シークレット ウィンドウと headless Chrome では原文が出ることを確認 (xviewer の不具合ではない)
- 2026-11-29 S7: /code-review (medium) の指摘 3 件。(1) mermaid.js を読めないとき初期化が ReferenceError になる → `if (window.mermaid)` で囲んだ。(2) data_dir() と mermaid.min.js の置き場所がドキュメントに無い → S8 で書く。(3) _default_mermaid_src の別名が import 時に束ねられ、差し替えが効かない → 呼ぶときに mermaid_src() を引く関数にした。テストを 2 件追加。make test 140 passed
- 2026-11-29 S8: README に Mermaid の図、mermaid.js の場所と読み込み順、オフライン用の curl の例、配色、拡張機能の注意、データの場所を書き、CLAUDE.md の構成・テスト・守ることを直した
- 2026-11-29 S9: PR #12 を作成した (https://github.com/cbtks/xviewer/pull/12)
- 2026-11-29 S10: 非スコープの項目 (mermaid.min.js の自動取得、make install での導入、Mermaid 以外の図や数式) は起票しない (利用者の判断)

## 改訂履歴

- 2026-11-28 初版
- 2026-11-28 承認。A1 と B2 に決め、S2 / S3 / S4 / S6 / S8 をそれに合わせた。memo の Mermaid のダーク配色を cbtks/memo#88 として登録した
