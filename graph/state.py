"""Shared LangGraph state and the Pydantic schemas used for structured
LLM outputs. Agent 1 fills `analysis` once; Agents 2 and 3 only ever read
it back out of the state -- they never re-touch the repository."""

from typing import List, Literal, Optional, TypedDict

from pydantic import BaseModel, Field


class ImportantFile(BaseModel):
    path: str = Field(description="Relative path of the file in the repo")
    purpose: str = Field(description="One or two sentences on what this file does and why it matters")


class RepositoryAnalysis(BaseModel):
    project_name: str = Field(description="The project's name")
    project_purpose: str = Field(description="What the project does and why it exists, in plain language")
    technologies: List[str] = Field(description="Languages, frameworks, and major libraries used")
    important_files: List[ImportantFile] = Field(description="The most important files and what each does")
    components: str = Field(description="The main components/modules and how they interact with each other")
    dependencies: List[str] = Field(default_factory=list, description="Key third-party dependencies")
    workflow: str = Field(description="How the application works end to end, in simple language")
    setup_instructions: str = Field(description="How to install and run the project, based only on what's in the repo")
    code_explanations: str = Field(description="Plain-language notes on the most important functions/classes/modules")


class QuizQuestion(BaseModel):
    topic: str = Field(description="Short topic tag, e.g. 'project structure', 'dependencies', 'workflow'")
    difficulty: Literal["easy", "medium", "hard"]
    question: str
    correct_answer: str = Field(description="The correct answer, stated concisely")
    explanation: str = Field(description="Why this answer is correct, for use as feedback")


class QuizQuestionList(BaseModel):
    questions: List[QuizQuestion]


class QuizAnswerEval(BaseModel):
    is_correct: bool
    feedback: str = Field(description="One or two sentences explaining why the answer was correct or incorrect")


class GraphState(TypedDict, total=False):
    repo_url: str
    action: Literal["analyze", "summarize", "generate_quiz"]
    analysis: Optional[dict]
    summary: Optional[str]
    quiz_config: Optional[dict]
    quiz_questions: Optional[List[dict]]
    error: Optional[str]
