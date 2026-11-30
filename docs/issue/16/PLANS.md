# issue #16: git のブランチを表示中に F5 を押しても、ブランチの一覧を取り直さない

- 状態: 完了 (2026-12-01) <!-- レビュー待ち | 承認済み (YYYY-MM-DD) | 実行中 | 完了 (YYYY-MM-DD) | 中止 -->
- issue: https://github.com/cbtks/xviewer/issues/16
- ブランチ: `feature/issue16-refresh-branches`
- 作成: 2026-11-30

## 背景と目的

git のブランチを一度表示すると、そのあとブランチの一覧を取り直すための分かりやすい操作がありません。そのため、リモートで増えたブランチや消えたブランチが一覧に反映されません。今、一覧を取り直す方法は「編集」→ OK、リソースの追加か削除のあとの選び直し、再起動の 3 つだけです。

issue の案は F5 で取り直すものでしたが、利用者の判断 (U0) により、**リソース一覧の git リソースの行を右クリック →「ブランチ一覧を更新」** で取り直すことにします。F5 の挙動は変えません。

完了条件:

- git リソースの行を右クリックすると、「ブランチ一覧を更新」のメニューが出る。git 以外のリソースの行やブランチの行、空き領域では出ない (U4)。
- 「ブランチ一覧を更新」を選ぶと、そのリソースのブランチ一覧を取り直す。
  - リモートで増えたブランチが一覧に出る。消えたブランチは一覧から消える。
- 取り直しても、リソース一覧の選択と右の表示は変わらない。表示中のブランチの選択と、開いていたフォルダもそのまま残る。
- 表示中のブランチがリモートで消えていたときは、その中身を表示したまま、ステータス バーで知らせる (U1)。
- 取り直しの途中で別のリソースへ移っても、一覧の更新は反映する。右の表示には触れないので、捨てる必要がない。
- F5 の挙動は今までどおり。何も表示していない状態で git リソースを選んで F5 を押すと、ブランチ一覧を取り直す。ブランチを表示中なら、その中身を取り直す。

## 現状の調査結果

### 関係するコード

- `xviewer/app.py:243-292` `_build_body`
  - リソース一覧 (`res_tree`) に結んでいるのは `<<TreeviewSelect>>`、`<<TreeviewOpen>>`、`<Double-1>` で、右クリックのメニューは無い。
  - ファイル ツリーには右クリックのメニューがある。`<Button-3>` → `_on_file_menu` (`:804-809`) で `identify_row` を使い、選択を移してから `tk_popup` を呼ぶ。メニューは `self.menus` に足して配色を当てる (`:282-286`)。
- `xviewer/app.py:543-563` `_load_branches`
  - `repo.branches()` (`gitrepo.py:108`、`git ls-remote --heads`) を `_async` で実行する。`gen` は渡していない。
  - 成功したら `ok` で git リソースの子を**全部消してから入れ直し**、行を開く。`restore` が真なら、記憶したブランチを選ぶ。
  - 失敗したら `_branches_loaded` から外し、エラーのダイアログを出す。
- Tk 8.6.17 で確かめたこと (計画の作成時にスクラッチで確認):
  - 選択中の項目を `delete` すると、選択が空になり `<<TreeviewSelect>>` が出る。選択されていない項目を消しても出ない。
  - 選択中の項目を `move` しても、ほかの項目を `insert` しても、`<<TreeviewSelect>>` は出ず、選択も残る。
  - withdraw したウィンドウでも `identify_row(y)` は行を返す。
- このため、`_load_branches` の「消して入れ直す」作り方のままブランチを表示中に取り直すと、ブランチの選択が外れる。`_on_res_select` は選択が空なら何もしないので、選択が無いまま中身だけが表示された状態になる。
- `xviewer/app.py:501-530` `_on_res_select` (#14 で変更): `_res_sel_rid` と同じ git リソースの行が選ばれ、読み込み済みなら何もしない。
- `xviewer/app.py:824-839` `refresh` (F5): 今回は変更しない。
- `xviewer/gitrepo.py:143-154` `ensure_branch`: リモートにそのブランチが無ければ fetch が失敗し、`BackendError` になる。今も、消えたブランチを表示したまま F5 を押すとエラーが出る (非スコープ)。

### 既存のテスト

- `tests/test_gui.py:66` `test_git_branches_then_tree`
- `tests/test_gui.py:116-135` 補助関数 `_make_git_repo`、`_settle`、`_keynav` (#14 で追加)
- `tests/test_gui.py:137-290` #14 のブランチ一覧の開閉のテスト 5 件。`test_git_branch_list_retried_after_failure` は `_load_branches` の失敗時の挙動を確かめている。
- `tests/test_gui.py:311` `test_git_refresh_result_dropped_after_switch` (F5)。今回は変えない。

### 関連

- #14 (PR #15) の対応中に見つけた (`docs/issue/14/PLANS.md` の非スコープ)。
- ほかの open issue (#3, #4, #5) は外観の件で、関係しない。

## プロジェクトの流儀

出典: `CLAUDE.md`、`git log`、PR #15、`docs/issue/14/PLANS.md`。

- テスト
  - 静的確認: `make check`
  - 全件: `make test`
  - 部分実行: `python3 -m pytest -q tests/test_gui.py`
  - `python3` は venv のものを使う。
  - `tests/test_gui.py` は withdraw したウィンドウで動く。表示環境が無ければスキップされる。
  - git のテストは一時ディレクトリのリポジトリを `file://` で使う。
- ssh / git は `App._async()` で別スレッドに出す。Tk のウィジェットは Tk のスレッドからだけ触る。
- 色は `appearance.palette()` から引く。右クリックのメニューは `self.menus` に足して、`_color_menus()` で配色を当てる。
- 画面の文言、コメント、ドキュメントは日本語で書く。
- コミット
  - 日本語で、1 行目に要約を書き、末尾に `(#16)` を付ける。
  - PLANS.md の進捗は、修正のコミットか、PR の URL の記録と一緒にコミットする。
- PR
  - 本文は「概要」「変更内容」「テスト」の節に分け、`Closes #16` を書く。
  - push と PR の作成の前に、利用者の承認を得る。
- ブランチ名: `feature/issue16-refresh-branches` (U3)。

## 方式

**決定 (2026-12-01): F5 ではなく、git リソースの行の右クリックのメニューで取り直す (U0)。**

- リソース一覧に右クリックのメニュー `res_menu` を足し、「ブランチ一覧を更新」を置く。ファイル ツリーの右クリックと同じ作りにする。
- 一覧の取り直しは `_load_branches(res, restore=False)` を使う。そのうえで、`ok` の「消して入れ直す」を差分での更新 (`_set_branches`) に変える。
  - 同じ名前の行は残し、増えた行を入れ、消えた行を消し、並びを揃える。
  - 既存の行を消さないので、表示中のブランチの選択が外れず、余計な `<<TreeviewSelect>>` も起きない。
- 右の表示には触れない。そのため `gen` で捨てる必要はない。途中で別のリソースへ移っても、一覧は更新する。
- F5 で何も表示していないときの取り直しも `_load_branches` を通るので、同じ差分での更新になる。それ以外の F5 の挙動は変えない。

## スコープ

### 対象

- `xviewer/app.py`
  - `res_menu` と `<Button-3>` → `_on_res_menu` を足す。
  - `refresh_branches(res)` を足す (メニューの処理)。
  - `_set_branches(res, branches)` を足す。
  - `_load_branches` の `ok` を `_set_branches` を使う形にし、表示中のブランチが消えていたときの扱い (U1) を足す。
- `tests/test_gui.py`: 新しいテストを足す。
- `README.md`: 右クリックでブランチ一覧を取り直せることを書く。

### 非スコープ

- F5 でブランチ一覧も取り直すこと: 右クリックのメニューで足りると利用者が判断した (U0)。
- リモートで消えたブランチを表示したまま F5 を押すと、fetch が失敗してエラーのダイアログが出ること: 今もある挙動で、U1 で表示を残すことにしたので起こりうる。消えたことは一覧の印とステータスで分かる。気になるようなら別に扱う。
- ブランチ一覧を一定の間隔で自動で取り直すこと: issue の要件にない。ネットワークへ定期的に出ることになるので、要望が出たら別に扱う。
- 一覧から消えたブランチの bare clone の中の ref とキャッシュのファイルを消すこと: 閲覧には影響しない。キャッシュの掃除は別の話。

## ステップ

### S1. 準備  [x] 完了
- 担当: メイン
- 依存: なし
- 作業:
  - `git switch main && git pull --ff-only`
  - `git switch -c feature/issue16-refresh-branches`
  - `docs/issue/16/PLANS.md` をコミットする。メッセージは `issue #16 の対応計画を追加 (#16)`。
- 完了条件: `git status` がクリーンで、`feature/issue16-refresh-branches` 上にいる。

### S2. 修正: app.py  [x] 完了
- 担当: general-purpose
- 依存: S1
- 対象: `xviewer/app.py`
- 作業:
  - `_set_branches(self, res, branches: list[str])` を足す。
    - `iid = "r:" + res.id` が無ければ何もしない。
    - 表示中のブランチ (`self.cur_res` が `res` と同じ id で、`self.cur_branch` が `branches` に無い) は、行を残す (U1)。
      - text を `" <ブランチ> (リモートにありません)"` にし、並びの末尾に置く。
      - 対象のブランチを `keep` とする。
    - 今の子のうち、`branches` にも `keep` にも無いもの (読み込み前のダミー `iid + DUMMY` を含む) を `delete` する。
    - `branches` の順に、無い行は `insert` し、ある行は `move(b_iid, iid, index)` で並びを揃える。text は `" " + b` に戻す (前回「リモートにありません」だった行が復活したときのため)。image は `self.icons["branch"]`。
    - `keep` があれば、`(リモートにありません)` を付けて末尾へ `move` する。
    - `keep` を返す (無ければ None)。
  - `_load_branches` の `ok`
    - 子を消して入れ直す代わりに、`keep = self._set_branches(res, branches)` を呼ぶ。
    - ステータスは今の「ブランチ N 件」に加え、`keep` があれば `ブランチ <keep> はリモートにありません (表示は前回の内容です)` を `error=True` で出す。ダイアログは出さない。
    - `open=True` と `restore` の処理は今のまま。
  - 記憶したブランチ (`locations[id].branch`) は変えない (U2)。
  - `refresh_branches(self, res)` を足す。`res.type == "git"` のときだけ `_load_branches(res, restore=False)` を呼び、ステータスに `<名前>: ブランチ一覧を取得しています...` を出す。
  - 右クリックのメニュー
    - `_build_body` で `self.res_menu = tk.Menu(self.root, tearoff=False)` を作り、`self.menus` に足す。`_color_menus()` より前に足すこと。
    - 項目は「ブランチ一覧を更新」の 1 つ。
    - `self.res_tree.bind("<Button-3>", self._on_res_menu)`
    - `_on_res_menu(event)`
      - `iid = self.res_tree.identify_row(event.y)`。
      - `r:` で、git のリソースのときだけ、メニューの command をそのリソースの `refresh_branches` にして `tk_popup` する。
      - 選択は移さない (U4)。右クリックしただけで右の表示が切り替わらないようにするため。
      - それ以外の行と空き領域では何もしない。
  - コメントは日本語で書く。差分で更新する理由 (選択を外さず、余計な `<<TreeviewSelect>>` を起こさないため) を残す。
- 完了条件:
  - `make check` が通る。
  - `python3 -m pytest -q tests/test_gui.py` が通る (既存のテストはすべてそのまま通る)。

### S3. テストの追加  [x] 完了
- 担当: general-purpose
- 依存: S2
- 対象: `tests/test_gui.py`
- 作業:
  - `_make_git_repo` で作るリポジトリを origin にする。ブランチは `git -C <w> branch <名前>` で増やし、`git -C <w> branch -D <名前>` で消す。
  - 足すテスト:
    - `test_git_refresh_branches_adds_and_keeps_view`
      - リポジトリに `sub/` フォルダを作り、`main` を表示する。`loc.path = "sub"` とし、ファイル ツリーの選択が `("d:sub",)` になるまで待つ。
      - origin で `git branch dev` を作り、`app.refresh_branches(res)` を呼ぶ。
      - `b:<id>:dev` が現れるまで待つ。
      - リソース一覧の選択が `(f"b:{id}:main",)` のまま、ファイル ツリーの選択が `("d:sub",)` のまま、`app._gen` が呼ぶ前と同じ (描き直していない) であること。
    - `test_git_refresh_branches_removes_deleted`
      - `main` と `dev` がある状態で `main` を表示する。origin で `dev` を消し、`refresh_branches` を呼ぶ。
      - `b:<id>:dev` が消え、`main` の表示が続くこと。
    - `test_git_refresh_branches_keeps_shown_deleted_branch`
      - `dev` を表示する。origin で `dev` を消し、`refresh_branches` を呼ぶ。
      - `b:<id>:dev` が残り、text に「リモートにありません」を含み、一覧の末尾にあること。
      - 選択が `(f"b:{id}:dev",)` のまま、`app.cur_branch == "dev"`、ファイル ツリーが空でないこと。
      - `_show_error` を差し替えて、ダイアログが出ないことを確かめる。
      - `cfg.location(id).branch == "dev"` のまま (U2) であること。
      - そのあと origin で `dev` を作り直して、もう一度 `refresh_branches` を呼ぶ。text が `" dev"` に戻ること。
    - `test_git_refresh_branches_after_switch`
      - git の `main` を表示してから origin でブランチを足し、`refresh_branches` を呼ぶ。直後にローカル リソースを表示する。
      - 一覧に新しいブランチが入り、表示はローカルのままであること。
    - `test_res_menu_only_on_git_row`
      - git とローカルのリソースを用意し、`root.update()` のあとで `rt.bbox(iid)` から y を取る。`_on_res_menu` に偽の event (`x_root`、`y_root`、`y` を持つ) を渡す。
      - `res_menu.tk_popup` を差し替えて呼ばれたかを記録する。git の行では呼ばれ、ローカルの行とブランチの行では呼ばれないこと。
      - git の行のあと、`res_menu.invoke(0)` で `refresh_branches` がそのリソースで呼ばれること (差し替えて確かめる)。
      - 右クリックで選択が変わらないこと。
    - `test_git_branch_list_without_view_f5`
      - git リソースを選び、ブランチを選ぶ前に origin でブランチを足して `app.refresh()` を呼ぶ。
      - 新しいブランチが一覧に出ること (F5 の今の挙動が保たれていること)。
- 完了条件:
  - `python3 -m pytest -q tests/test_gui.py` が通る。
  - `_load_branches` の `ok` を「消して入れ直す」に一時的に戻すと、`adds_and_keeps_view` と `keeps_shown_deleted_branch` が落ちる。落ちることを確かめたら元に戻す。

### S4. テスト全件  [x] 完了
- 担当: メイン
- 依存: S3
- 作業: `make check && make test`
- 完了条件: 全件が通る。失敗したら原因を調べ、該当のステップに戻る。

### S5. 手動確認  [x] 完了
- 担当: メイン (確認は利用者)
- 依存: S4
- 作業: `make run` で次を確かめていただく。手順を示し、結果を受け取る。
  - git リソースの行を右クリックすると「ブランチ一覧を更新」が出る。ローカルや SSH の行、ブランチの行では出ない。
  - git のブランチを表示し、フォルダを開いておく。リモートでブランチを足してから「ブランチ一覧を更新」を選ぶ。一覧に出て、表示中のブランチとフォルダはそのまま残る。
  - リモートでブランチを消して更新する。一覧から消える。
  - 表示中のブランチをリモートで消して更新する。表示が残り、一覧の行に「リモートにありません」が付き、ステータスに出る。
  - ダークの外観でも、メニューの色がファイル ツリーの右クリックと揃っている。
- ⏸ 利用者確認: 実際の画面で操作した結果。
- 完了条件: 確認の結果を進捗ログに記録した。

### S6. レビュー  [x] 完了
- 担当: メイン (`/code-review`)
- 依存: S5
- 作業: `main` との差分をレビューする。指摘は直すか、採らない理由を進捗ログに記録する。
- 完了条件: 対応していない指摘が無い。直したときは S4 をやり直し、全件が通る。

### S7. ドキュメント  [x] 完了
- 担当: メイン (数行の変更のため)
- 依存: S6
- 対象: `README.md`
- 作業:
  - `README.md:42-44` の git リポジトリの説明に、次の 2 点を書き足す。
    - git リソースの行を右クリック →「ブランチ一覧を更新」で、ブランチの一覧を取り直せる。
    - 表示中のブランチがリモートで消えていたら、表示はそのまま残り、一覧の行に「リモートにありません」が付く。
  - `CLAUDE.md` は変えない。守ることや設定の項目が変わらないため。
- 完了条件: 記載が実装と合っている。

### S8. PR の作成  [x] 完了
- 担当: メイン
- 依存: S7
- 作業:
  - `git log --oneline main..` でコミットを確かめる。
  - `git push -u origin feature/issue16-refresh-branches`
  - `gh pr create`
    - 題は `git リソースの右クリックでブランチ一覧を取り直せるようにする (#16)`。
    - 本文は「概要」「変更内容」「テスト」の節に分け、`Closes #16` を書く。issue の案 (F5) から右クリックに変えたことと、その理由を概要に書く。
  - PR の URL を PLANS.md に記録してコミットし、push する。
- ⏸ 利用者確認: push と PR の作成の前に、コミットの一覧と PR の本文の案を示して承認を得る。
- 完了条件: PR の URL を記録した。

### S9. 後始末  [x] 完了
- 担当: メイン
- 依存: S8
- 作業:
  - 非スコープの項目と、作業中に見つけた別件を issue にするかを利用者に確認し、承認されたものを起票する。
  - PLANS.md を完了にする。
- ⏸ 利用者確認: 起票する項目
- 完了条件: 起票した issue の番号を記録した。

## リスクと未決事項

- **決定 U0 (2026-12-01)**: F5 ではなく、git リソースの行の右クリック →「ブランチ一覧を更新」で取り直す。F5 の挙動は変えない。
- **決定 U1 (2026-12-01)**: 表示中のブランチがリモートで消えていたら、手元の bare clone に残る前回の中身を表示したまま、ステータスで知らせる。
  - 計画で補った点: 一覧の行を消すと選択が外れるので、表示中のブランチの行は「(リモートにありません)」を付けて末尾に残す。次に更新したとき、表示が別のブランチやリソースに移っていれば消える。
- **決定 U2 (2026-12-01)**: 記憶したブランチは残す。
- **決定 U3 (2026-12-01)**: ブランチ名は `feature/issue16-refresh-branches`。
- **決定 U4 (2026-12-01)**: 右クリックのメニューは git リソースの行だけに出す。選択は移さない (右クリックしただけで右の表示が切り替わらないように)。
- **決定 U5 (2026-12-01)**: メニューの文言は「ブランチ一覧を更新」。
- リスク: 取り直しを短い間隔で 2 回行うと、2 つの取得が並んで走る。S6 のレビューの指摘で、リソースごとの通し番号 (`_branch_seq`) を持ち、最後に始めた取得の結果だけを使うようにした。

## 進捗ログ

<!-- plans-exec が追記する。YYYY-MM-DD S<番号>: <結果・判明したこと> -->
- 2026-12-01 S1: ブランチ feature/issue16-refresh-branches を作り、計画をコミットした
- 2026-12-01 S2: _set_branches (差分での更新、表示中の消えたブランチは印を付けて末尾に残す)、refresh_branches、res_menu と _on_res_menu を足し、_load_branches の ok を差分更新にした。make check と tests/test_gui.py (21 passed) が通る
- 2026-12-01 S3: tests/test_gui.py に 6 件と補助関数 _git / _git_app_on_branch を足した (_make_git_repo に sub= を追加)。27 passed。ok を消して入れ直す形に戻すと adds_and_keeps_view、removes_deleted、keeps_shown_deleted_branch の 3 件が落ちる。計画との差: App の res_tree は withdraw 中は高さが 1 で bbox が空になるため、test_res_menu_only_on_git_row は identify_row を差し替えて y と行を対応させた (計画作成時の「identify_row は withdraw でも使える」は単独の Treeview での確認だった)
- 2026-12-01 S4: make check と make test が通った (199 passed)
- 2026-12-01 S5 (途中): 1 と 2 は問題なし。3 は利用者が feat を表示したまま消したため、U1 の扱いで「(リモートにありません)」の行が残り、更新しても消えなかった (表示中は残す仕様。config の locations に branch=feat が残っていることで表示中だったと確かめた)。別のブランチへ移ったときに消すかを尋ね、利用者は今のままでよいと判断した
- 2026-12-01 S5: 表示していないブランチで 3 をやり直し、消えたブランチが一覧から消えることを確かめた (印の付いていた feat の行もこの更新で消えた)。4 は 3 の 1 回目で確認済み。5 のダークの外観でのメニューの色も問題なし
- 2026-12-01 S6: /code-review (medium) の指摘 4 件。(1, important) 取り直しに失敗すると _branches_loaded から外れ、同じ行を選び直すと表示が消える → 直した。err で外すのはブランチの行がまだ無いときだけにした。(4, nit) 取り直しが重なると古い結果で上書きされうる → 直した。リソースごとの通し番号 _branch_seq で、最後に始めた取得の結果だけを使う。テスト 2 件 (failure_keeps_view、ignores_stale_result) を足し、直す前は落ちることを確かめた。(2, nit) 別のブランチへ移っても「リモートにありません」の行が残る → 採らない。S5 で利用者が今のままでよいと判断した。(3, nit) macOS の右クリックと grab_release → 採らない。対象は Windows / Linux で、ファイル ツリーの右クリック (_on_file_menu) と同じ作りに揃えている。make check と make test が通った (201 passed)
- 2026-12-01 S7: README の git リポジトリの説明に、右クリックの「ブランチ一覧を更新」と「(リモートにありません)」の扱いを書き足し、F5 の説明を表示中のブランチの取り直しに改めた。CLAUDE.md は変更なし
- 2026-12-01 S8: PR #17 を作成した (https://github.com/cbtks/xviewer/pull/17)
- 2026-12-01 S9: 非スコープの項目 (消えたブランチでの F5 のエラー、自動での取り直し、消えたブランチのキャッシュの掃除) は、利用者の判断でどれも起票しない。計画を完了にした

## 改訂履歴

- 2026-11-30 初版
- 2026-12-01 U0: F5 ではなく右クリックのメニューで取り直す方式に改めた。U1 = 別案 (表示を残す)、U2 = 残す、U3 = 提案の名前に決まった。U1 のために、表示中のブランチの行を印を付けて残すことを補った。右クリックの出し方 (U4) と文言 (U5) を未決に足した。
- 2026-12-01 承認。U4 = git リソースの行だけに出し選択は移さない、U5 = 「ブランチ一覧を更新」に決まった。
