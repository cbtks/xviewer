import pytest


@pytest.fixture(autouse=True)
def isolated_dirs(tmp_path, monkeypatch):
    """設定とキャッシュを一時ディレクトリへ向け、実際の ~/.config や ~/.cache に触れない。"""
    d = tmp_path / "xvdir"
    monkeypatch.setenv("XVIEWER_DIR", str(d))
    return d
