from datetime import datetime
from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table
from rich.text import Text

from models import ArchaeologyReport
from scorer.decay_scorer import get_risk_label


class TerminalReporter:
    """Print a human-readable summary using rich."""
    
    def __init__(self, console: Optional[Console] = None):
        self.console = console or Console()
    
    def print_report(self, report: ArchaeologyReport, min_score: int = 40):
        """Print the full archaeology report to terminal."""
        
        # Header
        self.console.print()
        self.console.print(Panel.fit(
            Text("REPO ARCHAEOLOGY REPORT", style="bold white on blue"),
            border_style="blue"
        ))
        self.console.print()
        
        # Basic info
        self.console.print(f"  Repo: {report.repo_path}")
        self.console.print(f"  Scanned: {report.scan_date.strftime('%Y-%m-%d %H:%M:%S')}")
        self.console.print(f"  Language: {report.language}")
        
        # Overall score with color
        score_style = "green" if report.overall_decay_score < 40 else \
                     "yellow" if report.overall_decay_score < 70 else "red"
        self.console.print(
            f"  Overall Decay Score: [{score_style}]{report.overall_decay_score}/100[/{score_style}]  "
            f"[{get_risk_label(report.overall_decay_score)}]"
        )
        self.console.print()
        
        # Separator
        self.console.print("━" * 60)
        self.console.print()
        
        # Summary table
        summary_table = Table(title="SUMMARY", show_header=False, box=None)
        summary_table.add_column("Category", style="cyan")
        summary_table.add_column("Count", justify="right", style="bold")
        
        summary_table.add_row("Dead Functions/Classes", str(len(report.dead_symbols)))
        summary_table.add_row("Stale Files", str(len(report.stale_files)))
        summary_table.add_row("Unused Dependencies", str(len(report.unused_dependencies)))
        summary_table.add_row("Abandoned Branches", str(len(report.abandoned_branches)))
        summary_table.add_row("Ownership Risk Modules", str(len(report.ownership_risks)))
        
        self.console.print(summary_table)
        self.console.print()
        
        # Separator
        self.console.print("━" * 60)
        self.console.print()
        
        # Top findings
        self.console.print("[bold]TOP FINDINGS[/bold]  (sorted by decay score, min score: {})".format(min_score))
        self.console.print()
        
        # Collect all findings with their objects
        all_findings = []
        
        # Add stale files
        for file in report.stale_files:
            if file.decay_score >= min_score:
                all_findings.append((
                    file.decay_score,
                    "📁",
                    str(file.path),
                    f"Stale file: {file.git_age_days} days old, {file.reference_count} references",
                    file.explanation
                ))
        
        # Add dead symbols
        for symbol in report.dead_symbols:
            if symbol.decay_score >= min_score:
                all_findings.append((
                    symbol.decay_score,
                    "🦴",
                    f"{symbol.symbol_name} ({symbol.symbol_type})",
                    f"File: {symbol.file_path}:{symbol.line_number}, {symbol.reference_count} references",
                    symbol.explanation
                ))
        
        # Add unused dependencies
        for dep in report.unused_dependencies:
            if dep.decay_score >= min_score:
                all_findings.append((
                    dep.decay_score,
                    "📦",
                    dep.name,
                    f"Declared in: {dep.declared_in}",
                    dep.explanation
                ))
        
        # Add abandoned branches
        for branch in report.abandoned_branches:
            if branch.decay_score >= min_score:
                remote_prefix = "origin/" if branch.is_remote else ""
                all_findings.append((
                    branch.decay_score,
                    "🌿",
                    f"{remote_prefix}{branch.name}",
                    f"Last commit: {branch.age_days} days ago, {branch.commit_count} commits",
                    branch.explanation
                ))
        
        # Add ownership risks
        for risk in report.ownership_risks:
            if risk.decay_score >= min_score:
                all_findings.append((
                    risk.decay_score,
                    "👤",
                    str(risk.path),
                    f"Owner: {risk.primary_owner} ({risk.owner_concentration:.0%}), "
                    f"Active: {'Yes' if risk.owner_still_active else 'No'}",
                    risk.explanation
                ))
        
        # Sort by score descending
        all_findings.sort(key=lambda x: x[0], reverse=True)
        
        # Display top findings
        if all_findings:
            for score, icon, name, details, explanation in all_findings[:10]:  # Show top 10
                score_style = "green" if score < 40 else "yellow" if score < 70 else "red"
                self.console.print(f"  [{score_style}]{score:3}[/{score_style}] {icon}  [cyan]{name}[/cyan]")
                self.console.print(f"      [dim]{details}[/dim]")
                if explanation:
                    self.console.print(f"      [dim italic]{explanation}[/dim italic]")
                self.console.print()
        else:
            self.console.print("[dim]No findings above the minimum score threshold.[/dim]")
        
        self.console.print()
        self.console.print("━" * 60)
        self.console.print()
        
        # Footer
        self.console.print("[dim]Scan duration: {:.1f} seconds[/dim]".format(report.scan_duration_seconds))
        self.console.print("[dim]Run with --format markdown to save a report.[/dim]")
        self.console.print()


def print_terminal_report(report: ArchaeologyReport, min_score: int = 40):
    """
    Convenience function to print a terminal report.
    
    Args:
        report: ArchaeologyReport to print
        min_score: Minimum score to show (default: 40)
    """
    reporter = TerminalReporter()
    reporter.print_report(report, min_score)


def show_progress(message: str):
    """
    Show a progress spinner with a message.
    
    Args:
        message: Message to display
    """
    console = Console()
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        transient=True,
    ) as progress:
        progress.add_task(description=message, total=None)