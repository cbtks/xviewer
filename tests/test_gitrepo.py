import shutil
import subprocess

import pytest

from xviewer import backends, gitrepo
from xviewer.config import Resource
from xviewer.proc import BackendError


@pytest.mark.parametrize("url, expect", [
    ("https://github.com/owner/repo.git", ("https", "github.com", "GitHub", "owner/repo")),
    ("git@github.com:owner/repo.git", ("ssh", "github.com", "GitHub", "owner/repo")),
    ("ssh://git@gitlab.example.com:2222/group/sub/repo.git", ("ssh", "gitlab.example.com", "GitLab", "group/sub/repo")),
    ("https://gitlab.com/group/repo", ("https", "gitlab.com", "GitLab", "group/repo")),
    ("https://git.example.org/x/y.git", ("https", "git.example.org", "git", "x/y")),
    ("/srv/git/repo.git", ("local", "", "git", "srv/git/repo")),
    ("C:\\repos\\proj", ("local", "", "git", "C:\\repos\\proj")),
])
def test_parse_url(url, expect):
    i = gitrepo.parse_url(url)
    assert (i.protocol, i.host, i.service, i.path) == expect


def test_repo_name():
    assert gitrepo.repo_name("git@github.com:owner/repo.git") == "repo"


def _git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


@pytest.fixture
def origin(tmp_path):
    if not shutil.which("git"):
        pytest.skip("git がありません")
    w = tmp_path / "work"
    w.mkdir()
    _git(w, "init", "-q", "-b", "main")
    _git(w, "config", "user.email", "t@example.com")
    _git(w, "config", "user.name", "t")
    (w / "README.md").write_text("# hello\n", encoding="utf-8")
    (w / "docs").mkdir()
    (w / "docs" / "a.txt").write_text("あいう\n", encoding="utf-8")
    (w / "docs" / "sub").mkdir()
    (w / "docs" / "sub" / "b.bin").write_bytes(b"\0\1\2")
    _git(w, "add", ".")
    _git(w, "commit", "-q", "-m", "init")
    _git(w, "checkout", "-q", "-b", "feature/x")
    (w / "new.txt").write_text("new\n", encoding="utf-8")
    _git(w, "add", ".")
    _git(w, "commit", "-q", "-m", "feat")
    _git(w, "checkout", "-q", "main")
    return w


def test_branches_and_tree(origin):
    url = origin.as_uri()
    repo = gitrepo.Repo(url)
    assert repo.branches() == ["main", "feature/x"]
    assert repo.default_branch() == "main"

    res = Resource(type="git", url=url)
    v = backends.make_view(res, "main")
    assert [(e.name, e.is_dir) for e in v.list_dir("")] == [("docs", True), ("README.md", False)]
    assert [(e.name, e.is_dir) for e in v.list_dir("docs")] == [("sub", True), ("a.txt", False)]
    p = v.fetch("docs/a.txt")
    assert p.read_text(encoding="utf-8") == "あいう\n" and p.name == "a.txt"

    fv = backends.make_view(res, "feature/x")
    assert "new.txt" in [e.name for e in fv.list_dir("")]
    assert "new.txt" not in [e.name for e in v.list_dir("")]


def test_refresh_sees_new_commit(origin):
    url = origin.as_uri()
    v = backends.make_view(Resource(type="git", url=url), "main")
    assert "later.txt" not in [e.name for e in v.list_dir("")]
    (origin / "later.txt").write_text("x", encoding="utf-8")
    _git(origin, "add", ".")
    _git(origin, "commit", "-q", "-m", "later")
    v.repo.ensure_branch("main", refresh=True)
    assert "later.txt" in [e.name for e in v.list_dir("")]


def test_missing_repo(tmp_path):
    with pytest.raises(BackendError):
        gitrepo.Repo(str(tmp_path / "nope")).branches()
