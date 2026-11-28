"""外部コマンド (ssh / git) の実行。"""

from __future__ import annotations

import subprocess
import sys

TIMEOUT = 120  # 秒。ssh / git の 1 回の実行に許す時間


class BackendError(Exception):
    pass


class Interaction(Exception):
    """利用者の操作 (パスワード入力、ホスト鍵の確認など) が要る。GUI が尋ねてから再試行する。"""


def popen_kwargs() -> dict:
    if sys.platform == "win32":
        # GUI から呼ぶときにコンソール窓が出ないようにする
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
    return {}


def run(cmd: list[str], *, env: dict | None = None, timeout: int = TIMEOUT) -> bytes:
    """コマンドを実行して標準出力を返す。失敗したら標準エラーの内容で BackendError。"""
    try:
        p = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            timeout=timeout,
            **popen_kwargs(),
        )
    except FileNotFoundError:
        raise BackendError(f"コマンドが見つかりません: {cmd[0]}") from None
    except subprocess.TimeoutExpired:
        raise BackendError(f"時間切れ ({timeout} 秒): {' '.join(cmd[:3])} ...") from None
    if p.returncode != 0:
        msg = p.stderr.decode("utf-8", "replace").strip() or f"終了コード {p.returncode}"
        raise BackendError(msg)
    return p.stdout
