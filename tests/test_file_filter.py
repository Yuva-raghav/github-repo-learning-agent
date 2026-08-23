import json
import os

import pytest

from utils.file_filter import (
    build_directory_tree,
    collect_repo_files,
    detect_languages,
    extract_dependencies,
    read_priority_file_contents,
    select_priority_files,
)


@pytest.fixture
def sample_repo(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("ignored")

    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "junk.js").write_text("ignored")

    (tmp_path / "README.md").write_text("# Demo Project\nA demo.")
    (tmp_path / "requirements.txt").write_text("flask==2.0.0\nrequests>=2.0\n# comment\n")
    (tmp_path / "main.py").write_text("print('hello')\n" * 5)
    (tmp_path / "logo.png").write_bytes(b"\x89PNG\r\n")

    pkg = {"dependencies": {"react": "^18.0.0"}, "devDependencies": {"jest": "^29.0.0"}}
    (tmp_path / "package.json").write_text(json.dumps(pkg))

    return str(tmp_path)


def test_ignores_git_and_node_modules(sample_repo):
    files = collect_repo_files(sample_repo)
    rel_paths = {f.rel_path for f in files}
    assert not any(".git" in p for p in rel_paths)
    assert not any("node_modules" in p for p in rel_paths)


def test_ignores_binary_extension(sample_repo):
    files = collect_repo_files(sample_repo)
    rel_paths = {f.rel_path for f in files}
    assert "logo.png" not in rel_paths


def test_includes_source_and_manifest_files(sample_repo):
    files = collect_repo_files(sample_repo)
    rel_paths = {f.rel_path for f in files}
    assert "README.md" in rel_paths
    assert "main.py" in rel_paths
    assert "requirements.txt" in rel_paths


def test_priority_files_rank_manifests_and_source_first(sample_repo):
    files = collect_repo_files(sample_repo)
    ranked = select_priority_files(files, max_files=4)
    ranked_names = [f.rel_path for f in ranked]
    assert "README.md" in ranked_names
    assert "requirements.txt" in ranked_names
    assert "main.py" in ranked_names


def test_directory_tree_lists_files(sample_repo):
    files = collect_repo_files(sample_repo)
    tree = build_directory_tree(sample_repo, files)
    assert "README.md" in tree
    assert ".git" not in tree


def test_read_priority_file_contents_respects_budget(sample_repo):
    files = collect_repo_files(sample_repo)
    priority = select_priority_files(files)
    contents = read_priority_file_contents(priority, max_total_chars=10, max_file_chars=10)
    total_chars = sum(len(v) for v in contents.values())
    assert total_chars <= 10 + len("\n... [truncated]")  # one file worth, plus truncation marker


def test_extract_dependencies_from_requirements_and_package_json(sample_repo):
    files = collect_repo_files(sample_repo)
    deps = extract_dependencies(files)
    assert "flask" in deps
    assert "requests" in deps
    assert "react" in deps
    assert "jest" in deps


def test_detect_languages(sample_repo):
    files = collect_repo_files(sample_repo)
    langs = detect_languages(files)
    assert "Python" in langs
