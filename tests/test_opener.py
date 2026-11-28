import re
import sys
from pathlib import Path

import pytest

from xviewer import opener


def test_is_text(tmp_path):
    def mk(name, data):
        p = tmp_path / name
        p.write_bytes(data)
        return p

    assert opener.is_text_file(mk("a.py", b"\0"))  # 拡張子優先
    assert not opener.is_text_file(mk("a.png", b"abc"))
    assert opener.is_text_file(mk("Makefile", b"all:\n"))
    assert opener.is_text_file(mk("noext", "日本語".encode("cp932")))
    assert not opener.is_text_file(mk("blob", b"\x00\x01\x02"))
    assert opener.is_text_file(mk("empty", b""))


def test_is_markdown():
    assert opener.is_markdown("README.MD") and not opener.is_markdown("a.txt")


def test_markdown_to_html():
    pytest.importorskip("markdown_it")
    doc = opener.markdown_to_html("# 見出し\n\n| a | b |\n|---|---|\n| 1 | 2 |\n", "t.md", Path("/tmp/x"))
    assert "<h1>見出し</h1>" in doc
    assert "<base href=\"file:///tmp/x/\">" in doc
    assert "<title>t.md</title>" in doc


def test_open_markdown(monkeypatch, tmp_path, isolated_dirs):
    pytest.importorskip("markdown_it")
    opened = []
    monkeypatch.setattr(opener.webbrowser, "open", lambda url: opened.append(url) or True)
    md = tmp_path / "r.md"
    md.write_text("hi *there*", encoding="utf-8")
    assert opener.open_file(md) == "ブラウザ"
    out = Path(opened[0][len("file://"):]) if sys.platform != "win32" else None
    assert out is None or "<em>there</em>" in out.read_text(encoding="utf-8")


def test_memo_command(monkeypatch, tmp_path):
    p = tmp_path / "a.txt"
    assert opener.build_memo_command("memo", p) == ["memo", str(p)]
    assert opener.build_memo_command("ed -x {file} -y", p) == ["ed", "-x", str(p), "-y"]
    spawned = []
    monkeypatch.setattr(opener, "_spawn", lambda cmd: spawned.append(cmd))
    monkeypatch.setattr(opener.shutil, "which", lambda c: "/usr/bin/" + c)
    p.write_text("x")
    assert opener.open_file(p, memo_command="memo") == "memo"
    assert spawned == [["memo", str(p)]]


def test_binary_goes_to_associated_app(monkeypatch, tmp_path):
    called = []
    monkeypatch.setattr(opener, "open_with_associated_app", lambda p: called.append(p))
    p = tmp_path / "x.pdf"
    p.write_bytes(b"%PDF")
    opener.open_file(p)
    assert called == [p]


def _head(doc):
    return doc[doc.index("<head>"):doc.index("</head>")]


def _body(doc):
    return doc[doc.index("<body"):doc.index("</body>")]


def test_markdown_blocks_active_content():
    pytest.importorskip("markdown_it")
    src = ('<script>alert(1)</script>\n\n<meta http-equiv="refresh" content="0;url=http://evil">\n\n'
           '<BASE href="http://evil/">\n\n<img src="a.png">\n')
    doc = opener.markdown_to_html(src, "t.md", Path("/tmp/x"))
    head = _head(doc)
    # head の並びは charset < base < CSP < title
    pos = [head.index(k) for k in ('<meta charset="utf-8">', "<base ", "Content-Security-Policy", "<title>")]
    assert pos == sorted(pos) and len(set(pos)) == 4
    # script-src は nonce 付きの script だけを許す (文書の <script> には nonce が無いので止まる)
    assert "default-src 'none'" in head and "script-src 'nonce-" in head
    assert "base-uri 'none'" in head and "frame-ancestors" not in head
    body = _body(doc)
    assert not re.search(r"<(meta|base)", body, re.I)
    assert "&lt;meta" in body and "&lt;BASE" in body
    assert '<img src="a.png">' in body  # 普通の HTML は残す


def test_markdown_no_base_without_base_dir():
    pytest.importorskip("markdown_it")
    doc = opener.markdown_to_html("x", "t.md")
    assert "<base" not in _head(doc)


@pytest.mark.parametrize("tag", [
    '<meta http-equiv="refresh" content="0;url=https://example.com/">',
    '<META HTTP-EQUIV="refresh" content="0;url=https://example.com/">',
    '<meta\nhttp-equiv="refresh"\ncontent="0;url=https://example.com/">',
    '<meta   http-equiv = "refresh" content="0" />',
    # タグを取り除く方式だと、前後がつながって新しい <meta> ができる
    '<div>\n<me<meta>ta http-equiv="refresh" content="0;url=https://example.com/">',
    # 閉じていない <meta (文書の最後)
    '<div>\n<meta http-equiv="refresh" content="0;url=https://example.com/"',
    '<meta/http-equiv="refresh" content="0;url=https://example.com/">',
    '<base href="https://example.com/">',
    '<BASE/href="https://example.com/">',
])
def test_markdown_neutralizes_meta_and_base(tag):
    pytest.importorskip("markdown_it")
    doc = opener.markdown_to_html("a\n\n%s\n\nb\n" % tag.rstrip("\n"), "t.md")
    body = _body(doc)
    assert not re.search(r"<(meta|base)", body, re.I)
    assert re.search(r"&lt;(meta|base)", body, re.I)
    # head の meta は残る
    assert '<meta charset="utf-8">' in _head(doc)
    assert "Content-Security-Policy" in _head(doc)


def test_markdown_keeps_similar_tags():
    pytest.importorskip("markdown_it")
    body = _body(opener.markdown_to_html("<metadata>x</metadata>\n\n<basefont>\n", "t.md"))
    assert "<metadata>" in body and "<basefont>" in body
    assert "&lt;metadata" not in body and "&lt;basefont" not in body


# --- 行番号 (#8) ---

def ln(n):
    return '<span class="xv-ln">%d </span>' % n


def numbers(out):
    return [int(n) for n in re.findall(r'<span class="xv-ln">(\d+) </span>', out)]


def render(text, **kw):
    """行番号付きの body 全体。"""
    return _body(opener.markdown_to_html(text, "t.md", line_numbers=True, **kw))


def nums(text):
    return numbers(render(text))


LN_SAMPLE = (
    "\n"                                    # 1
    "# 見出し\n"                            # 2
    "\n"                                    # 3
    "段落 1 行目\n"                         # 4
    "段落 2 行目\n"                         # 5
    "\n"                                    # 6
    "\n"                                    # 7
    "\n"                                    # 8
    "後の段落\n"                            # 9
    "\n"                                    # 10
    "- 項目 A\n"                            # 11
    "  - 入れ子 A-1\n"                      # 12
    "    - 3 段目\n"                        # 13
    "- 項目 B\n"                            # 14
    "\n"                                    # 15
    "> 引用 1\n"                            # 16
    ">\n"                                   # 17
    "> > 入れ子の引用\n"                    # 18
    "\n"                                    # 19
    "| a | b |\n"                           # 20
    "|---|---|\n"                           # 21
    "| 1 | 2 |\n"                           # 22
    "\n"                                    # 23
    "---\n"                                 # 24
    "\n"                                    # 25
    '<div class="raw">x</div>\n'            # 26
    "\n"                                    # 27
    "最後\n"                                # 28
)


def test_line_numbers_off_is_unchanged():
    pytest.importorskip("markdown_it")
    for t in ("# T\n\n|a|b|\n|-|-|\n|1|2|\n\n~~x~~\n", LN_SAMPLE, "```python\nx = '<a>'\n```\n\n    y\n"):
        # nonce は毎回変わるので固定して比べる
        a = opener.markdown_to_html(t, "t.md", nonce="N")
        b = opener.markdown_to_html(t, "t.md", line_numbers=False, nonce="N")
        assert a == b
        assert "xv-ln" not in a
        assert "<body>\n" in a
        assert "xv-ln" not in opener.markdown_to_html_parts(t)[0]


def test_line_numbers_positions():
    pytest.importorskip("markdown_it")
    out = render(LN_SAMPLE)
    # 見出しと段落は要素の中の先頭
    assert "<h1>%s見出し</h1>" % ln(2) in out
    assert "<p>%s段落 1 行目\n段落 2 行目</p>" % ln(4) in out
    assert "<p>%s後の段落</p>" % ln(9) in out
    # リスト (入れ子) と引用 (入れ子) の中
    assert "<li>%s項目 A" % ln(11) in out
    assert "<li>%s入れ子 A-1" % ln(12) in out
    assert "<li>%s3 段目" % ln(13) in out
    assert "<li>%s項目 B" % ln(14) in out
    assert "<p>%s引用 1</p>" % ln(16) in out
    assert "<p>%s入れ子の引用</p>" % ln(18) in out
    # 表、区切り線、生の HTML は div の直下
    assert '<div class="xv-ln-block">%s<table>' % ln(20) in out
    assert '<div class="xv-ln-block">%s<hr />' % ln(24) in out
    assert '<div class="xv-ln-block">%s</div>\n<div class="raw">x</div>' % ln(26) in out
    assert "<p>%s最後</p>" % ln(28) in out
    # 先頭の空行や連続する空行があってもずれない。番号はこれだけ
    assert numbers(out) == [2, 4, 9, 11, 12, 13, 14, 16, 18, 20, 24, 26, 28]


def test_line_numbers_body_class_css_and_blocks():
    pytest.importorskip("markdown_it")
    out = opener.markdown_to_html("# a\n\nb\n", "t.md", line_numbers=True)
    assert '<body class="xv-ln-on">' in out
    assert out.count('<div class="xv-ln-block">') == 2
    assert opener.LN_CSS in out
    assert opener.LN_CSS not in opener.markdown_to_html("x", "t.md")
    css = out[out.index("<style>"):out.index("</style>")]
    assert ".xv-ln {" in css and "body.xv-ln-on" in css and "@media print" in css


def test_line_numbers_no_duplicate():
    pytest.importorskip("markdown_it")
    out = render(LN_SAMPLE)
    n = numbers(out)
    assert len(n) == len(set(n))
    # リストと引用: 中の最初の要素と同じ番号なので div の直下には出さない
    assert '<div class="xv-ln-block"><ul>' in out
    assert '<div class="xv-ln-block"><blockquote>' in out


def test_line_numbers_loose_list():
    pytest.importorskip("markdown_it")
    out = render("1. 一\n2. 二\n\n   二の段落\n3. 三\n")
    assert "<li>\n<p>%s一</p>" % ln(1) in out
    assert "<li>\n<p>%s二</p>" % ln(2) in out
    assert "<p>二の段落</p>" in out
    assert "<li>\n<p>%s三</p>" % ln(5) in out
    assert numbers(out) == [1, 2, 5]


def test_line_numbers_fence_code():
    pytest.importorskip("markdown_it")
    text = "前\n\n```python\nif a < b:\n    s = \"x\" + 'y' & z\n\n    return\n```\n"
    out = render(text)
    assert ('<div class="xv-ln-block"><pre><code class="language-python">'
            '%sif a &lt; b:\n'
            '%s    s = &quot;x&quot; + \'y\' &amp; z\n'
            '%s\n'
            '%s    return\n'
            '</code></pre>\n</div>' % (ln(4), ln(5), ln(6), ln(7))) in out
    # ``` の行 (3 行目と 8 行目) には番号を付けず、空の行も出さない
    assert numbers(out) == [1, 4, 5, 6, 7]
    assert '<code class="language-python">\n' not in out


def test_line_numbers_fence_matches_default_escaping():
    pytest.importorskip("markdown_it")
    text = "```js extra\nx = '<&>\"'\ny\n```\n"
    plain = opener.markdown_to_html(text, "t.md")
    numbered = opener.markdown_to_html(text, "t.md", line_numbers=True)
    code = re.search(r"<pre><code.*?</pre>", plain, re.S).group(0)
    assert code.startswith('<pre><code class="language-js">')
    # 番号を取り除くと、番号なしの描画と同じ
    got = re.search(r"<pre><code.*?</pre>", numbered, re.S).group(0)
    assert re.sub(r'<span class="xv-ln">\d+ </span>', "", got) == code
    assert numbers(got) == [2, 3]


def test_line_numbers_fence_without_lang_and_empty():
    pytest.importorskip("markdown_it")
    out = render("```\na\n```\n\n```\n```\n")
    assert "<pre><code>%sa\n</code></pre>" % ln(2) in out
    assert "<pre><code></code></pre>" in out
    assert numbers(out) == [2]


def test_line_numbers_indented_code():
    pytest.importorskip("markdown_it")
    out = render("段落\n\n    x = 1\n    y = 2\n\n    z <\n")
    assert ('<div class="xv-ln-block"><pre><code>%sx = 1\n%sy = 2\n%s\n%sz &lt;\n'
            '</code></pre>\n</div>' % (ln(3), ln(4), ln(5), ln(6))) in out
    assert numbers(out) == [1, 3, 4, 5, 6]


def test_line_numbers_code_in_list():
    pytest.importorskip("markdown_it")
    out = render("- 項目\n\n  ```\n  a\n  ```\n")
    assert "<pre><code>%sa\n</code></pre>" % ln(4) in out
    assert numbers(out) == [1, 4]


def test_line_numbers_html_block_not_wrapped():
    pytest.importorskip("markdown_it")
    # 開きタグだけの生の HTML を div で包むと、<details> が div の終わりで閉じられる
    out = render("<details>\n<summary>S</summary>\n\nhello\n\n</details>\n")
    assert ('<div class="xv-ln-block">%s</div>\n<details>\n<summary>S</summary>\n'
            '<div class="xv-ln-block"><p>%shello</p>\n</div>\n</details>\n'
            % (ln(1), ln(4))) in out
    # 閉じタグだけのブロックには番号を付けない
    assert numbers(out) == [1, 4]


def test_line_numbers_html_comment_has_no_number():
    pytest.importorskip("markdown_it")
    out = render("<!-- note -->\n\ntext\n")
    assert "<!-- note -->" in out
    assert numbers(out) == [3]


def test_line_numbers_list_item_with_empty_first_line():
    pytest.importorskip("markdown_it")
    out = render("-\n  foo\n- bar\n")
    assert "<li>%sfoo</li>" % ln(2) in out
    assert "<li>%sbar</li>" % ln(3) in out
    assert nums("-\n  foo\n") == [2]


def test_line_numbers_heading_in_blockquote_and_list():
    pytest.importorskip("markdown_it")
    out = render("> para\n>\n> # H\n")
    assert "<p>%spara</p>" % ln(1) in out
    assert "<h1>%sH</h1>" % ln(3) in out
    assert nums("> # H\n") == [1]
    out = render("- # h\n")
    assert "<h1>%sh</h1>" % ln(1) in out
    assert numbers(out) == [1]


def test_line_numbers_fence_at_container_start():
    pytest.importorskip("markdown_it")
    assert nums("> ```\n> a\n> ```\n") == [2]
    assert nums("- ```\n  x\n  ```\n") == [2]


@pytest.mark.parametrize("text", ["- - a\n  - b\n", "1. - a\n", "- > a\n"])
def test_line_numbers_nested_container_in_list_item_no_duplicate(text):
    pytest.importorskip("markdown_it")
    n = nums(text)
    assert n[0] == 1 and len(n) == len(set(n))


def test_line_numbers_blockquote_starting_with_table():
    pytest.importorskip("markdown_it")
    assert nums("> | a |\n> |---|\n> | b |\n") == [1]


def test_line_numbers_ignores_user_span():
    pytest.importorskip("markdown_it")
    # 文書の中の同じ形の span で、ブロックの番号が消えない
    out = render("a\n\n" + '<p><span class="xv-ln">3 </span>x</p>\n')
    assert ('<div class="xv-ln-block">%s</div>\n<p><span class="xv-ln">3 </span>x</p>'
            % ln(3)) in out


def test_line_numbers_blockquote_starting_with_comment():
    pytest.importorskip("markdown_it")
    assert nums("> <!-- c -->\n> a\n") == [2]


def test_line_numbers_fence_not_numbered_keeps_block_number(monkeypatch):
    # コードに番号を入れられなかったとき (既定の描画が変わったときなど) は、div の番号を残す
    pytest.importorskip("markdown_it")
    monkeypatch.setattr(opener, "_number_code", lambda out, content, first: out)
    assert nums("    x\n") == [1]


@pytest.mark.parametrize("text, expected", [
    ("- <div>x</div>\n- b\n", [1, 2]),
    ("-\n  <div>x</div>\n- b\n", [2, 3]),
    ("- \n- b\n", [1, 2]),
])
def test_line_numbers_list_item_starting_with_html(text, expected):
    # 項目の先頭が生の HTML や空のときも、番号は重ならない
    pytest.importorskip("markdown_it")
    assert nums(text) == expected


def test_have_markdown_it_false_when_import_fails(monkeypatch):
    # 見つかっても import できなければ偽 (memo へ回す)
    import builtins

    real = builtins.__import__

    def fake(name, *a, **kw):
        if name == "markdown_it":
            raise ImportError("broken")
        return real(name, *a, **kw)

    monkeypatch.setattr(builtins, "__import__", fake)
    assert opener.have_markdown_it() is False


def test_line_numbers_body_only():
    pytest.importorskip("markdown_it")
    out, has_mermaid = opener.markdown_to_html_parts("# a\n\nb\n", line_numbers=True)
    assert "<h1>%sa</h1>" % ln(1) in out
    assert numbers(out) == [1, 3]
    assert has_mermaid is False
    assert opener.markdown_to_html_parts(MM)[1] is True


def test_open_markdown_without_markdown_it_goes_to_memo(monkeypatch, tmp_path):
    monkeypatch.setattr(opener, "have_markdown_it", lambda: False)
    opened, spawned = [], []
    monkeypatch.setattr(opener.webbrowser, "open", lambda url: opened.append(url) or True)
    monkeypatch.setattr(opener, "_spawn", lambda cmd: spawned.append(cmd))
    monkeypatch.setattr(opener.shutil, "which", lambda c: "/usr/bin/" + c)
    md = tmp_path / "r.md"
    md.write_text("hi", encoding="utf-8")
    how = opener.open_file(md, memo_command="memo")
    assert "markdown-it-py" in how and how.startswith("memo")
    assert spawned == [["memo", str(md)]]
    assert opened == []


# --- Mermaid (#10) ---

MM = "```mermaid\nA --> B\n```\n"


def _csp(out):
    m = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)">', out)
    assert m, "CSP が無い"
    return m.group(1)


def test_mermaid_block():
    pytest.importorskip("markdown_it")
    out = opener.markdown_to_html(MM, "t.md")
    assert '<pre class="mermaid">A --&gt; B\n</pre>' in out
    # 大文字でも図になる
    out = opener.markdown_to_html(MM.replace("mermaid", "Mermaid"), "t.md")
    assert '<pre class="mermaid">' in out


def test_other_fence_unchanged():
    pytest.importorskip("markdown_it")
    out = opener.markdown_to_html("```python\nx = 1\n```\n", "t.md")
    assert '<code class="language-python">' in out
    assert 'class="mermaid"' not in out


def test_mermaid_script_once():
    pytest.importorskip("markdown_it")
    out = opener.markdown_to_html(MM + "\n" + MM, "t.md", mermaid_src="https://example.com/m.js", nonce="N")
    assert out.count('<script nonce="N" src="https://example.com/m.js"></script>') == 1
    assert out.count("mermaid.initialize") == 1
    assert out.index("<script") < out.index("</head>")


def test_mermaid_cdn_has_integrity():
    pytest.importorskip("markdown_it")
    out = opener.markdown_to_html(MM, "t.md", mermaid_src=opener.MERMAID_CDN)
    assert 'integrity="%s"' % opener.MERMAID_CDN_INTEGRITY in out
    assert 'crossorigin="anonymous"' in out


def test_mermaid_file_uri_has_no_integrity():
    pytest.importorskip("markdown_it")
    out = opener.markdown_to_html(MM, "t.md", mermaid_src="file:///tmp/m.js")
    assert "integrity" not in out
    assert "crossorigin" not in out


def test_no_mermaid_no_script():
    pytest.importorskip("markdown_it")
    out = opener.markdown_to_html("# hi\n\n```python\nx\n```\n", "t.md")
    assert "<script" not in out


def test_mermaid_theme_follows_color_scheme():
    pytest.importorskip("markdown_it")
    out = opener.markdown_to_html(MM, "t.md", mermaid_src="file:///m.js", nonce="N")
    init = re.search(r"<script nonce=\"N\">(if \(window\.mermaid\) mermaid\.initialize[^<]*)</script>", out).group(1)
    assert "startOnLoad: true" in init
    assert "prefers-color-scheme: dark" in init
    assert '"dark"' in init and '"default"' in init


def test_mermaid_local_path(isolated_dirs):
    assert opener.mermaid_local_path() == isolated_dirs / "data" / "mermaid.min.js"


def test_mermaid_src(isolated_dirs):
    assert opener.mermaid_src() == opener.MERMAID_CDN
    f = opener.mermaid_local_path()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("//")
    assert opener.mermaid_src() == f.as_uri()
    assert opener.mermaid_src().startswith("file://")


def test_mermaid_src_default_in_document(isolated_dirs):
    pytest.importorskip("markdown_it")
    # mermaid_src を渡さなければ mermaid_src() の結果が使われる
    assert opener.MERMAID_CDN in opener.markdown_to_html(MM, "t.md")
    f = opener.mermaid_local_path()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("//")
    out = opener.markdown_to_html(MM, "t.md")
    assert 'src="%s"' % f.as_uri() in out
    assert opener.MERMAID_CDN not in out


def test_mermaid_nonce_cdn():
    pytest.importorskip("markdown_it")
    out = opener.markdown_to_html(MM, "t.md", mermaid_src=opener.MERMAID_CDN, nonce="N1")
    assert ('<script nonce="N1" src="%s" integrity="%s" crossorigin="anonymous"></script>'
            % (opener.MERMAID_CDN, opener.MERMAID_CDN_INTEGRITY)) in out
    assert '<script nonce="N1">if (window.mermaid) mermaid.initialize(' in out
    assert "script-src 'nonce-N1'" in _csp(out)


def test_mermaid_nonce_local():
    pytest.importorskip("markdown_it")
    out = opener.markdown_to_html(MM, "t.md", mermaid_src="file:///m.js", nonce="N2")
    assert '<script nonce="N2" src="file:///m.js"></script>' in out
    assert '<script nonce="N2">if (window.mermaid) mermaid.initialize' in out
    assert "integrity" not in out


@pytest.mark.parametrize("bad", ["", 'a"b', "a b", "a'b", "a<b>", "a;b", "a\nb"])
def test_invalid_nonce_raises(bad):
    pytest.importorskip("markdown_it")
    with pytest.raises(ValueError):
        opener.markdown_to_html(MM, "t.md", nonce=bad)


def test_nonce_random_when_omitted():
    pytest.importorskip("markdown_it")
    a = opener.markdown_to_html(MM, "t.md")
    b = opener.markdown_to_html(MM, "t.md")
    na = re.search(r"script-src 'nonce-([^']+)'", a).group(1)
    nb = re.search(r"script-src 'nonce-([^']+)'", b).group(1)
    assert na and nb and na != nb
    assert 'nonce="%s"' % na in a
    assert a != b


def test_document_script_has_no_nonce():
    pytest.importorskip("markdown_it")
    text = "```mermaid\nA\n```\n\n<script>alert(1)</script>\n"
    out = opener.markdown_to_html(text, "t.md", mermaid_src="file:///m.js", nonce="N3")
    assert "<script>alert(1)</script>" in out  # 文書の script はそのまま (CSP が止める)
    scripts = re.findall(r"<script[^>]*>", out)
    assert scripts.count('<script nonce="N3">') == 1
    assert [s for s in scripts if "nonce" not in s] == ["<script>"]


def test_head_order_mermaid():
    pytest.importorskip("markdown_it")
    out = opener.markdown_to_html(MM, "t.md", Path("/tmp/x"), nonce="N")
    head = _head(out)
    keys = ('<meta charset="utf-8">', "<base ", "Content-Security-Policy",
            '<script nonce="N" src=', '<script nonce="N">if (window.mermaid) mermaid.initialize', "<title>")
    pos = [head.index(k) for k in keys]
    assert pos == sorted(pos)
    assert len(set(pos)) == len(keys)


# 文書が閉じていないタグで終わっても、xviewer の script は文書の前 (head) にあるので、
# nonce が文書に取り込まれない
@pytest.mark.parametrize("tail", [
    '<script src="https://evil.example/x.js" a=',
    "<script",
    "<script a=",
    '<img a="',
    "<!--",
    "<textarea>",
])
def test_mermaid_script_before_document(tail):
    pytest.importorskip("markdown_it")
    out = opener.markdown_to_html(MM + "\n" + tail, "t.md", nonce="N")
    assert out.count('nonce="N"') == 2
    body_start = out.index("<body")
    assert all(m.start() < body_start for m in re.finditer('nonce="N"', out))
    assert "nonce" not in _body(out)


def test_no_script_after_head():
    pytest.importorskip("markdown_it")
    out = opener.markdown_to_html(MM, "t.md", nonce="N")
    assert out.endswith("</body></html>\n")
    after_head = out.split("</head>")[1]
    assert "mermaid.initialize" not in after_head
    assert "mermaid.min.js" not in after_head
    assert "<script src=" not in after_head


def test_line_numbers_mermaid_unchanged():
    pytest.importorskip("markdown_it")
    text = "x\n\n" + MM
    plain = opener.markdown_to_html(text, "t.md", nonce="N")
    out = opener.markdown_to_html(text, "t.md", line_numbers=True, nonce="N")
    pre = '<pre class="mermaid">A --&gt; B\n</pre>'
    assert pre in plain
    assert '<div class="xv-ln-block">%s%s\n</div>' % (ln(3), pre) in out
    assert numbers(_body(out)) == [1, 3]
    assert out.count("mermaid.initialize") == 1


def test_line_numbers_blockquote_starting_with_mermaid():
    pytest.importorskip("markdown_it")
    assert nums("\n> ```mermaid\n> A\n> ```\n") == [2]


def test_mermaid_initialize_guarded():
    # mermaid.js を読めないときに ReferenceError にならないよう、あるときだけ初期化する
    pytest.importorskip("markdown_it")
    doc = opener.markdown_to_html("```mermaid\nA\n```\n", "t.md", nonce="N")
    assert '<script nonce="N">if (window.mermaid) mermaid.initialize(' in doc


def test_mermaid_src_default_can_be_replaced(monkeypatch):
    # 既定の mermaid.js の場所は、呼ぶときに opener.mermaid_src() から引く
    pytest.importorskip("markdown_it")
    monkeypatch.setattr(opener, "mermaid_src", lambda: "file:///x/m.js")
    doc = opener.markdown_to_html("```mermaid\nA\n```\n", "t.md", nonce="N")
    assert '<script nonce="N" src="file:///x/m.js"></script>' in doc


# --- Markdown の HTML タグの扱い (#11) ---

MODES = ("text", "safe", "raw")
META_SRC = '<meta http-equiv="refresh" content="0;url=http://evil">\n'


def _has_csp(out):
    return "Content-Security-Policy" in out


def test_raw_mode_keeps_tags():
    # raw はタグとスクリプトがそのまま残り、CSP も nonce も無い。<meta> も置き換えない
    pytest.importorskip("markdown_it")
    src = "<b>x</b>\n\n<script>alert(1)</script>\n\n" + META_SRC
    out = opener.markdown_to_html(src, "t.md", html_mode="raw")
    body = _body(out)
    assert "<b>x</b>" in body and "<script>alert(1)</script>" in body
    assert '<meta http-equiv="refresh"' in body and "&lt;meta" not in body
    assert not _has_csp(out) and "nonce" not in out


def test_text_mode_escapes_html():
    pytest.importorskip("markdown_it")
    body = _body(opener.markdown_to_html("<b>x</b>\n\n<script>alert(1)</script>\n", "t.md", html_mode="text"))
    assert "&lt;b&gt;x&lt;/b&gt;" in body and "&lt;script&gt;alert(1)&lt;/script&gt;" in body
    assert "<b>" not in body and "<script" not in body


def test_text_mode_keeps_mermaid_script():
    pytest.importorskip("markdown_it")
    out = opener.markdown_to_html(MM + "\n<b>x</b>\n", "t.md", mermaid_src="file:///m.js", nonce="N",
                                  html_mode="text")
    assert '<pre class="mermaid">A --&gt; B\n</pre>' in out
    assert '<script nonce="N" src="file:///m.js"></script>' in out
    assert '<script nonce="N">if (window.mermaid) mermaid.initialize(' in out
    assert "&lt;b&gt;x&lt;/b&gt;" in _body(out)


def test_text_mode_has_csp_and_neutralizes_meta():
    # A2: text にも safe と同じ CSP (nonce) があり、<meta> も置き換える
    pytest.importorskip("markdown_it")
    out = opener.markdown_to_html(MM + "\n" + META_SRC, "t.md", nonce="N", html_mode="text")
    assert "script-src 'nonce-N'" in _csp(out)
    assert not re.search(r"<(meta|base)", _body(out), re.I)
    assert "&lt;meta" in _body(out)


def test_raw_has_no_csp_but_safe_and_text_have():
    pytest.importorskip("markdown_it")
    out = {m: opener.markdown_to_html(MM, "t.md", nonce="N", html_mode=m) for m in MODES}
    assert not _has_csp(out["raw"]) and "nonce" not in out["raw"]
    for m in ("safe", "text"):
        assert _has_csp(out[m]) and out[m].count('nonce="N"') == 2


def test_raw_head_order_without_csp():
    # head の並びは CSP を除いて同じ
    pytest.importorskip("markdown_it")
    out = opener.markdown_to_html(MM, "t.md", Path("/tmp/x"), html_mode="raw")
    head = _head(out)
    keys = ('<meta charset="utf-8">', "<base ", "<script src=", "<script>if (window.mermaid) mermaid.initialize",
            "<title>")
    pos = [head.index(k) for k in keys]
    assert pos == sorted(pos) and len(set(pos)) == len(keys)


def test_default_is_safe():
    pytest.importorskip("markdown_it")
    src = "<b>x</b>\n\n" + MM
    default = opener.markdown_to_html(src, "t.md", nonce="N")
    assert default == opener.markdown_to_html(src, "t.md", nonce="N", html_mode="safe")
    assert _has_csp(default)


@pytest.mark.parametrize("bad", [None, "bogus", True, ""])
def test_invalid_html_mode_falls_back_to_safe(bad):
    pytest.importorskip("markdown_it")
    src = "<b>x</b>\n\n<script>alert(1)</script>\n\n" + MM
    safe = opener.markdown_to_html(src, "t.md", nonce="N", html_mode="safe")
    assert opener.markdown_to_html(src, "t.md", nonce="N", html_mode=bad) == safe


@pytest.mark.parametrize("mode", ["text", "raw"])
def test_line_numbers_text_and_raw(mode):
    pytest.importorskip("markdown_it")
    out = opener.markdown_to_html("a\n\n# H\n\n- x\n", "t.md", line_numbers=True, html_mode=mode)
    assert numbers(_body(out)) == [1, 3, 5]


@pytest.mark.parametrize("mode", MODES)
def test_mermaid_script_in_head_in_every_mode(mode):
    pytest.importorskip("markdown_it")
    out = opener.markdown_to_html(MM, "t.md", nonce="N", html_mode=mode)
    assert "mermaid.initialize" in _head(out)
    assert out.count("mermaid.initialize") == 1


@pytest.mark.parametrize("mode", MODES)
def test_no_script_after_head_in_every_mode(mode):
    pytest.importorskip("markdown_it")
    out = opener.markdown_to_html(MM + "\n<script", "t.md", nonce="N", html_mode=mode)
    after_head = out.split("</head>")[1]
    assert "mermaid.initialize" not in after_head
    assert "mermaid.min.js" not in after_head
    assert "<script src=" not in after_head


def test_raw_mermaid_script_has_no_nonce():
    pytest.importorskip("markdown_it")
    out = opener.markdown_to_html(MM, "t.md", mermaid_src="file:///m.js", nonce="N", html_mode="raw")
    assert '<script src="file:///m.js"></script>' in out
    assert "<script>if (window.mermaid) mermaid.initialize(" in out
    assert "nonce" not in out


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("bad", ["", 'a"b', "a b", "a<b>", "a\nb"])
def test_invalid_nonce_raises_in_every_mode(mode, bad):
    pytest.importorskip("markdown_it")
    with pytest.raises(ValueError):
        opener.markdown_to_html(MM, "t.md", nonce=bad, html_mode=mode)


@pytest.mark.parametrize("mode", MODES)
def test_markdown_javascript_link_is_not_href(mode):
    pytest.importorskip("markdown_it")
    out = opener.markdown_to_html("[x](javascript:alert(1))\n", "t.md", html_mode=mode)
    assert 'href="javascript:' not in out.lower()


def test_open_file_passes_md_html_raw(monkeypatch, tmp_path, isolated_dirs):
    pytest.importorskip("markdown_it")
    opened = []
    monkeypatch.setattr(opener.webbrowser, "open", lambda url: opened.append(url) or True)
    md = tmp_path / "r.md"
    md.write_text("<b>hi</b>\n", encoding="utf-8")
    assert opener.open_file(md, md_html="raw") == "ブラウザ"
    if sys.platform != "win32":
        doc = Path(opened[0][len("file://"):]).read_text(encoding="utf-8")
        assert "<b>hi</b>" in doc and not _has_csp(doc)
        # 既定 (safe) では CSP が付く
        opener.open_file(md)
        assert _has_csp(Path(opened[1][len("file://"):]).read_text(encoding="utf-8"))


@pytest.mark.parametrize("mode", [None, "TEXT", "bogus"])
def test_parts_normalizes_html_mode(mode):
    # markdown_to_html_parts も不明な値は safe (HTML を解釈する) として扱う
    pytest.importorskip("markdown_it")
    body, _ = opener.markdown_to_html_parts("<b>x</b>\n", html_mode=mode)
    assert body == opener.markdown_to_html_parts("<b>x</b>\n", html_mode="safe")[0]
