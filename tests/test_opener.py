import sys
from pathlib import Path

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
    doc = opener.markdown_to_html("# 見出し\n\n| a | b |\n|---|---|\n| 1 | 2 |\n", "t.md", Path("/tmp/x"))
    assert "<h1>見出し</h1>" in doc
    assert "<base href=\"file:///tmp/x/\">" in doc
    assert "<title>t.md</title>" in doc


def test_open_markdown(monkeypatch, tmp_path, isolated_dirs):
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


def test_markdown_blocks_active_content():
    src = ('<script>alert(1)</script>\n\n<meta http-equiv="refresh" content="0;url=http://evil">\n\n'
           '<BASE href="http://evil/">\n\n<img src="a.png">\n')
    doc = opener.markdown_to_html(src, "t.md")
    head = doc.split("</head>")[0]
    # CSP は head の最初の要素で、スクリプトを禁じる
    assert head.index("Content-Security-Policy") < head.index("charset")
    assert "default-src 'none'" in head and "script-src" not in head
    body = doc.split("<body>")[1]
    assert "refresh" not in body and "evil/" not in body
    assert '<img src="a.png">' in body  # 普通の HTML は残す
