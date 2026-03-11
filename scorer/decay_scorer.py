from datetime import datetime, timezone
from typing import List

from models import (
    AbandonedBranch,
    ArchaeologyReport,
    DeadSymbol,
    OwnershipRisk,
    StaleFile,
    UnusedDependency,
)


def calculate_stale_file_score(stale_file: StaleFile) -> int:
    """
    Calculate decay score for a stale file.
    
    Scoring logic:
    - git_age_days > 365: +30
    - git_age_days > 180: +15
    - reference_count == 0: +35
    - reference_count <= 2: +15
    - file_size < 200 bytes: +5
    
    Returns:
        Score clamped to 0-100
    """
    score = 0
    
    # Age-based scoring
    if stale_file.git_age_days > 365:
        score += 30
    elif stale_file.git_age_days > 180:
        score += 15
    
    # Reference-based scoring
    if stale_file.reference_count == 0:
        score += 35
    elif stale_file.reference_count <= 2:
        score += 15
    
    # Size-based scoring
    if stale_file.size_bytes < 200:
        score += 5
    
    return min(max(score, 0), 100)


def calculate_dead_symbol_score(dead_symbol: DeadSymbol) -> int:
    """
    Calculate decay score for a dead symbol.
    
    Scoring logic:
    - reference_count == 0: +35
    - Age-based scoring (based on file's last modified date)
    
    Returns:
        Score clamped to 0-100
    """
    score = 0
    
    # Reference-based scoring
    if dead_symbol.reference_count == 0:
        score += 35
    
    # Age-based scoring
    now = datetime.now(timezone.utc)
    age_days = (now - dead_symbol.last_modified).days
    
    if age_days > 365:
        score += 30
    elif age_days > 180:
        score += 15
    
    return min(max(score, 0), 100)


def calculate_unused_dependency_score(dependency: UnusedDependency) -> int:
    """
    Calculate decay score for an unused dependency.
    
    Scoring logic:
    - Base score: +35 (for being unused)
    - Additional factors could be added based on version age, etc.
    
    Returns:
        Score clamped to 0-100
    """
    score = 35  # Base score for being unused
    
    # TODO: Add version age scoring in future versions
    
    return min(max(score, 0), 100)


def calculate_abandoned_branch_score(branch: AbandonedBranch) -> int:
    """
    Calculate decay score for an abandoned branch.
    
    Scoring logic:
    - age_days > 365: +30
    - age_days > 180: +15
    - is_merged == False: +15
    
    Returns:
        Score clamped to 0-100
    """
    score = 0
    
    # Age-based scoring
    if branch.age_days > 365:
        score += 30
    elif branch.age_days > 180:
        score += 15
    
    # Merge status scoring
    if not branch.is_merged:
        score += 15
    
    return min(max(score, 0), 100)


def calculate_ownership_risk_score(risk: OwnershipRisk) -> int:
    """
    Calculate decay score for an ownership risk.
    
    Scoring logic:
    - Base score: 40 (file has a single dominant owner)
    - owner_concentration > 0.9: +10
    - owner_still_active == False: +20 (owner gone is serious)
    
    Returns:
        Score clamped to 0-100
    """
    # BUG 3: Start with base score of 40 so ownership risks appear in output
    score = 40  # base: file has a single dominant owner
    
    # Concentration-based scoring
    if risk.owner_concentration > 0.9:
        score += 10
    
    # Activity-based scoring
    if not risk.owner_still_active:
        score += 20  # owner gone is serious
    
    return min(max(score, 0), 100)


def score_stale_files(stale_files: List[StaleFile]) -> List[StaleFile]:
    """Calculate scores for all stale files."""
    for file in stale_files:
        file.decay_score = calculate_stale_file_score(file)
    return stale_files


def score_dead_symbols(dead_symbols: List[DeadSymbol]) -> List[DeadSymbol]:
    """Calculate scores for all dead symbols."""
    for symbol in dead_symbols:
        symbol.decay_score = calculate_dead_symbol_score(symbol)
    return dead_symbols


def score_unused_dependencies(dependencies: List[UnusedDependency]) -> List[UnusedDependency]:
    """Calculate scores for all unused dependencies."""
    for dep in dependencies:
        dep.decay_score = calculate_unused_dependency_score(dep)
    return dependencies


def score_abandoned_branches(branches: List[AbandonedBranch]) -> List[AbandonedBranch]:
    """Calculate scores for all abandoned branches."""
    for branch in branches:
        branch.decay_score = calculate_abandoned_branch_score(branch)
    return branches


def score_ownership_risks(risks: List[OwnershipRisk]) -> List[OwnershipRisk]:
    """Calculate scores for all ownership risks."""
    for risk in risks:
        risk.decay_score = calculate_ownership_risk_score(risk)
    return risks


def calculate_overall_decay_score(report: ArchaeologyReport) -> int:
    """
    Calculate overall decay score for the repository.
    
    Returns:
        Weighted average of top 20 findings, clamped to 0-100
    """
    # Collect all scores
    all_scores = []
    
    # Add scores from each category
    for stale_file in report.stale_files:
        all_scores.append(stale_file.decay_score)
    
    for dead_symbol in report.dead_symbols:
        all_scores.append(dead_symbol.decay_score)
    
    for dependency in report.unused_dependencies:
        all_scores.append(dependency.decay_score)
    
    for branch in report.abandoned_branches:
        all_scores.append(branch.decay_score)
    
    for risk in report.ownership_risks:
        all_scores.append(risk.decay_score)
    
    if not all_scores:
        return 0
    
    # Sort scores descending and take top 20
    all_scores.sort(reverse=True)
    top_scores = all_scores[:20]
    
    # Calculate weighted average (more weight to higher scores)
    if not top_scores:
        return 0
    
    # Simple average for MVP
    overall_score = sum(top_scores) / len(top_scores)
    
    return min(max(int(overall_score), 0), 100)


def apply_decay_scores(report: ArchaeologyReport) -> ArchaeologyReport:
    """
    Apply decay scores to all findings in the report.
    
    Args:
        report: ArchaeologyReport without scores
        
    Returns:
        Updated ArchaeologyReport with scores
    """
    # Score each category
    report.stale_files = score_stale_files(report.stale_files)
    report.dead_symbols = score_dead_symbols(report.dead_symbols)
    report.unused_dependencies = score_unused_dependencies(report.unused_dependencies)
    report.abandoned_branches = score_abandoned_branches(report.abandoned_branches)
    report.ownership_risks = score_ownership_risks(report.ownership_risks)
    
    # Calculate overall score
    report.overall_decay_score = calculate_overall_decay_score(report)
    
    return report


def get_risk_label(score: int) -> str:
    """
    Get risk label for a score.
    
    Args:
        score: Decay score (0-100)
        
    Returns:
        Risk label: "Low Risk", "Medium Risk", or "High Archaeological Interest"
    """
    if score < 40:
        return "Low Risk"
    elif score < 70:
        return "Medium Risk"
    else:
        return "High Archaeological Interest"