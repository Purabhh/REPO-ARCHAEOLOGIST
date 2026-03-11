from datetime import datetime, timezone
from typing import List, Optional

from git import Repo
from git.exc import GitCommandError

from models import AbandonedBranch


def get_abandoned_branches(
    repo_path: str,
    threshold_days: int = 90,
    include_remote: bool = True,
    main_branch: str = "main"
) -> List[AbandonedBranch]:
    """
    Find local and remote branches that appear abandoned.
    
    Args:
        repo_path: Path to the git repository
        threshold_days: Days threshold for stale branches (default: 90)
        include_remote: Whether to include remote branches (default: True)
        main_branch: Name of the main branch (default: "main")
        
    Returns:
        List of AbandonedBranch objects
    """
    repo = Repo(repo_path)
    abandoned_branches = []
    now = datetime.now(timezone.utc)
    
    # Try "master" if "main" doesn't exist
    try:
        repo.branches[main_branch]
    except (IndexError, KeyError):
        main_branch = "master"
    
    # Get all branches
    branches = []
    
    # Local branches
    for branch in repo.branches:
        branches.append((branch.name, False, branch))
    
    # Remote branches
    if include_remote:
        for remote in repo.remotes:
            for ref in remote.refs:
                # Skip HEAD references
                if ref.name.endswith("/HEAD"):
                    continue
                # Extract branch name (remove "origin/" prefix)
                branch_name = ref.name.split("/", 1)[-1]
                branches.append((branch_name, True, ref))
    
    for branch_name, is_remote, branch_ref in branches:
        try:
            # Skip main/master branch
            if branch_name in [main_branch, "master", "main"]:
                continue
            
            # Get last commit date
            commit = branch_ref.commit
            last_commit_date = commit.committed_datetime
            
            # Calculate age in days
            age_days = (now - last_commit_date).days
            
            # Check if merged into main using git merge-base --is-ancestor
            is_merged = False
            try:
                result = __import__('subprocess').run(
                    ['git', 'merge-base', '--is-ancestor', commit.hexsha, main_branch],
                    cwd=repo_path, capture_output=True
                )
                is_merged = result.returncode == 0
            except Exception:
                pass
            
            # Check if abandoned
            if age_days > threshold_days and not is_merged:
                # Get commit count (approximate)
                commit_count = 0
                try:
                    # Count commits unique to this branch
                    if not is_remote:
                        # For local branches, we can use git rev-list
                        commit_count = len(list(repo.iter_commits(f"{main_branch}..{branch_name}")))
                except GitCommandError:
                    # If we can't count, use 1 as default
                    commit_count = 1
                
                abandoned_branches.append(AbandonedBranch(
                    name=branch_name,
                    is_remote=is_remote,
                    last_commit_date=last_commit_date,
                    age_days=age_days,
                    commit_count=commit_count,
                    is_merged=is_merged,
                    decay_score=0,  # Will be calculated by scorer
                    explanation=f"Last commit {age_days} days ago. {'Not merged into main.' if not is_merged else 'Already merged.'}"
                ))
                
        except Exception as e:
            # Skip branches we can't analyze
            print(f"Warning: Could not analyze branch {branch_name}: {e}")
            continue
    
    return abandoned_branches


def analyze_branches(
    repo_path: str,
    threshold_days: int = 90,
    include_remote: bool = True
) -> List[AbandonedBranch]:
    """
    Convenience function to analyze branches.
    
    Args:
        repo_path: Path to the git repository
        threshold_days: Days threshold for stale branches
        include_remote: Whether to include remote branches
        
    Returns:
        List of AbandonedBranch objects
    """
    return get_abandoned_branches(
        repo_path=repo_path,
        threshold_days=threshold_days,
        include_remote=include_remote
    )