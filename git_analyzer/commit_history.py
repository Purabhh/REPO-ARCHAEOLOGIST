import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional

from git import Repo


def get_last_modified_dates(repo_path: Path, file_paths: list[Path]) -> Dict[Path, datetime]:
    """
    Get the date of the last git commit that touched each file.
    
    Args:
        repo_path: Path to the git repository
        file_paths: List of file paths relative to repo root
        
    Returns:
        Dictionary mapping file paths to last modified datetime
    """
    repo = Repo(repo_path)
    results = {}
    
    for file_path in file_paths:
        try:
            # Use git log to get the last commit date for this file
            commits = list(repo.iter_commits(paths=str(file_path), max_count=1))
            if commits:
                # gitpython returns commit date as datetime with timezone
                commit_date = commits[0].committed_datetime
                results[file_path] = commit_date
            else:
                # File has no git history, use file mtime as fallback
                full_path = repo_path / file_path
                if full_path.exists():
                    mtime = datetime.fromtimestamp(full_path.stat().st_mtime, tz=timezone.utc)
                    results[file_path] = mtime
                else:
                    # File doesn't exist (shouldn't happen)
                    results[file_path] = datetime.now(timezone.utc)
        except Exception as e:
            # If anything goes wrong, use current time
            print(f"Warning: Could not get commit history for {file_path}: {e}")
            results[file_path] = datetime.now(timezone.utc)
    
    return results


def calculate_git_age_days(last_modified: datetime) -> int:
    """
    Calculate days since last modification.
    
    Args:
        last_modified: Datetime of last modification
        
    Returns:
        Number of days since last modification
    """
    now = datetime.now(timezone.utc)
    delta = now - last_modified
    return delta.days


def analyze_commit_history(repo_path: Path, repo_files: list) -> list:
    """
    Analyze commit history for a list of RepoFile objects.
    
    Args:
        repo_path: Path to the git repository
        repo_files: List of RepoFile objects
        
    Returns:
        Updated list of RepoFile objects with git_age_days populated
    """
    file_paths = [file.path for file in repo_files]
    last_modified_dates = get_last_modified_dates(repo_path, file_paths)
    
    for repo_file in repo_files:
        if repo_file.path in last_modified_dates:
            last_modified = last_modified_dates[repo_file.path]
            repo_file.last_modified = last_modified
            repo_file.git_age_days = calculate_git_age_days(last_modified)
    
    return repo_files