# issue #8: Markdown のプレビューに行番号を表示する (memo と同様) (#6、#7 もあわせて対応)

- 状態: 完了 (2026-11-28) <!-- レビュー待ち | 承認済み (YYYY-MM-DD) | 実行中 | 完了 (YYYY-MM-DD) | 中止 -->
- issue: https://github.com/cbtks/xviewer/issues/8
  - あわせて対応: https://github.com/cbtks/xviewer/issues/6 、https://github.com/cbtks/xviewer/issues/7
- ブランチ: `feature/issue8-md-line-numbers`
- 作成: 2026-11-28

## 背景と目的

Markdown は HTML に変換してブラウザで開く (`xviewer/opener.py:150` の `markdown_to_html()`)。
memo のプレビューと同じように、元の Markdown の行番号を HTML の左に表示する。
同じ関数と `sanitize_body()` を直す #6 と #7 も、この計画でまとめて対応する。

完了条件:

- **#8**
  - markdown-it-py で変換するとき、次の左に元の行番号が出る。
    - トップレベルのブロック
    - リストの項目
    - 引用の中の段落と見出し
    - コードの各行
  - 番号の付け方は memo の `memo/preview.py` と同じにする。
  - 「表示」→「Markdown に行番号を付ける」で番号を付けるかどうかを切り替えられる。設定は `config.json` の `markdown_line_numbers` に保存する。
  - markdown-it-py が無いとき、Markdown は HTML にしない。テキストとして memo (設定の「テキストを開くコマンド」) に渡す。
  - Python-Markdown と `<pre>` による代わりの変換はなくす。
- **#6**: head の並びを charset → `<base>` → CSP → … にし、相対パスの画像とリンクが文書のディレクトリを基準に解決されるようにする。`frame-ancestors 'none'` は消す。
- **#7**: body の中の `<meta` / `<base` の開始の `<` を `&lt;` にして文字として表示する。入れ子のタグと閉じていないタグもすり抜けないようにする。

## 現状の調査結果

### xviewer

- `xviewer/opener.py`
  - `:85` `CSS`: `body { max-width: 980px; margin: 2em auto; padding: 0 1.5em; line-height: 1.65; ... }`。`prefers-color-scheme: dark` の配色がある。
  - `:119` `markdown_to_html_body()`: markdown-it-py (`commonmark`、`html: True`、table と strikethrough を有効) → Python-Markdown → `<pre>` の順に試す。
  - `:139` `CSP`: `default-src 'none'; img-src * data: file:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`
  - `:143` `_ACTIVE_TAGS = <\s*(?:meta|base)\b[^>]*>` と、`:146` `sanitize_body()` でタグごと取り除く (#7 のすり抜けがある)。
  - `:150` `markdown_to_html(text, title, base_dir)`: head の並びは CSP → charset → viewport → title → `<base>` → style。CSP の `base-uri 'none'` のため、自分の `<base>` が拒否される (#6)。
  - `:163` `open_markdown(path, base_dir)`: `cache_dir()/html/<sha1 16 桁>/<stem>.html` に書いて `webbrowser.open()` で開く。
  - `:219` `open_file(path, *, memo_command, base_dir)`: Markdown → `open_markdown`、テキスト → `send_to_memo`、それ以外 → 関連付けアプリ。開いたものの名前を返し、`app.py` がステータス表示に使う。
- `xviewer/app.py`
  - `:203-212` 「表示」メニュー (`vm`): 「再読み込み」、「隠しファイルを表示」(checkbutton、`self.var_hidden`)、区切り、「外観」のサブメニュー。
  - `:178` `self.var_hidden = tk.BooleanVar(value=cfg.show_hidden)`、`:817` `_toggle_hidden()` は `self.cfg.show_hidden` を更新して `_schedule_save()` を呼ぶ。
  - `:760` `_open_item()`: 別スレッドで `opener.open_file(path, memo_command=memo, base_dir=base)` を呼ぶ。設定は Tk のスレッドで先に取り出してから `work()` に渡している (`memo = self.cfg.memo_command`)。
- `xviewer/config.py:88-140`: `show_hidden` などの読み書き。項目を足すときは `load()` / `save()` と `tests/test_config.py` の `test_roundtrip` を揃える (CLAUDE.md)。
- 環境: venv の `python3` と `/usr/bin/python3` の両方に markdown-it-py 4.3.0 がある。Python-Markdown はどちらにも無い。

### 既存のテスト

- `tests/test_opener.py`
  - `test_markdown_to_html`: `<base href="file:///tmp/x/">` と `<title>` を確かめる。
  - `test_open_markdown`: `webbrowser.open` を差し替えて確かめる。
  - `test_markdown_blocks_active_content`: 次を確かめる。#6 で並びが変わるため直す。
    - CSP が charset より前にあること。
    - body に `refresh` / `evil/` が残らないこと。
- `tests/test_config.py:10` `test_roundtrip`
- `tests/test_gui.py`: `root` fixture。`_make_app()` (`:176`) で App を作る。メニューのテストは `test_appearance_menu` (`:235`) が例になる。

### memo (`~/git/memo/memo/preview.py`、移植元)

- 行番号: `LN_CSS`、`_ln()`、`_SILENT_HTML`、`_used()`、`_number_code()`、`_CONTAINERS`、`_lead()`、`_mark_line_numbers()`、`_render_numbered()`。
  - `render_html(..., line_numbers=True)` のとき、`fence` / `code_block` / `list_item_open` / `paragraph_open` / `heading_open` の描画規則を足し、`_render_numbered()` で描く。
  - body に `class="memo-ln-on"` を付ける。
- Mermaid の扱い (`_is_mermaid`) がある。xviewer には Mermaid が無いので、移すときはその分岐を除く (コードとして番号を付ける)。
- head (safe のとき): charset → base → CSP → script → title → style。
- `_META_START = re.compile(r"<(?=meta(?:[\s/>]|\Z))", re.IGNORECASE)`。生テキストの要素の中の `<meta` も置き換える (memo #83)。
- テスト: `~/git/memo/tests/test_preview.py:190-441` (行番号)、`:508` (meta refresh)、`:662`、`:674`。

### 関連

- #6、#7 (open)。memo の cbtks/memo#16、#77、#79、#83。

## プロジェクトの流儀

出典: `CLAUDE.md`、`git log`、PR #2。

- 実行は `make run`。全件テストは `make test`、部分実行は `python3 -m pytest -q tests/<ファイル>.py`。静的確認は `make check`。
  - `python3` は venv のものを使う。
- `opener.py` / `config.py` は tkinter を import しない。
- ファイルを開く処理は `App._async()` で別スレッドに出す。設定値は Tk のスレッドで取り出してから渡す。
- 色は `appearance.palette()` から引く。この決まりは Tk の画面の色についてのもので、ブラウザの HTML の CSS は対象外 (既存の `CSS` も直接書いている)。
- 画面の文言、エラーメッセージ、コメント、ドキュメントは日本語で書く。
- コミット
  - メッセージは日本語。1 行目に要約を書き、末尾に issue 番号を付ける。
  - この計画のコミットの番号: 主に `(#8)`。#6 / #7 だけに関わるコミットは `(#6)` / `(#7)`。
- PR
  - 本文は「概要」「変更内容」「テスト」の節に分け、最後に `Closes #N` を書く (PR #2 の形)。
  - この PR では `Closes #8`、`Closes #6`、`Closes #7` を並べる。
  - push と PR の作成の前に、利用者の承認を得る。
- ドキュメント: `README.md` (利用者向け)、`CLAUDE.md` (構成、守ること、設定ファイル)、`requirements.txt`。

## 方式

- 比較不要: memo の作りをそのまま移す。issue #6 / #7 に直し方が書いてあり、利用者もそれを指示している。
- markdown-it-py が無いときの扱いは、利用者の指示で決まっている。Markdown を memo に渡し、代わりの変換はなくす。
  - 実装は `markdown_to_html_body()` で `ImportError` を判定するのではなく、`opener.have_markdown_it()` (import できるかを返す) で先に分ける。
  - `open_file()` は Markdown でも `have_markdown_it()` が偽なら `send_to_memo()` に渡す。

## スコープ

### 対象

- `xviewer/opener.py`
  - 行番号の描画 (memo からの移植。CSS のクラス名は `xv-ln-on` / `xv-ln` / `xv-ln-block`)。
  - head の並び、CSP、`<meta` / `<base` の無害化。
  - markdown-it-py が無いときに memo へ渡す処理。代わりの変換は削除する。
- `xviewer/config.py`: `markdown_line_numbers` (bool、既定 `True`)。
- `xviewer/app.py`: 「表示」→「Markdown に行番号を付ける」のチェック、保存、`open_file` への受け渡し。
- `tests/test_opener.py`、`tests/test_config.py`、`tests/test_gui.py`
- `README.md`、`CLAUDE.md`、`requirements.txt`

### 非スコープ

- Mermaid の表示: xviewer はこれまでも対応していない。行番号とは別の機能。
- memo の「プレビューの HTML タグ」(text / safe / raw) の切り替え: xviewer は safe 相当の 1 つだけ。今回の要望に入っていない。
- 生テキストの要素 (`<style>`、`<xmp>` など) の中の `<meta` は、`&lt;meta` として表示が変わる。memo #83 と同じ判断で、そのままにする (README に書く)。
- すでに開いているブラウザの表示を、設定の切り替えに合わせて更新すること: 次に開いたときから反映する。

## ステップ

### S1. 準備  [x] 完了
- 担当: メイン
- 依存: なし
- 作業:
  - `git switch main && git pull --ff-only` を実行する。
  - `git switch -c feature/issue8-md-line-numbers` でブランチを作る。
  - `docs/issue/8/PLANS.md` をコミットする。メッセージは `issue #8 の対応計画を追加 (#8)`。
- 完了条件: `git status` がクリーンで、`feature/issue8-md-line-numbers` 上にいる。

### S2. 修正: opener.py の head と無害化 (#6、#7)  [x] 完了
- 担当: general-purpose
- 依存: S1
- 対象: `xviewer/opener.py`
- 作業:
  - `CSP` から `frame-ancestors 'none'` を消す。コメントに、`<meta>` の CSP では無視されるためと書く。
  - `_ACTIVE_TAGS` と `sanitize_body()` を置き換える。
    - 正規表現は `_ACTIVE_START = re.compile(r"<(?=(?:meta|base)(?:[\s/>]|\Z))", re.IGNORECASE)`。
    - `sanitize_body()` は一致した `<` を `&lt;` に置き換える。
    - コメントに次の理由を書く (memo の `_META_START` の注に揃える)。
      - タグごと取り除くと、前後がつながって新しいタグができる。
      - 閉じていないタグも対象にする。
      - `<metadata>` などは残す。
      - 生テキストの要素の中も文字になる。
  - `markdown_to_html()` の head を次の順にする。
    1. `<meta charset="utf-8">`
    2. `<base href>` (`base_dir` があるとき)
    3. CSP の `<meta>`
    4. viewport
    5. title
    6. style
  - コメントの「CSP は head の先頭に置く」を、新しい並びの理由に書き換える。
    - `<base>` を CSP より前に置くと、`base-uri 'none'` に拒否されない。
    - 文書の中の `<base>` は 2 つ目以降になり、仕様で無視される。
- 完了条件: `make check` が通る。

### S3. 修正: opener.py の行番号と markdown-it-py が無いとき (#8)  [x] 完了
- 担当: general-purpose
- 依存: S2
- 対象: `xviewer/opener.py`
- 作業:
  - **代わりの変換をなくす**
    - `markdown_to_html_body()` から Python-Markdown と `<pre>` の分岐を消す。
    - 関数の引数を `markdown_to_html_body(text, *, line_numbers=False)` にする。
    - markdown-it-py は関数の中で import する (無い環境で `opener` の import が失敗しないように)。
    - `have_markdown_it() -> bool` を足す。`importlib.util.find_spec("markdown_it") is not None` を返す。
  - **行番号の移植** (`~/git/memo/memo/preview.py` から)
    - 移すもの: `LN_CSS`、`_ln()`、`_SILENT_HTML`、`_used()`、`_number_code()`、`_CONTAINERS`、`_lead()`、`_mark_line_numbers()`、`_render_numbered()`、`fence` / `code_block` / `with_ln` の描画規則。
    - 名前を変える。
      - クラス名: `memo-ln-on` → `xv-ln-on`、`memo-ln` → `xv-ln`、`memo-ln-block` → `xv-ln-block`
      - meta / env のキー: `memo_ln` → `xv_ln`、`memo_ln_used` → `xv_ln_used`
    - Mermaid の分岐 (`_is_mermaid` と、それを使う条件) は除く。fence は常にコードとして番号を付ける。
    - `LN_CSS` の `body.xv-ln-on { padding-left: ... }`
      - 既存の `CSS` の `padding: 0 1.5em` に足して、番号の幅 (memo では 4.5em) が入るようにする。
      - 値は `padding-left: 4.5em` とする。左右の余白の差は許す。
    - `line-height` のフォールバック値は xviewer の `line-height: 1.65` に合わせる。
      - memo は `line-height: 2.1333`。これは `1.6 / 0.75` で、本文の 1.6 行を番号の 0.75rem で割った値。
      - xviewer では `2.2` (`1.65 / 0.75`) にし、その後に `1lh` を置く。
    - 暗い配色の番号の色は memo と同じ `#999`、印刷は `#666`。
  - **関数の引数**
    - `markdown_to_html(text, title, base_dir=None, *, line_numbers=False)`
      - 行番号を付けるとき、`CSS + LN_CSS` を使い、`<body class="xv-ln-on">` にする。
      - `sanitize_body()` は番号を付けた後の body に当てる。
    - `open_markdown(path, base_dir=None, *, line_numbers=False)`
    - `open_file(path, *, memo_command="memo", base_dir=None, md_line_numbers=True)`
  - **`open_file()` の分け方**
    - Markdown で `have_markdown_it()` が偽なら、`send_to_memo(path, memo_command)` に渡す。
    - そのとき返す文字列は `f"{how} (markdown-it-py が無いため)"` とする (`how` は `send_to_memo` の戻り値)。
  - モジュールの docstring (先頭の 3 行) に、markdown-it-py が無いときは memo へ渡すことを書き足す。
- 完了条件:
  - `make check` が通る。
  - `python3 -c "from xviewer import opener; print(opener.markdown_to_html('# a\n\ntext\n', 't', line_numbers=True))"` の出力に `xv-ln` が含まれる。

### S4. 修正: 設定とメニュー (#8)  [x] 完了
- 担当: general-purpose
- 依存: S3
- 対象: `xviewer/config.py`、`xviewer/app.py`
- 作業:
  - **`config.py`**
    - `self.markdown_line_numbers = True` を足す。コメントには「Markdown を開くとき行番号を付けるか」と書く。
    - `load()`
      - 値が `bool` のときだけそのまま使う。それ以外は `True` にする (memo の `fileops.py:391` と同じ)。
    - `save()` に `"markdown_line_numbers"` を足す。
  - **`app.py`**
    - `self.var_md_ln = tk.BooleanVar(value=cfg.markdown_line_numbers)` を足す。
    - 「表示」メニューの「隠しファイルを表示」の次に、`add_checkbutton(label="Markdown に行番号を付ける", variable=self.var_md_ln, command=self._toggle_md_line_numbers)` を足す。
    - `_toggle_md_line_numbers()` は、`self.cfg.markdown_line_numbers` を更新して `_schedule_save()` を呼ぶ。開いているツリーの再読み込みはしない。
    - `_open_item()` では、Tk のスレッドで `md_ln = self.cfg.markdown_line_numbers` を取り出し、`opener.open_file(..., md_line_numbers=md_ln)` に渡す。
- 完了条件: `make check` が通る。

### S5. テストの追加と修正  [x] 完了
- 担当: general-purpose
- 依存: S4
- 対象: `tests/test_opener.py`、`tests/test_config.py`、`tests/test_gui.py`
- 作業: 次のケースを足すか直す。memo の `tests/test_preview.py` の該当するテストを参考にする。
  - **#6** (`test_opener.py`)
    - `test_markdown_blocks_active_content` を直す。
      - head の並びが charset < base < CSP < title であること。
      - CSP に `base-uri 'none'` があり、`frame-ancestors` が無いこと。
    - `base_dir` を渡さないとき、`<base` が head に無いこと。
  - **#7** (`test_opener.py`)
    - 次のどの入力でも、body に `<meta` / `<base` (大文字小文字を区別しない) が残らず、`&lt;` になること。
      - `<me<meta>ta http-equiv="refresh" content="0;url=https://example.com/">`
      - 文書の最後が `<meta http-equiv="refresh" content="0;url=https://example.com/"` (閉じていない)
      - `<META HTTP-EQUIV="refresh" ...>`
      - 属性の間に改行があるもの
      - `<meta/http-equiv="refresh" ...>`
      - `<base href="https://example.com/">`、`<BASE/href=...>`
    - `<metadata>` と `<basefont>` は置き換えないこと。
  - **#8 行番号** (`test_opener.py`。memo の `test_line_numbers_*` から、Mermaid と html_mode に関わるものを除いて移す)
    - `line_numbers=False` の出力に `xv-ln` が無いこと。
    - 見出し、段落、リスト、表のブロックに、開始行の番号が付くこと。
    - 同じ番号が重ならないこと。
    - fence のコードは ``` の次の行から番号が付き、``` の行には付かないこと。
    - インデントのコード、リストの中のコード、緩いリスト、引用の中の見出し。
    - 生の HTML ブロックは div で包まないこと。コメントだけの行には番号を付けないこと。
    - `<body class="xv-ln-on">` と `LN_CSS` が入ること。
    - 文書の中の `<span class="xv-ln">` と番号を取り違えないこと。
  - **#8 markdown-it-py が無いとき** (`test_opener.py`)
    - `monkeypatch.setattr(opener, "have_markdown_it", lambda: False)` で差し替える。
    - `open_file(md)` が `send_to_memo` 経由で memo を起動すること。
    - 戻り値に `markdown-it-py` が含まれ、`webbrowser.open` が呼ばれないこと。
  - **#8 設定** (`test_config.py`)
    - `test_roundtrip` に `markdown_line_numbers = False` を足す。
    - 項目が無いときと bool 以外の値 (`"yes"`、`1`、`null`) のときは `True` になること。
  - **#8 メニュー** (`test_gui.py`)
    - 「表示」メニューに「Markdown に行番号を付ける」があること。
    - チェックを切り替えると `cfg.markdown_line_numbers` が変わること。
- 完了条件: `python3 -m pytest -q tests/test_opener.py tests/test_config.py tests/test_gui.py` がすべて通る。

### S6. テスト全件  [x] 完了
- 担当: メイン
- 依存: S5
- 作業: `make check && make test` を実行する。
- 完了条件: 全件が通る。失敗があれば原因を特定し、該当するステップに戻る。

### S7. 手動確認  [x] 完了
- 担当: メイン (確認は利用者)
- 依存: S6
- 作業:
  - 確認用の Markdown を scratchpad に作り、Chrome で開く。手順は `opener.markdown_to_html(..., base_dir=...)` で HTML を書いて開くか、`make run` で開く。
  - Markdown に入れるもの:
    - 見出し、段落、リスト、表、コード、引用
    - 相対パスの画像
    - `<me<meta>ta http-equiv="refresh" ...>`
  - 次を確かめる。
    - 行番号が各ブロックの左に揃って出ること。ライトとダークの両方で見る。
    - 相対パスの画像が表示されること (#6)。
    - ページが移動しないこと (#7)。
    - 「表示」→「Markdown に行番号を付ける」を外すと、次に開いたときに番号が出ないこと。
- ⏸ 利用者確認: ブラウザでの見た目 (番号の位置、色、余白) を確認していただく。
- 完了条件: 確認の結果を進捗ログに記録した。

### S8. レビュー  [x] 完了
- 担当: メイン (`/code-review`)
- 依存: S7
- 作業: `main` との差分をレビューする。指摘は修正するか、採らない理由を進捗ログに記録する。
- 完了条件: 対応していない指摘が無い。修正したときは S6 をやり直して全件が通る。

### S9. ドキュメント  [x] 完了
- 担当: general-purpose
- 依存: S8
- 対象: `README.md`、`CLAUDE.md`、`requirements.txt`
- 作業:
  - `README.md`
    - `:13` の markdown-it-py の行を「任意。無ければ Markdown も memo (テキストを開くコマンド) で開く」にする。
    - `:44` の Markdown の説明に次を書き足す。
      - 行番号 (「表示」→「Markdown に行番号を付ける」、既定はオン、設定を保存すること)
      - 相対パスの画像とリンクは文書のフォルダが基準になること
      - `<meta` / `<base` は文字として表示されること
  - `requirements.txt`: markdown-it-py のコメントを「無ければ Markdown をテキストとして memo で開く」にする。
  - `CLAUDE.md`
    - `:34` の opener.py の説明に「行番号」を足す。
    - `:52` の「代わり」の例を「markdown-it-py → Markdown を memo で開く」にする。
    - `:59` の設定の項目に `markdown_line_numbers` (bool、既定 true。bool 以外は true) を足す。
- 完了条件: 記載が実装と合っている。`grep -n "Python-Markdown" README.md CLAUDE.md requirements.txt xviewer` で何も出ない。

### S10. PR の作成  [x] 完了
- 担当: メイン
- 依存: S9
- 作業:
  - コミットを整理する。日本語で 1 行目に要約を書き、末尾に `(#8)` / `(#6)` / `(#7)` を付ける。
  - `git push -u origin feature/issue8-md-line-numbers` で push する。
  - `gh pr create` で PR を作る。
    - 題は `Markdown のプレビューに行番号を表示し、<base> と <meta> の扱いを直す (#8, #6, #7)`。
    - 本文は「概要」「変更内容」「テスト」の節に分け、`Closes #8`、`Closes #6`、`Closes #7` を書く。
  - PR の URL を PLANS.md に記録してコミットする。
- ⏸ 利用者確認: push と PR の作成の前に、コミットの一覧と PR の本文の案を示して承認を得る。
- 完了条件: PR の URL を記録した。

### S11. 後始末  [x] 完了
- 担当: メイン
- 依存: S10
- 作業:
  - 次の項目を issue にするかを利用者に確認し、承認されたものを起票する。
    - 非スコープの項目
    - 作業中に見つけた別件
  - PLANS.md の状態を完了にする。
- ⏸ 利用者確認: 起票する項目
- 完了条件: 起票した issue の番号を記録した。

## リスクと未決事項

- **決定 (2026-11-28): 行番号の既定値はオン (`True`)。** memo と同じ。
- **決定 (2026-11-28): markdown-it-py が無いときの扱いは次のとおり。**
  - ステータス バーに「… を memo (markdown-it-py が無いため) で開きました」と出す。
  - 起動時の警告は出さない。
- リスク: 番号の位置は CSS (`position: absolute; right: 100%`) で決まる。xviewer の CSS (`max-width: 980px`、`line-height: 1.65`) は memo と違うので、ずれることがある。S7 で見た目を確かめ、必要なら `LN_CSS` の値を調整する。
- リスク: 文書の `<base>` や `<meta>` は、今は消している。これからは `&lt;base ...>` / `&lt;meta ...>` という文字として表示する (#7 の方針どおり)。

## 進捗ログ

<!-- plans-exec が追記する。YYYY-MM-DD S<番号>: <結果・判明したこと> -->
- 2026-11-28 S1: ブランチ feature/issue8-md-line-numbers を作り、計画をコミットした
- 2026-11-28 S2: head を charset → base → CSP の順にし、frame-ancestors を削除、<meta / <base の < を &lt; にした。test_markdown_blocks_active_content は並びの期待が古く落ちる (S5 で直す)
- 2026-11-28 S3: memo の行番号の処理を opener.py に移し (Mermaid の分岐は除く)、代わりの変換を削除、markdown-it-py が無いときは memo へ渡すようにした。12 件の入力で memo と番号の付け方が一致。f-string の式の中のバックスラッシュ (Python 3.12 以降でしか書けない) を変数に出して 3.10 でも動くようにした
- 2026-11-28 S4: 設定 markdown_line_numbers (bool 以外は True) と「表示」→「Markdown に行番号を付ける」を足し、開くときに Tk のスレッドで値を取り出して渡すようにした
- 2026-11-28 S5: #6 / #7 / #8 のテストを追加し、test_markdown_blocks_active_content を直した。memo の行番号のテストは Mermaid と html_mode のものを除いて移した (引用の先頭のコメント、_number_code が番号を入れられないときのテストも移した)
- 2026-11-28 S6: make check と make test が通った (100 passed)
- 2026-11-28 S7: 利用者が Chrome で確認。行番号 (ライト / ダーク)、相対パスの画像 (#6)、meta refresh で移動しないこと (#7)、メニューで行番号を外せることのすべてに問題なし
- 2026-11-28 S8: /code-review (medium) の指摘 4 件。(1)(2) 代わりの変換をなくしたことと README / requirements.txt / CLAUDE.md の記載のずれ → S9 で直す (変換をなくすのは利用者の指示どおり)。(3) have_markdown_it が find_spec だけで、壊れた導入を見逃す → import を試す形に直し、テストを追加。(4) 項目の先頭が生の HTML や空のとき番号が重なる恐れ → 試したところ重ならない (memo と同じ)。回帰テストを追加。make test 104 passed
- 2026-11-28 S9: README / requirements.txt / CLAUDE.md の Markdown の記載を実装に合わせた (行番号、memo へ渡す、相対パスの基準、<meta / <base の扱い、markdown_line_numbers)。Python-Markdown の記載は残っていない
- 2026-11-28 S10: PR #9 を作成した (https://github.com/cbtks/xviewer/pull/9)
- 2026-11-28 S11: 非スコープの Mermaid の表示を #10、HTML タグの扱いの切り替えを #11 として起票した。開いているブラウザの表示の更新は起票しない (利用者の判断)

## 改訂履歴

- 2026-11-28 初版
- 2026-11-28 承認。行番号の既定 (オン) と、markdown-it-py が無いときの知らせ方を決定に変えた
