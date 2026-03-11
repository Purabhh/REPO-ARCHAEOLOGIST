from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass
class RepoFile:
    path: Path
    language: str  # "python", "javascript", "typescript", "unknown"
    last_modified: datetime
    size_bytes: int
    git_age_days: int  # days since last commit touching this file
    reference_count: int  # how many other files import/reference this file
    primary_owner: str | None  # git blame dominant contributor
    owner_concentration: float  # 0.0-1.0, 1.0 = one person wrote everything


@dataclass
class DeadSymbol:
    file_path: Path
    symbol_name: str
    symbol_type: str  # "function", "class", "method"
    last_modified: datetime
    reference_count: int  # times this symbol is called elsewhere in repo
    decay_score: int  # 0-100
    line_number: int = 0
    explanation: str = ""


@dataclass
class UnusedDependency:
    name: str
    declared_in: str  # "requirements.txt", "package.json", etc.
    version: str | None
    decay_score: int
    explanation: str = ""


@dataclass
class StaleFile:
    path: Path
    language: str
    git_age_days: int
    last_modified: datetime
    reference_count: int
    size_bytes: int
    decay_score: int
    explanation: str = ""


@dataclass
class AbandonedBranch:
    name: str
    is_remote: bool
    last_commit_date: datetime
    age_days: int
    commit_count: int
    is_merged: bool
    decay_score: int
    explanation: str = ""


@dataclass
class OwnershipRisk:
    path: Path  # file or directory
    primary_owner: str
    owner_concentration: float  # % of commits from one person
    owner_still_active: bool  # has committed in last 90 days
    decay_score: int
    explanation: str = ""


@dataclass
class ArchaeologyReport:
    repo_path: Path
    scan_date: datetime
    language: str
    dead_symbols: list[DeadSymbol]
    stale_files: list[StaleFile]
    unused_dependencies: list[UnusedDependency]
    abandoned_branches: list[AbandonedBranch]
    ownership_risks: list[OwnershipRisk]
    overall_decay_score: int  # 0-100, repo-level health
    scan_duration_seconds: float