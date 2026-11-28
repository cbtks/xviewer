"""ファイルを開く処理。

  - Markdown           → HTML に変換してブラウザで開く
  - その他のテキスト   → memo コマンドへ渡す
  - テキスト以外       → 拡張子に関連付けられたアプリで開く (Windows は os.startfile)
"""

from __future__ import annotations

import hashlib
import html
import os
import re
import shlex
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

from .config import cache_dir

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


def markdown_to_html_body(text: str) -> str:
    """使える変換器を順に試す: markdown-it-py → Python-Markdown → 変換せず <pre>。"""
    try:
        from markdown_it import MarkdownIt

        md = MarkdownIt("commonmark", {"html": True, "linkify": False}).enable(["table", "strikethrough"])
        return md.render(text)
    except ImportError:
        pass
    try:
        import markdown

        return markdown.markdown(text, extensions=["extra", "sane_lists", "toc"])
    except ImportError:
        pass
    return f"<pre>{html.escape(text)}</pre>"


# 他人のリポジトリやリモートの Markdown を file:// のページとして開くので、埋め込まれた HTML の
# スクリプト・iframe・object・外部への通信・フォーム送信を CSP で禁じる。画像と埋め込みの style だけ許す。
# frame-ancestors は <meta> の CSP では無視されるので入れない
CSP = ("default-src 'none'; img-src * data: file:; style-src 'unsafe-inline'; "
       "base-uri 'none'; form-action 'none'")

# CSP では止められない <meta http-equiv="refresh"> と、相対リンクの基準を変える <base> は、
# 開始の < だけを &lt; に置き換えて文字にする。
# - タグごと取り除くと、<me<meta>ta ...> のように前後がつながって新しいタグができる。
# - HTML のタグ名は空白、/、> か文書の終わりで切れるので、閉じていないタグも対象にする。
# - <metadata> などタグ名が続くものは別のタグなので残す。
# - 生テキストの要素 (<style>、<xmp> など) の中のタグも文字になるので、すべて置き換えてよい。
_ACTIVE_START = re.compile(r"<(?=(?:meta|base)(?:[\s/>]|\Z))", re.IGNORECASE)


def sanitize_body(body: str) -> str:
    return _ACTIVE_START.sub("&lt;", body)


def markdown_to_html(text: str, title: str, base_dir: Path | None = None) -> str:
    base = f'<base href="{html.escape(base_dir.as_uri().rstrip("/") + "/")}">' if base_dir else ""
    # charset、xviewer 自身の <base>、CSP の順に置く。<base> を CSP より前に置くので、
    # base-uri 'none' に拒否されない。文書の中の <base> は 2 つ目以降になり、仕様で無視される。
    # CSP は文書の <meta> より前にあればよい (本文の <meta> は sanitize_body が文字にする)
    return (
        "<!doctype html>\n<html><head>"
        '<meta charset="utf-8">'
        f"{base}"
        f'<meta http-equiv="Content-Security-Policy" content="{CSP}">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{html.escape(title)}</title><style>{CSS}</style></head>\n"
        f"<body>\n{sanitize_body(markdown_to_html_body(text))}\n</body></html>\n"
    )


def open_markdown(path: Path, base_dir: Path | None = None) -> Path:
    data = path.read_bytes()
    doc = markdown_to_html(decode_text(data), path.name, base_dir)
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


def open_file(path: Path, *, memo_command: str = "memo", base_dir: Path | None = None) -> str:
    """種類に応じて開く。何で開いたかを返す (ステータス表示用)。"""
    if is_markdown(path.name):
        open_markdown(path, base_dir)
        return "ブラウザ"
    if is_text_file(path):
        return send_to_memo(path, memo_command)
    open_with_associated_app(path)
    return "関連付けられたアプリ"
