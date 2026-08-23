"""Agent 1: Repository Reader.

Clones the repo, uses deterministic Python to filter/prioritize files
(no LLM involved in that step), then makes exactly ONE LLM call with
structured output to produce a RepositoryAnalysis.
"""

from graph.state import RepositoryAnalysis
from utils.file_filter import (
    build_directory_tree,
    collect_repo_files,
    detect_languages,
    extract_dependencies,
    read_priority_file_contents,
    select_priority_files,
)
from utils.github import clone_repository
from utils.llm import get_llm

MAX_TOTAL_CONTENT_CHARS = 12000
MAX_FILE_CHARS = 3000
MAX_PRIORITY_FILES = 15


def _build_analysis_prompt(repo_url: str, tree: str, file_contents: dict, dependencies: list, languages: list) -> str:
    files_section = "\n\n".join(
        f"--- {path} ---\n{content}" for path, content in file_contents.items()
    )
    deps_section = ", ".join(dependencies) if dependencies else "(none detected automatically)"
    langs_section = ", ".join(languages) if languages else "(unclear from file extensions)"

    return f"""You are analyzing a GitHub repository to help a beginner understand it.

Repository URL: {repo_url}

Detected languages/extensions: {langs_section}
Detected dependencies (parsed from manifest files): {deps_section}

Directory structure (filtered, irrelevant files removed):
{tree}

Contents of the most important files (may be truncated):
{files_section}

Based ONLY on the information above, produce a structured analysis of this repository.
Do not invent files, functions, or behavior that isn't evidenced above.
If setup instructions aren't clearly present, say so honestly rather than guessing.
Keep the `dependencies` field consistent with the detected dependencies listed above,
adding others only if clearly visible in the file contents shown.
"""


def analyze_repository(repo_url: str) -> dict:
    """Clone, filter, and analyze a GitHub repository. Returns a dict matching RepositoryAnalysis."""
    with clone_repository(repo_url) as repo_path:
        files = collect_repo_files(repo_path)
        if not files:
            raise ValueError("This repository appears to be empty or contains no readable text files.")

        tree = build_directory_tree(repo_path, files)
        priority_files = select_priority_files(files, max_files=MAX_PRIORITY_FILES)
        file_contents = read_priority_file_contents(
            priority_files, max_total_chars=MAX_TOTAL_CONTENT_CHARS, max_file_chars=MAX_FILE_CHARS
        )
        if not file_contents:
            raise ValueError("Could not find any readable source or documentation files in this repository.")

        dependencies = extract_dependencies(files)
        languages = detect_languages(files)

        llm = get_llm(temperature=0.1)
        structured_llm = llm.with_structured_output(RepositoryAnalysis)
        prompt = _build_analysis_prompt(repo_url, tree, file_contents, dependencies, languages)

        try:
            analysis = structured_llm.invoke(prompt)
        except Exception as exc:  # LLM/API failure
            raise RuntimeError(f"Failed to analyze repository with the LLM: {exc}") from exc

        analysis_dict = analysis.model_dump()
        # Keep the deterministic directory tree and parsed dependencies as ground truth.
        analysis_dict["directory_tree"] = tree
        if dependencies:
            analysis_dict["dependencies"] = dependencies
        return analysis_dict
