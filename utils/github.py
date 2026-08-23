"""Helpers for validating and cloning GitHub repositories."""

import os
import re
import shutil
import subprocess
import tempfile
from contextlib import contextmanager

GITHUB_URL_PATTERN = re.compile(
    r"^https?://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(\.git)?/?$"
)


def validate_github_url(url: str) -> bool:
    """Return True if the given string looks like a valid GitHub repo URL."""
    if not url or not isinstance(url, str):
        return False
    return bool(GITHUB_URL_PATTERN.match(url.strip()))


@contextmanager
def clone_repository(repo_url: str, timeout_seconds: int = 60):
    """Shallow-clone a GitHub repo into a temp dir and clean it up afterwards.

    Yields the path to the cloned repo. Raises RuntimeError with a
    user-friendly message on any failure (bad URL, missing repo, private
    repo, network error, timeout).
    """
    if not validate_github_url(repo_url):
        raise ValueError(
            "That doesn't look like a valid GitHub repository URL. "
            "Expected something like https://github.com/owner/repo"
        )

    dest_dir = tempfile.mkdtemp(prefix="github_learning_agent_")
    try:
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        result = subprocess.run(
            ["git", "clone", "--depth", "1", repo_url.strip(), dest_dir],
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            env=env,
        )
        if result.returncode != 0:
            stderr = (result.stderr or "").lower()
            if "not found" in stderr or "repository not found" in stderr:
                raise RuntimeError(
                    "Repository not found. Check the URL, or if it's private "
                    "make sure you have git credentials configured for GitHub."
                )
            if "could not resolve host" in stderr or "network" in stderr:
                raise RuntimeError(
                    "Network error while trying to reach GitHub. Check your internet connection."
                )
            if "authentication" in stderr or "permission denied" in stderr:
                raise RuntimeError(
                    "Access denied. This may be a private repository you don't have access to."
                )
            raise RuntimeError(f"Failed to clone repository: {result.stderr.strip()[:300]}")

        yield dest_dir
    except subprocess.TimeoutExpired:
        raise RuntimeError("Cloning the repository timed out. It may be too large or unreachable.")
    finally:
        shutil.rmtree(dest_dir, ignore_errors=True)
