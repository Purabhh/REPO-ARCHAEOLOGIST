import subprocess
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Optional, Tuple

from git import Repo

from models import OwnershipRisk, RepoFile


def run_git_blame(file_path: Path, repo_path: Path) -> Optional[str]:
    """
    Run git blame on a file and return the output.
    
    Args:
        file_path: Path to the file (relative to repo root)
        repo_path: Path to the git repository
        
    Returns:
        git blame output as string, or None if blame fails
    """
    try:
        # Skip files that are too large (performance)
        full_path = repo_path / file_path
        if full_path.exists():
            # Count lines
            with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                line_count = sum(1 for _ in f)
            
            if line_count > 5000:
                # Skip large files unless --deep flag is used
                return None
        
        # Run git blame
        result = subprocess.run(
            ["git", "blame", "--line-porcelain", str(file_path)],
            cwd=repo_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore"
        )
        
        if result.returncode == 0:
            return result.stdout
        else:
            return None
            
    except (subprocess.SubprocessError, OSError, UnicodeDecodeError):
        return None


def parse_blame_output(blame_output: str) -> Tuple[Dict[str, int], Optional[datetime]]:
    """
    Parse git blame output to count lines per author.
    
    Args:
        blame_output: Output from git blame --line-porcelain
        
    Returns:
        Tuple of (author_counts, latest_commit_date)
    """
    author_counts = Counter()
    latest_commit_date = None
    
    lines = blame_output.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        
        if line.startswith("author "):
            author = line[7:]  # Remove "author " prefix
            author_counts[author] += 1
            
            # Look for committer-time in the next few lines
            for j in range(i, min(i + 10, len(lines))):
                if lines[j].startswith("committer-time "):
                    try:
                        timestamp = int(lines[j][15:])  # Remove "committer-time " prefix
                        commit_date = datetime.fromtimestamp(timestamp, tz=timezone.utc)
                        if latest_commit_date is None or commit_date > latest_commit_date:
                            latest_commit_date = commit_date
                    except ValueError:
                        pass
                    break
        
        i += 1
    
    return author_counts, latest_commit_date


def calculate_ownership_concentration(author_counts: Dict[str, int]) -> Tuple[Optional[str], float]:
    """
    Calculate primary owner and ownership concentration.
    
    Args:
        author_counts: Dictionary mapping authors to line counts
        
    Returns:
        Tuple of (primary_owner, concentration)
    """
    if not author_counts:
        return None, 0.0
    
    total_lines = sum(author_counts.values())
    if total_lines == 0:
        return None, 0.0
    
    # Find author with most lines
    primary_owner = max(author_counts.items(), key=lambda x: x[1])[0]
    concentration = author_counts[primary_owner] / total_lines
    
    return primary_owner, concentration


def check_author_activity(repo: Repo, author_name: str, days_threshold: int = 90) -> bool:
    """
    Check if an author has committed in the last N days.
    
    Args:
        repo: GitPython Repo object
        author_name: Author name to check
        days_threshold: Number of days to consider "active" (default: 90)
        
    Returns:
        True if author has committed recently, False otherwise
    """
    try:
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days_threshold)
        
        # Search for commits by this author in the last N days
        for commit in repo.iter_commits():
            if commit.committed_datetime < cutoff_date:
                # Commits are sorted newest to oldest, so we can stop early
                break
            
            if commit.author.name == author_name:
                return True
        
        return False
    except Exception:
        # If we can't check, assume inactive
        return False


def analyze_file_ownership(
    repo_path: Path,
    repo_file: RepoFile,
    deep: bool = False
) -> Tuple[Optional[str], float, bool]:
    """
    Analyze ownership of a single file.
    
    Args:
        repo_path: Path to the git repository
        repo_file: RepoFile object to analyze
        deep: Whether to analyze large files (slow)
        
    Returns:
        Tuple of (primary_owner, concentration, owner_still_active)
    """
    # Skip if file is too large and deep mode is not enabled
    full_path = repo_path / repo_file.path
    if full_path.exists() and not deep:
        try:
            with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                line_count = sum(1 for _ in f)
            if line_count > 5000:
                return None, 0.0, False
        except (OSError, UnicodeDecodeError):
            return None, 0.0, False
    
    # Run git blame
    blame_output = run_git_blame(repo_file.path, repo_path)
    if not blame_output:
        return None, 0.0, False
    
    # Parse blame output
    author_counts, latest_commit_date = parse_blame_output(blame_output)
    
    # Calculate ownership concentration
    primary_owner, concentration = calculate_ownership_concentration(author_counts)
    
    # Check if owner is still active
    owner_still_active = False
    if primary_owner:
        try:
            repo = Repo(repo_path)
            owner_still_active = check_author_activity(repo, primary_owner)
        except Exception:
            # If we can't check activity, assume inactive
            owner_still_active = False
    
    return primary_owner, concentration, owner_still_active


def analyze_ownership(
    repo_path: Path,
    repo_files: list[RepoFile],
    deep: bool = False
) -> list[RepoFile]:
    """
    Analyze ownership for a list of RepoFile objects.
    
    Args:
        repo_path: Path to the git repository
        repo_files: List of RepoFile objects
        deep: Whether to analyze large files (slow)
        
    Returns:
        Updated list of RepoFile objects with ownership info populated
    """
    for repo_file in repo_files:
        primary_owner, concentration, owner_still_active = analyze_file_ownership(
            repo_path, repo_file, deep
        )
        repo_file.primary_owner = primary_owner
        repo_file.owner_concentration = concentration
    
    return repo_files


def identify_ownership_risks(
    repo_path: Path,
    repo_files: list[RepoFile],
    concentration_threshold: float = 0.9,
    days_threshold: int = 90
) -> list[OwnershipRisk]:
    """
    Identify files with ownership concentration risks.
    
    Args:
        repo_path: Path to the git repository
        repo_files: List of RepoFile objects
        concentration_threshold: Minimum concentration to flag (default: 0.9)
        days_threshold: Days to consider "active" (default: 90)
        
    Returns:
        List of OwnershipRisk objects
    """
    risks = []
    repo = Repo(repo_path)
    
    for repo_file in repo_files:
        if (repo_file.primary_owner and 
            repo_file.owner_concentration >= concentration_threshold):
            
            # Check if owner is still active
            owner_still_active = check_author_activity(
                repo, repo_file.primary_owner, days_threshold
            )
            
            risks.append(OwnershipRisk(
                path=repo_file.path,
                primary_owner=repo_file.primary_owner,
                owner_concentration=repo_file.owner_concentration,
                owner_still_active=owner_still_active,
                decay_score=0,  # Will be calculated by scorer
                explanation=f"{repo_file.primary_owner} authored {int(repo_file.owner_concentration*100)}% of this file. {'Owner has not committed in 90+ days.' if not owner_still_active else 'Owner is still active.'}"
            ))
    
    return risks