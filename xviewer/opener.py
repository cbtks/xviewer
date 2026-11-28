"""ファイルを開く処理。

  - Markdown           → HTML に変換してブラウザで開く (markdown-it-py が無いときは memo へ渡す)
  - その他のテキスト   → memo コマンドへ渡す
  - テキスト以外       → 拡張子に関連付けられたアプリで開く (Windows は os.startfile)
"""

from __future__ import annotations

import hashlib
import html
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

from .config import cache_dir, data_dir, normalize_markdown_html

MARKDOWN_EXTS = {".md", ".markdown", ".mdown", ".mkd", ".mkdn"}

TEXT_EXTS = {
    ".txt", ".text", ".log", ".csv", ".tsv", ".ini", ".cfg", ".conf", ".config", ".toml", ".yaml", ".yml",
    ".json", ".jsonc", ".xml", ".xsd", ".xsl", ".html", ".htm", ".css", ".scss", ".less", ".svg",
    ".py", ".pyw", ".pyi", ".rb", ".pl", ".pm", ".php", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx",
    ".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".hh", ".cs", ".java", ".kt", ".kts", ".go", ".rs",
    ".swift", ".m", ".mm", ".scala", ".lua", ".r", ".jl", ".dart", ".vb", ".vbs", ".bas", ".f90",
    ".sh", ".bash", ".zsh", ".fish", ".ps1", ".psm1", ".bat", ".cmd", ".sql", ".rst", ".adoc", ".tex",
    ".org", ".diff", ".patch", ".properties", ".env", ".gitignore", ".gitattributes", ".editorconfig",
    ".dockerfile", ".mk", ".cmake", ".gradle", ".vue", ".svelte", ".el", ".vim", ".service", ".desktop",
}
TEXT_NAMES = {
    "makefile", "dockerfile", "license", "licence", "readme", "changelog", "authors", "copying",
    "todo", "news", "install", "gemfile", "rakefile", "procfile", "vagrantfile", "cmakelists.txt",
}
BINARY_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp", ".tif", ".tiff", ".pdf", ".zip", ".gz",
    ".tgz", ".bz2", ".xz", ".7z", ".rar", ".tar", ".exe", ".dll", ".so", ".dylib", ".o", ".a", ".lib",
    ".class", ".jar", ".pyc", ".doc", ".docx", ".xls", ".xlsx", ".xlsm", ".ppt", ".pptx", ".odt",
    ".ods", ".odp", ".mp3", ".mp4", ".wav", ".flac", ".ogg", ".avi", ".mkv", ".mov", ".wmv", ".ttf",
    ".otf", ".woff", ".woff2", ".msi", ".iso", ".db", ".sqlite",
}


def is_markdown(name: str) -> bool:
    return Path(name).suffix.lower() in MARKDOWN_EXTS


def is_text_file(path: Path) -> bool:
    """拡張子で判断し、分からなければ先頭を読んで判断する。"""
    suffix = path.suffix.lower()
    if suffix in TEXT_EXTS or suffix in MARKDOWN_EXTS or path.name.lower() in TEXT_NAMES:
        return True
    if suffix in BINARY_EXTS:
        return False
    try:
        with open(path, "rb") as f:
            head = f.read(8192)
    except OSError:
        return False
    return looks_like_text(head)


def looks_like_text(data: bytes) -> bool:
    if not data:
        return True
    if data.startswith((b"\xef\xbb\xbf", b"\xff\xfe", b"\xfe\xff")):
        return True
    if b"\0" in data:
        return False
    for enc in ("utf-8", "cp932", "euc-jp"):
        try:
            # 末尾で多バイト文字が切れていても失敗にしない
            data.decode(enc) if len(data) < 8192 else data[:-4].decode(enc)
            return True
        except UnicodeDecodeError:
            continue
    return False


# ---------------------------------------------------------------- Markdown
CSS = """
body { max-width: 980px; margin: 2em auto; padding: 0 1.5em; line-height: 1.65;
       font-family: -apple-system, "Segoe UI", "Noto Sans JP", "Hiragino Sans", Meiryo, sans-serif;
       color: #1f2328; background: #fff; }
h1, h2 { border-bottom: 1px solid #d1d9e0; padding-bottom: .3em; }
code, pre { font-family: ui-monospace, "Cascadia Code", Consolas, "Noto Sans Mono", monospace; font-size: 90%; }
code { background: #eff1f3; padding: .15em .35em; border-radius: 4px; }
pre { background: #f6f8fa; padding: 1em; overflow: auto; border-radius: 6px; line-height: 1.45; }
pre code { background: none; padding: 0; }
table { border-collapse: collapse; } th, td { border: 1px solid #d1d9e0; padding: .35em .8em; }
th { background: #f6f8fa; }
blockquote { margin: 0; padding: 0 1em; color: #59636e; border-left: .25em solid #d1d9e0; }
img { max-width: 100%; }
a { color: #0969da; }
@media (prefers-color-scheme: dark) {
  body { color: #e6edf3; background: #0d1117; }
  code { background: #262c36; } pre, th { background: #161b22; }
  h1, h2, th, td { border-color: #3d444d; } blockquote { color: #9198a1; border-color: #3d444d; }
  a { color: #4493f8; }
}
"""


def decode_text(data: bytes) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", "replace")
    for enc in ("utf-8", "cp932", "euc-jp"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


# 行番号を付けるとき (line_numbers=True) に CSS の後に足す。memo の preview.py と同じ作り
# 番号の line-height のフォールバック 2.2 は、本文の 1.65 を番号の 0.75rem で割った値 (1.65 / 0.75)
LN_CSS = """
body.xv-ln-on { padding-left: 4.5em; }
.xv-ln-block { position: relative; }
/* 番号の行の高さを、置き場所 (親) の行の高さに揃える。lh が使えなければ 1.65 行 */
.xv-ln { position: absolute; right: 100%; margin-right: 0.9rem;
         font-family: monospace, monospace; font-size: 0.75rem; font-weight: normal;
         font-style: normal; line-height: 2.2; line-height: 1lh; color: #888;
         white-space: pre; text-align: right; }
/* 区切り線は高さがほぼ無いので、番号の中ほどを線に合わせる */
.xv-ln-block:has(> hr) > .xv-ln { top: -0.8rem; }
@media (prefers-color-scheme: dark) {
  .xv-ln { color: #999; }
}
@media print {
  .xv-ln { color: #666; }
}
"""


# Mermaid.js。ローカルの data_dir()/mermaid.min.js があればそれを使い、無ければ CDN から取る。
# 値は memo (preview.py) と同じ。CDN のときだけ SRI (integrity) を付ける
MERMAID_CDN = "https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js"
MERMAID_CDN_INTEGRITY = "sha384-rbtjAdnIQE/aQJGEgXrVUlMibdfTSa4PQju4HDhN3sR2PmaKFzhEafuePsl9H/9I"


def mermaid_local_path() -> Path:
    return data_dir() / "mermaid.min.js"


def mermaid_src() -> str:
    """mermaid.js の場所。ローカルにファイルがあれば file:// の URI、無ければ CDN の URL。"""
    p = mermaid_local_path()
    if p.is_file():
        return p.as_uri()
    return MERMAID_CDN


def _default_mermaid_src() -> str:
    # markdown_to_html の引数 mermaid_src に隠れるので、呼ぶときにモジュールの mermaid_src を引く
    # (別名を import 時に束ねると、差し替えた mermaid_src が使われない)
    return mermaid_src()


def _is_mermaid(tok) -> bool:
    """コードブロックの言語が mermaid か (大文字小文字は問わない)。"""
    words = tok.info.strip().split(None, 1)
    return bool(words) and words[0].lower() == "mermaid"


def have_markdown_it() -> bool:
    """markdown-it-py を import できるか。見つかっても壊れている (依存が無いなど) ときは偽にして memo へ回す。"""
    try:
        import markdown_it  # noqa: F401
    except (ImportError, ValueError):
        return False
    return True


def _ln(n: int) -> str:
    # 区切りの空白は span の中に入れる (外に置くと、番号が absolute のため空白が畳まれる)
    return '<span class="xv-ln">%d </span>' % n


# 何も表示しない生の HTML (コメントだけ、閉じタグだけ) には番号を付けない
_SILENT_HTML = re.compile(r"\A\s*(?:<!--.*?-->\s*|</[A-Za-z][^>]*>\s*)+\Z", re.S)


def _used(env: dict, n: int) -> None:
    """番号 n をブロックの中に出したことを記録する。"""
    env.setdefault("xv_ln_used", set()).add(n)


def _number_code(out: str, content: str, first: int) -> str:
    """既定の描画 out (<pre><code…>エスケープした content</code></pre>) の
    コードの各行の先頭に、first から始まる番号を入れる。"""
    from markdown_it.common.utils import escapeHtml

    escaped = escapeHtml(content)
    tail = escaped + "</code></pre>\n"
    if not out.endswith(tail):
        return out
    lines = escaped.split("\n")
    last = len(lines) - 1 if lines[-1] == "" else len(lines)
    for i in range(last):
        lines[i] = _ln(first + i) + lines[i]
    return out[:len(out) - len(tail)] + "\n".join(lines) + "</code></pre>\n"


_CONTAINERS = ("blockquote_open", "bullet_list_open", "ordered_list_open", "list_item_open")


def _lead(tokens, i: int, j: int):
    """ブロック tokens[i:j] で最初に中身を表示するトークン (入れ子の入れ物と、
    何も表示しない生の HTML を飛ばす)。無ければ None。"""
    for t in tokens[i:j]:
        if t.type in _CONTAINERS:
            continue
        if t.type == "html_block" and _SILENT_HTML.match(t.content):
            continue
        return t if t.nesting != -1 else None
    return None


def _mark_line_numbers(tokens) -> None:
    """番号を要素の中に入れるトークンの meta["xv_ln"] に開始行 (1 始まり) を入れる。"""
    stack: list[str] = []
    for i, tok in enumerate(tokens):
        if tok.type == "list_item_open" and tok.map:
            nxt = tokens[i + 1] if i + 1 < len(tokens) else None
            start = tok.map[0]
            # 1 行目が空の項目 ("-" だけの行) は、中身の始まる行にする
            if nxt is not None and nxt.map and nxt.map[0] > start:
                start = nxt.map[0]
            first = nxt if nxt is not None and nxt.map and nxt.map[0] == start else None
            if first is None:
                tok.meta["xv_ln"] = start + 1
            elif first.type in ("paragraph_open", "heading_open") and not first.hidden:
                # 緩いリストの段落と見出しは、要素の中の先頭に入れる
                first.meta["xv_ln"] = start + 1
            elif first.type in _CONTAINERS or (first.type == "fence" and not _is_mermaid(first)):
                # 入れ子のリスト・引用は中で番号を付ける。コードは ``` の行に付けない
                pass
            else:
                tok.meta["xv_ln"] = start + 1
        elif (tok.type in ("paragraph_open", "heading_open") and tok.map
              and stack and stack[-1] == "blockquote_open"):
            tok.meta["xv_ln"] = tok.map[0] + 1
        elif tok.level == 0 and tok.type in ("heading_open", "paragraph_open") and tok.map:
            # div の直下に置くと、コピーで番号の後が改行になるため要素の中に入れる
            tok.meta["xv_ln"] = tok.map[0] + 1
        if tok.nesting == 1:
            stack.append(tok.type)
        elif tok.nesting == -1:
            stack.pop()


def _render_numbered(md, tokens, env: dict) -> str:
    """トップレベルのブロックごとに描いて <div class="xv-ln-block"> で包む。"""
    _mark_line_numbers(tokens)
    parts: list[str] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        j = i + 1
        if tok.nesting == 1:
            depth = 1
            while depth:
                depth += tokens[j].nesting
                j += 1
        env["xv_ln_used"] = set()
        inner = md.renderer.render(tokens[i:j], md.options, env)
        if not tok.map:
            parts.append(inner)
        elif tok.type == "html_block":
            # 生の HTML は div で包まない (<details> などの開きタグだけのブロックが
            # div の終わりで閉じられてしまう)。番号は高さの無い div に入れて前に置く
            if not _SILENT_HTML.match(tok.content):
                parts.append('<div class="xv-ln-block">%s</div>\n' % _ln(tok.map[0] + 1))
            parts.append(inner)
        else:
            # div の直下の番号は、最初に中身を表示する要素の行にする
            # ("-" だけの行や、コメントだけの行には付けない)
            lead = _lead(tokens, i, j)
            n = lead.map[0] + 1 if lead is not None and lead.map else tok.map[0] + 1
            if n in env["xv_ln_used"] or (
                    lead is not None and lead.type == "fence" and not _is_mermaid(lead)):
                # 中の要素が同じ番号を持つなら、div の直下には出さない。
                # コードブロックの ``` の行には番号を付けない (引用の先頭のコードも)
                parts.append('<div class="xv-ln-block">%s</div>\n' % inner)
            else:
                parts.append('<div class="xv-ln-block">%s%s</div>\n' % (_ln(n), inner))
        i = j
    return "".join(parts)


def markdown_to_html_parts(text: str, *, line_numbers: bool = False, html_mode: str = "safe") -> tuple[str, bool]:
    """markdown-it-py で HTML の本文にする。無いときは ImportError (呼ぶ前に have_markdown_it() で確かめる)。
    line_numbers が真なら、元の Markdown の行番号を各ブロックの左に入れる。
    html_mode が text のときは、Markdown 内の HTML を解釈せず文字として出す。
    html_mode は正規化してから使う (不明な値は safe。HTML を解釈する)。
    戻り値は (本文, Mermaid のブロックがあるか)。mermaid のコードブロックは <pre class="mermaid"> にする。"""
    from markdown_it import MarkdownIt

    html_mode = normalize_markdown_html(html_mode)

    md = MarkdownIt("commonmark", {"html": html_mode != "text", "linkify": False}).enable(["table", "strikethrough"])
    default_fence = md.renderer.rules.get("fence") or md.renderer.fence
    default_code_block = md.renderer.rules.get("code_block") or md.renderer.code_block

    def fence(self, tokens, idx, options, env):
        tok = tokens[idx]
        if _is_mermaid(tok):
            env["xv_mermaid"] = True
            return '<pre class="mermaid">%s</pre>\n' % html.escape(tok.content)
        out = default_fence(tokens, idx, options, env)
        if line_numbers and tok.map:
            # ``` の次の行からコードの行を数える
            new = _number_code(out, tok.content, tok.map[0] + 2)
            if new != out:
                _used(env, tok.map[0] + 2)
            out = new
        return out

    def code_block(self, tokens, idx, options, env):
        tok = tokens[idx]
        out = default_code_block(tokens, idx, options, env)
        if tok.map:
            new = _number_code(out, tok.content, tok.map[0] + 1)
            if new != out:
                _used(env, tok.map[0] + 1)
            out = new
        return out

    def with_ln(self, tokens, idx, options, env):
        s = self.renderToken(tokens, idx, options, env)
        n = tokens[idx].meta.get("xv_ln")
        if not n:
            return s
        _used(env, n)
        return s + _ln(n)

    md.add_render_rule("fence", fence)
    env: dict = {}
    if line_numbers:
        md.add_render_rule("code_block", code_block)
        for name in ("list_item_open", "paragraph_open", "heading_open"):
            md.add_render_rule(name, with_ln)
        body = _render_numbered(md, md.parse(text, env), env)
    else:
        body = md.renderer.render(md.parse(text, env), md.options, env)
    return body, bool(env.get("xv_mermaid"))


# safe と text のときだけ当てる (raw では CSP を置かない)。
# 他人のリポジトリやリモートの Markdown を file:// のページとして開くので、埋め込まれた HTML の
# スクリプト・iframe・object・外部への通信・フォーム送信を CSP で禁じる。画像と埋め込みの style だけ許す。
# script-src は、xviewer が head に置く Mermaid の 2 つの <script> だけを nonce で許す
# (%s は nonce。文書の <script> には nonce が無いので止まる。Mermaid の無い文書でも同じ CSP にする)。
# font-src は Mermaid の図がフォントを使うことがあるため。
# frame-ancestors は <meta> の CSP では無視されるので入れない
CSP_TEMPLATE = ("default-src 'none'; script-src 'nonce-%s'; img-src * data: file:; "
                "style-src 'unsafe-inline'; font-src data: file:; base-uri 'none'; form-action 'none'")

# nonce に使える文字 (base64url)。CSP と属性値にそのまま入れるため、これだけにする
_NONCE_RE = re.compile(r"[A-Za-z0-9_-]+")

# safe と text のときだけ当てる (raw では本文に当てない)。
# CSP では止められない <meta http-equiv="refresh"> と、相対リンクの基準を変える <base> は、
# 開始の < だけを &lt; に置き換えて文字にする。
# - タグごと取り除くと、<me<meta>ta ...> のように前後がつながって新しいタグができる。
# - HTML のタグ名は空白、/、> か文書の終わりで切れるので、閉じていないタグも対象にする。
# - <metadata> などタグ名が続くものは別のタグなので残す。
# - 生テキストの要素 (<style>、<xmp> など) の中のタグも文字になるので、すべて置き換えてよい。
_ACTIVE_START = re.compile(r"<(?=(?:meta|base)(?:[\s/>]|\Z))", re.IGNORECASE)


def sanitize_body(body: str) -> str:
    return _ACTIVE_START.sub("&lt;", body)


def markdown_to_html(text: str, title: str, base_dir: Path | None = None, *, line_numbers: bool = False,
                     mermaid_src: str | None = None, nonce: str | None = None, html_mode: str = "safe") -> str:
    """Markdown を 1 枚の HTML にする。html_mode は text / safe / raw (config.MARKDOWN_HTML_MODES)。
    raw は CSP も nonce も sanitize_body も使わず、本文の HTML をそのまま描画する。
    mermaid_src は mermaid.js の場所 (None なら opener.mermaid_src())。
    nonce は CSP と script に入れる値 (None なら毎回作る。テスト用)。"""
    html_mode = normalize_markdown_html(html_mode)
    raw = html_mode == "raw"
    if nonce is None:
        nonce = secrets.token_urlsafe(16)
    elif not (isinstance(nonce, str) and _NONCE_RE.fullmatch(nonce)):
        raise ValueError("nonce は base64url の文字だけにする: %r" % (nonce,))
    base = f'<base href="{html.escape(base_dir.as_uri().rstrip("/") + "/")}">' if base_dir else ""
    css = CSS + LN_CSS if line_numbers else CSS
    body_attr = ' class="xv-ln-on"' if line_numbers else ""
    body, has_mermaid = markdown_to_html_parts(text, line_numbers=line_numbers, html_mode=html_mode)
    script = ""
    if has_mermaid:
        src = mermaid_src if mermaid_src is not None else _default_mermaid_src()
        nonce_attr = f' nonce="{html.escape(nonce, quote=True)}"' if not raw else ""
        # integrity と crossorigin は CDN のときだけ付ける (ローカルの file:// には付けない)
        sri = ""
        if src == MERMAID_CDN:
            sri = f' integrity="{MERMAID_CDN_INTEGRITY}" crossorigin="anonymous"'
        # 配色はブラウザの明暗 (prefers-color-scheme) に合わせる。表示した後に設定を変えても描き直さない。
        # mermaid.js を読めない (オフラインなど) ときは何もせず、原文のまま表示する
        script = (
            f'<script{nonce_attr} src="{html.escape(src, quote=True)}"{sri}></script>'
            f'<script{nonce_attr}>if (window.mermaid) mermaid.initialize({{startOnLoad: true, '
            'theme: matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "default"});</script>'
        )
    # charset、xviewer 自身の <base>、CSP、script の順に置く。<base> を CSP より前に置くので、
    # base-uri 'none' に拒否されない。文書の中の <base> は 2 つ目以降になり、仕様で無視される。
    # CSP は文書の <meta> より前にあればよい (本文の <meta> は sanitize_body が文字にする)。
    # script は body の後ではなく head に置く。body の後に置くと、本文の閉じていないタグ
    # (<script a= など) に属性として取り込まれ、nonce を取られる (cbtks/memo#79)。
    # nonce で許すのは、ここで置く xviewer の script だけ。sanitize_body は body にだけ当て、head の script には当てない
    # raw は CSP を置かない (script にも nonce を付けない)
    csp = "" if raw else f'<meta http-equiv="Content-Security-Policy" content="{CSP_TEMPLATE % nonce}">'
    return (
        "<!doctype html>\n<html><head>"
        '<meta charset="utf-8">'
        f"{base}"
        f"{csp}"
        f"{script}"
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{html.escape(title)}</title><style>{css}</style></head>\n"
        f"<body{body_attr}>\n"
        f"{body if raw else sanitize_body(body)}\n</body></html>\n"
    )


def open_markdown(path: Path, base_dir: Path | None = None, *, line_numbers: bool = False,
                  html_mode: str = "safe") -> Path:
    data = path.read_bytes()
    doc = markdown_to_html(decode_text(data), path.name, base_dir, line_numbers=line_numbers, html_mode=html_mode)
    h = hashlib.sha1(str(path.resolve()).encode("utf-8")).hexdigest()[:16]
    out = cache_dir() / "html" / h / (path.stem + ".html")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(doc, encoding="utf-8")
    if not webbrowser.open(out.as_uri()):
        open_with_associated_app(out)
    return out


# ---------------------------------------------------------------- 外部アプリ
def _spawn(cmd: list[str]) -> None:
    kwargs: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(cmd, **kwargs)


def build_memo_command(template: str, path: Path) -> list[str]:
    """memo_command の文字列からコマンドを組み立てる。{file} があれば置き換え、無ければ末尾に付ける。"""
    parts = shlex.split(template, posix=(sys.platform != "win32")) or ["memo"]
    if sys.platform == "win32":
        parts = [p[1:-1] if len(p) >= 2 and p[0] == p[-1] == '"' else p for p in parts]
    if any("{file}" in p for p in parts):
        return [p.replace("{file}", str(path)) for p in parts]
    return parts + [str(path)]


def send_to_memo(path: Path, template: str = "memo") -> str:
    """テキストファイルを memo で開く。memo が無ければ代わりのエディタで開き、使ったものを返す。"""
    cmd = build_memo_command(template, path)
    if shutil.which(cmd[0]) or os.path.isfile(cmd[0]):
        _spawn(cmd)
        return cmd[0]
    if sys.platform == "win32":
        _spawn(["notepad.exe", str(path)])
        return "notepad"
    open_with_associated_app(path)
    return "関連付けられたアプリ"


def open_with_associated_app(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        _spawn(["open", str(path)])
    else:
        _spawn(["xdg-open", str(path)])


def open_file(path: Path, *, memo_command: str = "memo", base_dir: Path | None = None,
              md_line_numbers: bool = True, md_html: str = "safe") -> str:
    """種類に応じて開く。何で開いたかを返す (ステータス表示用)。"""
    if is_markdown(path.name):
        if not have_markdown_it():
            # 代わりの変換は持たない。テキストとして memo へ渡す
            return f"{send_to_memo(path, memo_command)} (markdown-it-py が無いため)"
        open_markdown(path, base_dir, line_numbers=md_line_numbers, html_mode=md_html)
        return "ブラウザ"
    if is_text_file(path):
        return send_to_memo(path, memo_command)
    open_with_associated_app(path)
    return "関連付けられたアプリ"
