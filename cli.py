#!/usr/bin/env python3
"""CLI entry point for repo-archaeologist."""

import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import click

from config import load_config
from git_analyzer.branches import analyze_branches
from git_analyzer.commit_history import analyze_commit_history
from git_analyzer.blame import analyze_ownership, identify_ownership_risks
from dependency_analyzer.python_deps import find_unused_python_dependencies
from dependency_analyzer.js_deps import find_unused_js_dependencies
from scanner.file_walker import walk_repo
from symbol_analyzer.python_parser import find_dead_python_symbols
from symbol_analyzer.js_parser import find_dead_js_symbols
from scorer.decay_scorer import apply_decay_scores
from reporter.terminal import print_terminal_report
from reporter.markdown import generate_markdown_report
from reporter.json_reporter import generate_json_report, write_json_report
from models import (
    RepoFile, DeadSymbol, StaleFile, UnusedDependency,
    AbandonedBranch, OwnershipRisk, ArchaeologyReport
)


@click.group()
@click.version_option(version="0.1.0")
def cli():
    """Repo-archaeologist: Find dead code, stale files, unused dependencies, and abandoned branches."""
    pass


@cli.command()
@click.argument('repo_path', type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option('--language', '-l', default='all', help='Language to analyze: python, javascript, typescript, all')
@click.option('--stale-days', '-s', default=180, help='Days threshold for stale files')
@click.option('--branch-days', '-b', default=90, help='Days threshold for abandoned branches')
@click.option('--min-score', '-m', default=40, help='Minimum decay score to report (0-100)')
@click.option('--no-branches', is_flag=True, help='Skip branch analysis')
@click.option('--no-deps', is_flag=True, help='Skip dependency analysis')
@click.option('--no-symbols', is_flag=True, help='Skip dead symbol analysis')
@click.option('--output', '-o', type=click.Path(path_type=Path), help='Output file path for JSON report')
@click.option('--format', '-f', type=click.Choice(['terminal', 'markdown', 'json']), default='terminal',
              help='Output format')
@click.option('--deep', is_flag=True, default=False, help='Enable blame on large files (slow)')
def scan(repo_path, language, stale_days, branch_days, min_score, no_branches, no_deps, no_symbols, output, format, deep):
    """Scan a repository for decay indicators."""
    start_time = time.time()
    
    # BUG 1: Check if path is a git repository
    try:
        from git import Repo, InvalidGitRepositoryError
        Repo(repo_path)
    except Exception:
        click.echo(f"Error: {repo_path} is not a git repository.", err=True)
        sys.exit(1)
    
    # BUG 2: Fix config overrides - CLI flags should override config
    # BUG 4: Use Click's parameter source detection to correctly handle explicit defaults
    config = load_config(repo_path)
    cfg_stale = config.get('thresholds', {}).get('stale_days', 180)
    cfg_branch = config.get('thresholds', {}).get('branch_days', 90)
    cfg_min_score = config.get('thresholds', {}).get('min_score', 40)
    
    # Check if user explicitly passed the flag vs it defaulting
    ctx = click.get_current_context()
    if ctx.get_parameter_source("stale_days") == click.core.ParameterSource.DEFAULT:
        stale_days = cfg_stale
    if ctx.get_parameter_source("branch_days") == click.core.ParameterSource.DEFAULT:
        branch_days = cfg_branch
    if ctx.get_parameter_source("min_score") == click.core.ParameterSource.DEFAULT:
        min_score = cfg_min_score
    
    click.echo(f"Scanning repository: {repo_path}", err=True)
    click.echo(f"Language focus: {language}", err=True)
    click.echo(f"Stale threshold: {stale_days} days", err=True)
    click.echo(f"Branch threshold: {branch_days} days", err=True)
    click.echo(f"Minimum score: {min_score}", err=True)
    
    # Step 1: Walk repository and collect files
    click.echo("\n1. Walking repository...", err=True)
    repo_files = walk_repo(repo_path, language)
    click.echo(f"   Found {len(repo_files)} files", err=True)
    
    # Step 2: Analyze commit history for staleness
    click.echo("\n2. Analyzing commit history...", err=True)
    repo_files = analyze_commit_history(repo_path, repo_files)
    
    # Convert RepoFile objects to StaleFile objects for files older than stale_days
    stale_files = [
        StaleFile(
            path=rf.path,
            language=rf.language,
            git_age_days=rf.git_age_days,
            last_modified=rf.last_modified,
            reference_count=rf.reference_count,
            size_bytes=rf.size_bytes,
            decay_score=0,
            explanation=f"Not touched in {rf.git_age_days} days. {rf.reference_count} files reference it."
        ) for rf in repo_files if rf.git_age_days >= stale_days
    ]
    click.echo(f"   Found {len(stale_files)} stale files (>={stale_days} days)", err=True)
    
    # Step 3: Analyze dead symbols
    dead_symbols = []
    if not no_symbols:
        click.echo("\n3. Analyzing dead symbols...", err=True)
        python_files = [rf for rf in repo_files if rf.language == 'python']
        js_files = [rf for rf in repo_files if rf.language in ['javascript', 'typescript']]
        
        if python_files:
            click.echo(f"   Analyzing {len(python_files)} Python files...", err=True)
            python_dead = find_dead_python_symbols(repo_path, python_files)
            dead_symbols.extend(python_dead)
            click.echo(f"   Found {len(python_dead)} dead Python symbols", err=True)
        
        if js_files:
            click.echo(f"   Analyzing {len(js_files)} JavaScript/TypeScript files...", err=True)
            js_dead = find_dead_js_symbols(repo_path, js_files)
            dead_symbols.extend(js_dead)
            click.echo(f"   Found {len(js_dead)} dead JS/TS symbols", err=True)
    
    # Step 4: Analyze unused dependencies
    unused_dependencies = []
    if not no_deps:
        click.echo("\n4. Analyzing unused dependencies...", err=True)
        python_files = [rf.path for rf in repo_files if rf.language == 'python']
        js_files = [rf.path for rf in repo_files if rf.language in ['javascript', 'typescript']]
        
        if python_files:
            click.echo(f"   Analyzing Python dependencies...", err=True)
            python_deps = find_unused_python_dependencies(repo_path, python_files)
            unused_dependencies.extend(python_deps)
            click.echo(f"   Found {len(python_deps)} unused Python dependencies", err=True)
        
        if js_files:
            click.echo(f"   Analyzing JavaScript/TypeScript dependencies...", err=True)
            js_deps = find_unused_js_dependencies(repo_path, js_files)
            unused_dependencies.extend(js_deps)
            click.echo(f"   Found {len(js_deps)} unused JS/TS dependencies", err=True)
    
    # Step 5: Analyze abandoned branches
    abandoned_branches = []
    if not no_branches:
        click.echo("\n5. Analyzing abandoned branches...", err=True)
        abandoned_branches = analyze_branches(
            str(repo_path),
            threshold_days=branch_days,
            include_remote=True
        )
        click.echo(f"   Found {len(abandoned_branches)} abandoned branches (>={branch_days} days)", err=True)
    
    # Step 6: Analyze ownership risks
    click.echo("\n6. Analyzing ownership risks...", err=True)
    # BUG 5: First analyze ownership to populate primary_owner and owner_concentration
    # BUG 1: Pass deep flag to analyze_ownership
    repo_files = analyze_ownership(repo_path, repo_files, deep=deep)
    ownership_risks = identify_ownership_risks(repo_path, repo_files)
    click.echo(f"   Found {len(ownership_risks)} ownership risks", err=True)
    
    # Step 7: Calculate decay scores
    click.echo("\n7. Calculating decay scores...", err=True)
    # Create a temporary report to apply scores
    temp_report = ArchaeologyReport(
        repo_path=repo_path,
        scan_date=datetime.now(timezone.utc),
        language=language,
        dead_symbols=dead_symbols,
        stale_files=stale_files,
        unused_dependencies=unused_dependencies,
        abandoned_branches=abandoned_branches,
        ownership_risks=ownership_risks,
        overall_decay_score=0,
        scan_duration_seconds=0
    )
    
    # Apply decay scores
    temp_report = apply_decay_scores(temp_report)
    
    # BUG 6: Use the overall_decay_score calculated by apply_decay_scores
    # and update scan_duration_seconds
    scan_duration = time.time() - start_time
    temp_report.scan_duration_seconds = scan_duration
    
    # Generate output - progress messages to stderr
    click.echo(f"\n{'='*60}", err=True)
    click.echo(f"Scan completed in {scan_duration:.2f} seconds", err=True)
    click.echo(f"Overall decay score: {temp_report.overall_decay_score}/100", err=True)
    click.echo(f"{'='*60}\n", err=True)
    
    if format == 'terminal':
        print_terminal_report(temp_report, min_score)
    elif format == 'markdown':
        # BUG 2: Use --output flag for markdown reports
        md = generate_markdown_report(temp_report, min_score)
        if output:
            Path(output).write_text(md, encoding="utf-8")
            click.echo(f"Report written to {output}", err=True)
        else:
            click.echo(md)
    elif format == 'json':
        # JSON output should always be unfiltered (min_score=0)
        # The filter belongs in the display layer only
        json_output = generate_json_report(temp_report, 0)
        if output:
            write_json_report(temp_report, output, 0)
            click.echo(f"JSON report written to {output}", err=True)
        else:
            click.echo(json_output)
    
    # Exit with non-zero code if high decay found
    if temp_report.overall_decay_score >= 70:
        click.echo("\n⚠️  Warning: High decay score detected!", err=True)
        sys.exit(1)


@cli.command()
@click.argument('repo_path', type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option('--branch-days', '-b', default=90, help='Days threshold for abandoned branches')
@click.option('--local-only', is_flag=True, help='Only analyze local branches')
def branches(repo_path, branch_days, local_only):
    """Analyze abandoned branches in a repository."""
    # Check if path is a git repository
    try:
        from git import Repo, InvalidGitRepositoryError
        Repo(repo_path)
    except Exception:
        click.echo(f"Error: {repo_path} is not a git repository.", err=True)
        sys.exit(1)
    
    click.echo(f"Analyzing branches in: {repo_path}", err=True)
    click.echo(f"Branch threshold: {branch_days} days", err=True)
    click.echo(f"Local only: {local_only}", err=True)
    
    abandoned_branches = analyze_branches(
        str(repo_path),
        threshold_days=branch_days,
        include_remote=not local_only
    )
    
    if not abandoned_branches:
        click.echo("\nNo abandoned branches found.", err=True)
        return
    
    click.echo(f"\nFound {len(abandoned_branches)} abandoned branches:\n", err=True)
    
    # Print table
    from rich.console import Console
    from rich.table import Table
    
    console = Console()
    table = Table(title="Abandoned Branches")
    table.add_column("Branch", style="cyan")
    table.add_column("Remote", style="magenta")
    table.add_column("Last Commit", style="green")
    table.add_column("Age (days)", style="yellow", justify="right")
    table.add_column("Commits", style="blue", justify="right")
    table.add_column("Merged", style="red")
    
    for branch in abandoned_branches:
        table.add_row(
            branch.name,
            "✓" if branch.is_remote else "✗",
            branch.last_commit_date.strftime("%Y-%m-%d"),
            str(branch.age_days),
            str(branch.commit_count),
            "✓" if branch.is_merged else "✗"
        )
    
    console.print(table)


@cli.command()
@click.argument('repo_path', type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option('--language', '-l', type=click.Choice(['python', 'javascript', 'all']), default='all',
              help='Language to analyze')
def deps(repo_path, language):
    """Analyze unused dependencies in a repository."""
    # Check if path is a git repository
    try:
        from git import Repo, InvalidGitRepositoryError
        Repo(repo_path)
    except Exception:
        click.echo(f"Error: {repo_path} is not a git repository.", err=True)
        sys.exit(1)
    
    click.echo(f"Analyzing dependencies in: {repo_path}", err=True)
    click.echo(f"Language: {language}", err=True)
    
    # Walk repository to get files
    from scanner.file_walker import walk_repo
    repo_files = walk_repo(repo_path, language)
    
    unused_dependencies = []
    
    if language in ['python', 'all']:
        python_files = [rf.path for rf in repo_files if rf.language == 'python']
        if python_files:
            click.echo(f"\nAnalyzing {len(python_files)} Python files...", err=True)
            python_deps = find_unused_python_dependencies(repo_path, python_files)
            unused_dependencies.extend(python_deps)
            click.echo(f"Found {len(python_deps)} unused Python dependencies", err=True)
    
    if language in ['javascript', 'all']:
        js_files = [rf.path for rf in repo_files if rf.language in ['javascript', 'typescript']]
        if js_files:
            click.echo(f"\nAnalyzing {len(js_files)} JavaScript/TypeScript files...", err=True)
            js_deps = find_unused_js_dependencies(repo_path, js_files)
            unused_dependencies.extend(js_deps)
            click.echo(f"Found {len(js_deps)} unused JS/TS dependencies", err=True)
    
    if not unused_dependencies:
        click.echo("\nNo unused dependencies found.", err=True)
        return
    
    click.echo(f"\nFound {len(unused_dependencies)} unused dependencies:\n", err=True)
    
    # Print table
    from rich.console import Console
    from rich.table import Table
    
    console = Console()
    table = Table(title="Unused Dependencies")
    table.add_column("Package", style="cyan")
    table.add_column("Declared In", style="magenta")
    table.add_column("Version", style="green")
    
    for dep in unused_dependencies:
        table.add_row(
            dep.name,
            dep.declared_in,
            dep.version if dep.version else "N/A"
        )
    
    console.print(table)


@cli.command()
def version():
    """Show version information."""
    click.echo("repo-archaeologist v0.1.2")


@cli.command()
def help():
    """Show help with all commands and options."""
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich.text import Text
    
    console = Console()
    
    # Header
    console.print(Panel.fit(
        Text("repo-archaeologist v0.1.2", style="bold white on blue"),
        border_style="blue"
    ))
    console.print()
    
    # Commands table
    console.print("[bold]COMMANDS[/bold]")
    console.print()
    
    commands_table = Table(show_header=True, header_style="bold cyan")
    commands_table.add_column("Command", style="green")
    commands_table.add_column("Description")
    
    commands_table.add_row("scan", "Scan a repository for decay indicators")
    commands_table.add_row("branches", "Analyze abandoned branches only")
    commands_table.add_row("deps", "Analyze unused dependencies only")
    commands_table.add_row("version", "Show version information")
    commands_table.add_row("help", "Show this help message")
    
    console.print(commands_table)
    console.print()
    
    # Scan options
    console.print("[bold]SCAN OPTIONS[/bold]")
    console.print()
    
    options_table = Table(show_header=True, header_style="bold cyan")
    options_table.add_column("Option", style="yellow")
    options_table.add_column("Default", style="magenta")
    options_table.add_column("Description")
    
    options_table.add_row("--language, -l", "all", "Language to analyze: python, javascript, typescript, all")
    options_table.add_row("--stale-days, -s", "180", "Days threshold for stale files")
    options_table.add_row("--branch-days, -b", "90", "Days threshold for abandoned branches")
    options_table.add_row("--min-score, -m", "40", "Minimum decay score to report (0-100)")
    options_table.add_row("--no-branches", "False", "Skip branch analysis")
    options_table.add_row("--no-deps", "False", "Skip dependency analysis")
    options_table.add_row("--no-symbols", "False", "Skip dead symbol analysis")
    options_table.add_row("--output, -o", "None", "Output file path for JSON/Markdown report")
    options_table.add_row("--format, -f", "terminal", "Output format: terminal, markdown, json")
    options_table.add_row("--deep", "False", "Enable blame on large files (slow)")
    
    console.print(options_table)
    console.print()
    
    # Examples
    console.print("[bold]EXAMPLES[/bold]")
    console.print()
    console.print("  [green]repo-archaeologist scan /path/to/repo[/green]")
    console.print("  [dim]  # Basic scan with default options[/dim]")
    console.print()
    console.print("  [green]repo-archaeologist scan /path/to/repo --format json --output report.json[/green]")
    console.print("  [dim]  # Generate JSON report for CI/CD[/dim]")
    console.print()
    console.print("  [green]repo-archaeologist scan /path/to/repo --language python --min-score 70[/green]")
    console.print("  [dim]  # Scan only Python files, show high-risk findings only[/dim]")
    console.print()
    console.print("  [green]repo-archaeologist branches /path/to/repo --branch-days 30[/green]")
    console.print("  [dim]  # Find branches untouched for 30+ days[/dim]")
    console.print()
    console.print("  [green]repo-archaeologist deps /path/to/repo[/green]")
    console.print("  [dim]  # Analyze unused dependencies only[/dim]")
    console.print()
    console.print("[dim]For more details, visit: https://github.com/yourusername/repo-archaeologist[/dim]")


if __name__ == '__main__':
    cli()