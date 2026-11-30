# issue #14: git リソースのブランチ一覧を ← キーやクリックで閉じられない

- 状態: 完了 (2026-11-30) <!-- レビュー待ち | 承認済み (YYYY-MM-DD) | 実行中 | 完了 (YYYY-MM-DD) | 中止 -->
- issue: https://github.com/cbtks/xviewer/issues/14
- ブランチ: `fix/issue14-branch-list-close`
- 作成: 2026-11-30

## 背景と目的

リソース一覧で git リソースを選ぶとブランチの一覧が開く。しかし、それを閉じられない。

- ブランチの行で ← を押しても、git リソースの行が選択されない。ハイライトはブランチの行に残る。
- ← を続けて押しても閉じない。
- 開閉の印 (▾) をクリックしても、閉じた直後にまた開く。
- ← のあとに Enter / Space を押すと閉じる。ただし、フォーカスがどこにあるかは画面から分からない。

完了条件:

- ブランチの行で ← を押すと、git リソースの行が選択された状態で止まる。
- git リソースの行で ← / Enter / Space を押すか、開閉の印をクリックすると、ブランチの一覧が閉じたままになる。
- ブランチをまだ選んでいない (記憶したブランチが無い) git リソースでも、同じように閉じられる。
- 別のリソースから git リソースへ移ったときは、今まで通り開いて、記憶したブランチまで進む (`test_git_branches_then_tree` が通る)。

## 現状の調査結果

### 原因

- `xviewer/app.py:499-521` `App._on_res_select`: git リソースの行 (`r:<id>`) が選ばれるたびに、次の 4 つを行う。
  1. `_clear_view("… ブランチを選んでください")` で右の表示を消す (`:509`)。
  2. `self.res_tree.item(iid, open=True)` で開く (`:510`)。
  3. ブランチを読み込んでいなければ `_load_branches(res, restore=True)` を呼ぶ (`:511-512`)。
  4. 読み込み済みなら `_select_remembered_branch(res)` で、記憶したブランチへ選択を移す (`:513-514`)。
- `xviewer/app.py:556-561` `_select_remembered_branch`: `selection_set` だけを行い、フォーカスは動かさない。
- Tk 8.6 の `ttk::treeview` (`/usr/share/tcltk/tk8.6/ttk/treeview.tcl`)
  - `Keynav` (`:58-97`): ← の処理。開いていれば `CloseItem`、閉じていれば親へフォーカスを移す。最後に必ず `SelectOp $w $focus choose` でフォーカスの項目を選び直す。
  - `Press` (`:170-186`): クリックの処理。先に `SelectOp ... choose` で選び直してから、開閉の印なら `Toggle` する。
  - `ToggleFocus` (`:368-`): Enter / Space の処理。開閉するだけで、選び直さない。
  - Tk 8.6 では、選択が変わらなくても `selection set` のたびに `<<TreeviewSelect>>` が出る。
- このため、次のように打ち消される。
  - ブランチの行で ← を押すと、git リソースが選び直される。そこで 4 が走り、選択がブランチへ戻る。
  - git リソースの行で ← を押すかクリックすると、閉じたあとに選び直される。そこで 2 が走り、また開く。

### 再現の確認

スクラッチの script で `ttk::treeview::Keynav` を直接呼んで確かめた。

- ブランチの行で ← を押すと、focus は `r:` へ移るが、選択は `b:…:main` のまま。開いたまま。
- 続けて ← を押しても開いたまま。
- その後に `ToggleFocus` (Enter) を呼ぶと閉じる。
- `SelectOp` + `Toggle` (開閉の印のクリックと同じ順) では開き直る。

### 関係するコード

- `_on_res_open` (`:523-528`): `<<TreeviewOpen>>` で、読み込んでいないブランチを読む (restore なし)。変更しない。
- `_populate_resources` (`:473-490`): 一覧を作り直す。`edit_resource` (`:572-590`) から `select=` 付きで呼ばれる。
- `_clear_view` (`:615-621`) は `cur_res` を None にする。git リソースを選んでブランチを選ぶ前は、`cur_res` は None。
- `refresh` (`:815-835`): `cur_res` が None で、選択が git リソースならブランチ一覧を取り直す。表示中ならその表示を取り直す。

### 既存のテスト

- `tests/test_gui.py:66-107` `test_git_branches_then_tree`
  - git リソースを選ぶとブランチの一覧が出ること、ブランチを選ぶとツリーが出ること、次回は記憶したブランチまで進むことを確かめている。
  - 一時ディレクトリの git リポジトリを `file://` で使い、`_pump()` で Tk を回す。
- `tests/test_gui.py:129-` `test_git_refresh_result_dropped_after_switch`: F5 の結果を捨てる処理。

### 関連

- 関連する open issue や PR は無い (#3, #4, #5 は外観の件)。

## プロジェクトの流儀

出典: `CLAUDE.md`、`git log`、PR #13、`docs/issue/11/PLANS.md`。

- テスト
  - 静的確認: `make check`
  - 全件: `make test`
  - 部分実行: `python3 -m pytest -q tests/test_gui.py`
  - `python3` は venv のものを使う。
  - `tests/test_gui.py` は withdraw したウィンドウで動く。表示環境が無ければスキップされる。
- Tk のウィジェットは Tk のスレッドからだけ触る。ブランチ一覧の取得は `App._async()` を通す (既存のまま)。
- 画面の文言、コメント、ドキュメントは日本語で書く。
- コミット
  - 日本語で、1 行目に要約を書き、末尾に `(#14)` を付ける。
  - PLANS.md の進捗は、修正のコミットか、PR の URL の記録と一緒にコミットする。
- PR
  - 本文は「概要」「変更内容」「テスト」の節に分け、`Closes #14` を書く。
  - push と PR の作成の前に、利用者の承認を得る。
- ブランチ名: 既存は `feature/issue<N>-<slug>`。今回は不具合修正なので `fix/issue14-branch-list-close` とする (決定 U2)。

## 方式

**決定 (2026-11-30): B。**

| 案 | 内容 | 利点 | 欠点 |
|---|---|---|---|
| A | `_on_res_select` で、選ばれた git リソースが表示中のもの (`self.cur_res.id`) と同じなら何もしない | 変更が数行 | ブランチを選ぶ前は `cur_res` が None なので、まだ閉じられない (完了条件の 3 つ目を満たさない) |
| B | リソース一覧で直前に選ばれていた項目のリソース id を `self._res_sel_rid` に持つ。git リソースの行が選ばれ、それが直前と同じリソース (その行自身かそのブランチ) なら何もしない。`_populate_resources` で None に戻す | ブランチを選ぶ前でも閉じられる。Tk の既定のキーとクリックをそのまま使える | 状態を 1 つ増やす |
| C | `<Left>`、`<Return>`、`<space>`、開閉の印の `<Button-1>` を res_tree に独自に結び、`"break"` で Tk の既定の処理を止めて開閉する | 選択の処理には触れない | Tk の処理を 4 つ書き直すことになる。`_on_res_select` が無条件に開く作りは残るので、ほかの経路 (`selection_set` など) で同じ問題が出る |

B で「何もしない」ときは、開閉も、ブランチの選び直しも、右の表示を消すことも行わない。

B にしたときの挙動の変化:

1. ブランチの行から ← で git リソースの行へ戻っても、右のツリーは消えず、描き直しもしない。
   - 今は `_clear_view` で消したあと、選択がブランチへ戻るので `show_view` でまた描いている (`_gen` が 2 増える)。見た目は変わらない。
   - B では描き直さないので、開いていたフォルダや選択がそのまま残り、ブランチの読み直しも起きない。
2. 表示中の git リソースの一覧を閉じたあとにその行をクリックしても、自動では開かない。開くには ▸ のクリックか → / Enter を使う。
3. 別のリソースから git リソースの行をクリックしたとき、閉じていれば今まで通り開く。
4. git リソースの行を選んだ状態で F5 を押すと、ブランチ一覧ではなく表示中のブランチを取り直す。ブランチを表示しているときだけで、`refresh` の今の条件のまま。

## スコープ

### 対象

- `xviewer/app.py`
  - `__init__` に `self._res_sel_rid` を足す。
  - `_on_res_select` で判定する。
  - `_populate_resources` で `_res_sel_rid` を None に戻す。
- `tests/test_gui.py`: ← / Enter / 開閉の印で閉じられることのテスト。
- `README.md`: ブランチの一覧を ← などで閉じられることを 1 行足す。

### 非スコープ

- ブランチ一覧の行で F5 を押したときに、ブランチ一覧を取り直すようにすること: 今の `refresh` の仕様 (表示中を取り直す) のままでよく、#14 の不具合ではない。 → #16 として起票した。
- リソース一覧に Esc などの専用の閉じるキーを足すこと: Tk の既定のキーで閉じられれば足りる。要望が出たら別に扱う。
- ファイル ツリー側の開閉の挙動: 問題は報告されていない。

## ステップ

### S1. 準備  [x] 完了
- 担当: メイン
- 依存: なし
- 作業:
  - `git switch main && git pull --ff-only`
  - `git switch -c fix/issue14-branch-list-close`
  - `docs/issue/14/PLANS.md` をコミットする。メッセージは `issue #14 の対応計画を追加 (#14)`。
- 完了条件: `git status` がクリーンで、`fix/issue14-branch-list-close` 上にいる。

### S2. 修正: app.py  [x] 完了
- 担当: general-purpose
- 依存: S1
- 対象: `xviewer/app.py`
- 作業 (方式 B):
  - `__init__` の `self._branches_loaded` の近くに `self._res_sel_rid: str | None = None` を足す。コメントは「リソース一覧で直前に選んだ項目のリソース id。同じ git リソースへ戻ったときに開き直さないため」。
  - `_on_res_select`
    - 選択から `rid` を取り出す (`r:<id>` と `b:<id>:<branch>` のどちらでも)。
    - `prev = self._res_sel_rid` を取り、`self._res_sel_rid = rid` にする。
    - `r:` の git リソースで `prev == rid` なら、何もせず return する。コメントで、Tk の ← とクリックが最後に選び直すため、と理由を書く。
    - それ以外は今のまま。
  - `_populate_resources`: 最初に `self._res_sel_rid = None` にする。`edit_resource` で一覧を作り直したあとは、今まで通り開いて記憶したブランチへ進む。
- 完了条件:
  - `make check` が通る。
  - `python3 -m pytest -q tests/test_gui.py` が通る (既存の `test_git_branches_then_tree` を含む)。

### S3. テストの追加  [x] 完了
- 担当: general-purpose
- 依存: S2
- 対象: `tests/test_gui.py`
- 作業:
  - `test_git_branches_then_tree` と同じ作り方で、一時ディレクトリに git リポジトリを作る (`main` に 1 コミット)。共通にできるなら補助関数にする。
  - Tk の既定の処理は `root.tk.call("ttk::treeview::Keynav", str(rt), "left")` などで呼ぶ。withdraw したウィンドウでは座標でのクリックが使えないため。
  - 次のケースを足す。
    - `test_git_branch_list_close_with_left`
      - ブランチ `main` を記憶した状態で git リソースを選ぶ。ブランチが選ばれ、ツリーが出るまで待つ。
      - `rt.focus(<ブランチ>)` にしてから ← を 1 回押す。選択が `("r:<id>",)` になり、開いたままで、ファイル ツリーは空にならないこと。
      - もう 1 回 ← を押す。閉じたまま (`rt.item(r, "open")` が偽) で、選択は `("r:<id>",)` のままのこと。
    - `test_git_branch_list_toggle_by_indicator_and_enter`
      - 開閉の印のクリックと同じ順に `ttk::treeview::SelectOp … choose` → `ttk::treeview::Toggle` を呼ぶと、閉じたままのこと。もう一度呼ぶと開くこと。
      - `ttk::treeview::ToggleFocus` (Enter) でも閉じたままのこと。
    - `test_git_branch_list_close_before_branch_chosen`
      - 記憶したブランチが無い git リソースを選び、ブランチの一覧が出るまで待つ。
      - ← で閉じたままになること。
    - `test_git_reopens_when_switching_from_other_resource`
      - ローカル リソースと git リソースを用意する。
      - git の一覧を閉じてからローカルを選び、もう一度 git を選ぶ。開いて、記憶したブランチが選ばれること。
  - 各操作のあとは `_pump()` で、`<<TreeviewSelect>>` が処理されるまで Tk を回す。
- 完了条件: `python3 -m pytest -q tests/test_gui.py` が通る。S2 の修正を一時的に戻すと、追加したテストのうち最初の 3 つが落ちる (落ちることを確かめたら元に戻す)。

### S4. テスト全件  [x] 完了
- 担当: メイン
- 依存: S3
- 作業: `make check && make test`
- 完了条件: 全件が通る。失敗したら原因を調べ、該当のステップに戻る。

### S5. 手動確認  [x] 完了
- 担当: メイン (確認は利用者)
- 依存: S4
- 作業: `make run` で次を確かめていただく。手順を示して結果を受け取る。
  - git リソースを選ぶと開き、記憶したブランチまで進む。
  - ブランチの行で ← を押すと、git リソースの行が選択される。もう一度 ← を押すと閉じる。
  - 開閉の印のクリックと Enter / Space で開閉できる。
  - 別のリソースを選んでから git リソースへ戻ると、開いて記憶したブランチまで進む。
- ⏸ 利用者確認: 実際の画面での操作の結果。
- 完了条件: 確認の結果を進捗ログに記録した。

### S6. レビュー  [x] 完了
- 担当: メイン (`/code-review`)
- 依存: S5
- 作業: `main` との差分をレビューする。指摘は修正するか、採らない理由を進捗ログに記録する。
- 完了条件: 対応していない指摘が無い。修正したときは S4 をやり直して全件が通る。

### S7. ドキュメント  [x] 完了
- 担当: general-purpose
- 依存: S6
- 対象: `README.md`
- 作業:
  - `README.md:42` の「git リポジトリを選ぶとブランチの一覧が出ます。…」の後ろに、閉じ方を書き足す。
    - ← (ブランチの行では 2 回)、Enter / Space、開閉の印のクリックで閉じられる。
    - 閉じたあとは、▸ のクリックか → / Enter で開く。
  - `CLAUDE.md` は変更しない。守ることや設定に変わりが無いため。
- 完了条件: 記載が実装と合っている。

### S8. PR の作成  [x] 完了
- 担当: メイン
- 依存: S7
- 作業:
  - `git log --oneline main..` でコミットを確かめる。
  - `git push -u origin fix/issue14-branch-list-close` で push する。
  - `gh pr create` で PR を作る。
    - 題は `git リソースのブランチ一覧を ← キーやクリックで閉じられるようにする (#14)`。
    - 本文は「概要」「変更内容」「テスト」の節に分け、`Closes #14` を書く。
  - PR の URL を PLANS.md に記録してコミットし、push する。
- ⏸ 利用者確認: push と PR の作成の前に、コミットの一覧と PR の本文の案を示して承認を得る。
- 完了条件: PR の URL を記録した。

### S9. 後始末  [x] 完了
- 担当: メイン
- 依存: S8
- 作業:
  - 非スコープの項目と作業中に見つけた別件を issue にするかどうか、利用者に確認する。承認されたものを起票する。
  - PLANS.md を完了にする。
- ⏸ 利用者確認: 起票する項目
- 完了条件: 起票した issue の番号を記録した。

## リスクと未決事項

- **決定 U1 (2026-11-30)**: B。
- **決定 U2 (2026-11-30)**: ブランチ名は `fix/issue14-branch-list-close`。
- **決定 U3 (2026-11-30)**: 挙動の変化を受け入れる。1 は、今も消したあとすぐ描き直しているので、見た目は変わらない (利用者の指摘で確認)。2 (閉じたあとのクリックでは開かない) も利用者が許容した。
- リスク: Tk 8.7 / 9.0 では、選択が変わらないときに `<<TreeviewSelect>>` が出ない。B はそれに依らず、直前の選択と比べるので影響は無い見込み。Windows の Tk も 8.6 のため、手元と同じ動きになる見込み。
- リスク: `_populate_resources` の `selection_set` で出る `<<TreeviewSelect>>` は、あとでキューから処理される。`_res_sel_rid` を None に戻すのはそれより前なので、作り直した直後は今まで通り開く。S3 では確かめていないため、S5 の手動確認で `edit_resource` のあとの挙動も見る。

## 進捗ログ

<!-- plans-exec が追記する。YYYY-MM-DD S<番号>: <結果・判明したこと> -->
- 2026-11-30 S1: ブランチ fix/issue14-branch-list-close を作り、計画をコミットした
- 2026-11-30 S2: _on_res_select で直前の選択のリソース id (_res_sel_rid) と比べ、同じ git リソースの行なら何もしないようにした。make check と tests/test_gui.py (16 passed) が通る。Keynav left を 2 回呼ぶ再現で、1 回目に r: が選ばれ (_gen は変わらず描き直さない)、2 回目に閉じたままになることを確かめた
- 2026-11-30 S3: tests/test_gui.py に 4 件 (← で閉じる、開閉の印と Enter、ブランチを選ぶ前、別のリソースから戻ると開く) と補助関数 _make_git_repo / _settle / _keynav を足した。20 passed。修正を戻すと 4 件とも落ちる (4 件目も途中で ← 2 回で閉じる手順を含むため。計画では 3 件と見込んでいた)
- 2026-11-30 S4: make check と make test が通った (192 passed)
- 2026-11-30 S5: 利用者が make run で確認。開いて記憶したブランチへ進む、← で git リソースの行へ移りもう一度で閉じる、開閉の印と Enter / Space で開閉、別のリソースから戻ると開く、「編集」ボタンで OK を押したあとも今まで通り開く、のすべて問題なし
- 2026-11-30 S6: /code-review (medium) の指摘 4 件 (すべて nit)。(1) ブランチ一覧の取得に失敗したあと同じ行を選んでも取り直さない → 直した。早く戻るのを _branches_loaded にあるときだけにし、test_git_branch_list_retried_after_failure を追加 (直す前は落ちる)。(2) 選択が空になると _res_sel_rid が残る → 採らない。selectmode=browse で利用者は選択を空にできず (Tk の toggle も BrowseTo)、一覧の作り直しでは None に戻る。(3) _settle が固定時間の待ち → 採らない。_pump は root.update() を呼ぶので、キューの <<TreeviewSelect>> は時間に依らず処理される。(4) _make_git_repo と既存テストの重複 → 採らない。既存テストは src/m.py の別の構成で、書き換えは範囲外。make check と make test が通った (193 passed)
- 2026-11-30 S7: README の git リポジトリの説明に、ブランチ一覧の閉じ方と開き方を書き足した (担当はメインで行った。2 行の追記のため)。CLAUDE.md は変更なし
- 2026-11-30 S8: PR #15 を作成した (https://github.com/cbtks/xviewer/pull/15)
- 2026-11-30 S9: 非スコープの 1 (F5 でブランチ一覧を取り直す) を #16 として起票した (利用者の判断)。2 (専用の閉じるキー) と 3 (ファイル ツリーの開閉) は起票しない。計画を完了にした

## 改訂履歴

- 2026-11-30 初版
- 2026-11-30 U1 = B、U2 = `fix/issue14-branch-list-close` に決定。U3 の 1 を「今も消してすぐ描き直しているので見た目は変わらない」と書き直した
- 2026-11-30 承認。U3 の 2 も許容と決まった
