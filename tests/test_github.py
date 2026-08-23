from utils.github import validate_github_url


def test_valid_https_url():
    assert validate_github_url("https://github.com/octocat/Hello-World")


def test_valid_url_with_git_suffix():
    assert validate_github_url("https://github.com/octocat/Hello-World.git")


def test_valid_url_with_trailing_slash():
    assert validate_github_url("https://github.com/octocat/Hello-World/")


def test_rejects_non_github_host():
    assert not validate_github_url("https://gitlab.com/octocat/Hello-World")


def test_rejects_garbage_input():
    assert not validate_github_url("not a url")


def test_rejects_empty_string():
    assert not validate_github_url("")


def test_rejects_none():
    assert not validate_github_url(None)


def test_rejects_url_missing_repo_name():
    assert not validate_github_url("https://github.com/octocat")
