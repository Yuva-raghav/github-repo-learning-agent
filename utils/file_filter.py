"""Deterministic (non-LLM) repository scanning: filtering, prioritizing,
reading, and dependency extraction. Keeping this logic in plain Python is
what keeps token usage low -- the LLM only ever sees a small, curated slice
of the repo.
"""

import json
import os
import re
from dataclasses import dataclass

# Directories we never want to walk into.
IGNORED_DIR_NAMES = {
    ".git", "node_modules", "venv", ".venv", "env", "__pycache__",
    "dist", "build", ".next", ".nuxt", "target", ".idea", ".vscode",
    ".pytest_cache", ".mypy_cache", "coverage", ".tox", "vendor",
    "site-packages", ".terraform", ".gradle", "out", "bin", "obj",
}

# File extensions that are binary/generated/irrelevant to understanding the code.
IGNORED_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".bmp", ".webp",
    ".mp4", ".mp3", ".wav", ".avi", ".mov",
    ".zip", ".tar", ".gz", ".rar", ".7z",
    ".pdf", ".woff", ".woff2", ".ttf", ".eot",
    ".pyc", ".pyo", ".class", ".o", ".so", ".dll", ".exe", ".bin",
    ".lock", ".log", ".map",
    ".min.js", ".min.css",
}

# Files that are almost always worth reading first, regardless of language.
PRIORITY_FILENAMES = {
    "readme.md", "readme.rst", "readme.txt", "readme",
    "requirements.txt", "pyproject.toml", "setup.py", "pipfile",
    "package.json", "pom.xml", "build.gradle", "build.gradle.kts",
    "dockerfile", "docker-compose.yml", "docker-compose.yaml",
    ".env.example", "makefile", "cargo.toml", "go.mod",
    "main.py", "app.py", "index.js", "index.ts", "server.js",
    "main.go", "main.rs",
}

MAX_FILE_BYTES = 300_000  # skip individual files larger than this (deterministic guard)


@dataclass
class RepoFile:
    rel_path: str
    abs_path: str
    size: int
    ext: str


def collect_repo_files(root: str) -> list:
    """Walk the repo, skipping ignored dirs/files, and return RepoFile entries."""
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORED_DIR_NAMES and not d.startswith(".")]
        for name in filenames:
            ext = os.path.splitext(name)[1].lower()
            if ext in IGNORED_EXTENSIONS:
                continue
            if name.lower().endswith((".min.js", ".min.css")):
                continue
            abs_path = os.path.join(dirpath, name)
            try:
                size = os.path.getsize(abs_path)
            except OSError:
                continue
            if size > MAX_FILE_BYTES:
                continue
            rel_path = os.path.relpath(abs_path, root).replace("\\", "/")
            files.append(RepoFile(rel_path=rel_path, abs_path=abs_path, size=size, ext=ext))
    return files


def build_directory_tree(root: str, files: list, max_entries: int = 150) -> str:
    """Build a simple indented directory tree string from the filtered file list."""
    paths = sorted(f.rel_path for f in files)
    if len(paths) > max_entries:
        shown = paths[:max_entries]
        suffix = f"\n... and {len(paths) - max_entries} more files"
    else:
        shown = paths
        suffix = ""
    lines = []
    for p in shown:
        depth = p.count("/")
        name = p.split("/")[-1]
        lines.append("  " * depth + name)
    return "\n".join(lines) + suffix


# Files worth listing in the tree but not worth spending token budget reading.
LOW_VALUE_FILENAMES = {
    "license", "license.txt", "license.md", ".gitignore", ".gitattributes",
    ".editorconfig", "changelog.md", "code_of_conduct.md", "contributing.md",
}

SOURCE_EXTENSIONS = {
    ".py", ".js", ".ts", ".go", ".java", ".rb", ".rs", ".jsx", ".tsx",
    ".c", ".cpp", ".h", ".cs", ".kt", ".swift", ".php",
}


def _priority_score(f: RepoFile) -> int:
    name = f.rel_path.split("/")[-1].lower()
    depth = f.rel_path.count("/")
    score = 0
    if name in PRIORITY_FILENAMES:
        score += 100
    if name in LOW_VALUE_FILENAMES:
        score -= 50
    if f.ext == ".ipynb":
        score -= 30
    if depth == 0:
        score += 5
    elif depth == 1:
        score += 3
    # Prefer common source extensions over misc config/text files.
    if f.ext in SOURCE_EXTENSIONS:
        score += 5
    return score - depth


def select_priority_files(files: list, max_files: int = 15) -> list:
    """Pick the most important files to actually read, most important first."""
    ranked = sorted(files, key=_priority_score, reverse=True)
    return ranked[:max_files]


def read_file_safe(abs_path: str, max_chars: int = 3000) -> str:
    """Read a text file, truncating long files so we never blow the token budget."""
    try:
        with open(abs_path, "r", encoding="utf-8", errors="ignore") as fh:
            content = fh.read(max_chars + 1)
    except OSError:
        return ""
    if len(content) > max_chars:
        return content[:max_chars] + "\n... [truncated]"
    return content


def read_priority_file_contents(files: list, max_total_chars: int = 12000, max_file_chars: int = 3000) -> dict:
    """Read the given priority files, stopping once the total budget is used."""
    contents = {}
    used = 0
    for f in files:
        if used >= max_total_chars:
            break
        remaining = max_total_chars - used
        text = read_file_safe(f.abs_path, max_chars=min(max_file_chars, remaining))
        if text.strip():
            contents[f.rel_path] = text
            used += len(text)
    return contents


def detect_languages(files: list) -> list:
    """Very rough language/tech detection purely from file extensions (no LLM)."""
    ext_to_lang = {
        ".py": "Python", ".js": "JavaScript", ".ts": "TypeScript",
        ".jsx": "React (JSX)", ".tsx": "React (TSX)", ".go": "Go",
        ".java": "Java", ".rb": "Ruby", ".rs": "Rust", ".php": "PHP",
        ".cs": "C#", ".cpp": "C++", ".c": "C", ".kt": "Kotlin",
        ".swift": "Swift", ".html": "HTML", ".css": "CSS",
    }
    counts = {}
    for f in files:
        lang = ext_to_lang.get(f.ext)
        if lang:
            counts[lang] = counts.get(lang, 0) + 1
    return [lang for lang, _ in sorted(counts.items(), key=lambda kv: kv[1], reverse=True)]


def extract_dependencies(files: list) -> list:
    """Deterministically parse common dependency manifests instead of asking the LLM."""
    deps = []
    by_name = {f.rel_path.split("/")[-1].lower(): f for f in files if f.rel_path.count("/") <= 1}

    if "requirements.txt" in by_name:
        text = read_file_safe(by_name["requirements.txt"].abs_path, max_chars=5000)
        for line in text.splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                pkg = re.split(r"[<>=!~\[]", line)[0].strip()
                if pkg:
                    deps.append(pkg)

    if "package.json" in by_name:
        text = read_file_safe(by_name["package.json"].abs_path, max_chars=8000)
        try:
            data = json.loads(text)
            for section in ("dependencies", "devDependencies"):
                deps.extend(sorted(data.get(section, {}).keys()))
        except (json.JSONDecodeError, ValueError):
            pass

    if "pyproject.toml" in by_name:
        text = read_file_safe(by_name["pyproject.toml"].abs_path, max_chars=5000)
        for match in re.finditer(r'^\s*"?([A-Za-z0-9_.-]+)"?\s*=\s*"[^"]*"', text, re.MULTILINE):
            name = match.group(1)
            if name.lower() not in {"python", "name", "version", "description", "readme", "license"}:
                deps.append(name)

    if "go.mod" in by_name:
        text = read_file_safe(by_name["go.mod"].abs_path, max_chars=5000)
        for match in re.finditer(r"^\s*([\w./-]+)\s+v[\d.]+", text, re.MULTILINE):
            deps.append(match.group(1))

    # De-duplicate while preserving order.
    seen = set()
    unique_deps = []
    for d in deps:
        if d not in seen:
            seen.add(d)
            unique_deps.append(d)
    return unique_deps[:60]
