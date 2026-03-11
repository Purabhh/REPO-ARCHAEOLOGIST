from datetime import datetime
from pathlib import Path
from typing import List

from models import (
    AbandonedBranch,
    ArchaeologyReport,
    DeadSymbol,
    OwnershipRisk,
    StaleFile,
    UnusedDependency,
)
from scorer.decay_scorer import get_risk_label


class MarkdownReporter:
    """Generate a Markdown report suitable for pasting into a GitHub issue."""
    
    def generate_report(self, report: ArchaeologyReport, min_score: int = 40) -> str:
        """
        Generate a Markdown report.
        
        Args:
            report: ArchaeologyReport to generate report from
            min_score: Minimum score to include (default: 40)
            
        Returns:
            Markdown report as string
        """
        lines = []
        
        # Header
        repo_name = report.repo_path.name
        lines.append(f"# Archaeology Report — {repo_name}")
        lines.append(f"_Generated: {report.scan_date.strftime('%Y-%m-%d %H:%M:%S')}_")
        lines.append("")
        
        # Overall score
        lines.append(f"## 📊 Overall Health")
        lines.append("")
        lines.append(f"- **Overall Decay Score:** {report.overall_decay_score}/100")
        lines.append(f"- **Risk Level:** {get_risk_label(report.overall_decay_score)}")
        lines.append(f"- **Repository:** `{report.repo_path}`")
        lines.append(f"- **Language Focus:** {report.language}")
        lines.append("")
        
        # Summary
        lines.append("## 📈 Summary")
        lines.append("")
        lines.append("| Category | Count |")
        lines.append("|----------|-------|")
        lines.append(f"| Dead Functions/Classes | {len(report.dead_symbols)} |")
        lines.append(f"| Stale Files | {len(report.stale_files)} |")
        lines.append(f"| Unused Dependencies | {len(report.unused_dependencies)} |")
        lines.append(f"| Abandoned Branches | {len(report.abandoned_branches)} |")
        lines.append(f"| Ownership Risk Modules | {len(report.ownership_risks)} |")
        lines.append("")
        
        # Filter findings by minimum score
        filtered_dead_symbols = [s for s in report.dead_symbols if s.decay_score >= min_score]
        filtered_stale_files = [f for f in report.stale_files if f.decay_score >= min_score]
        filtered_unused_deps = [d for d in report.unused_dependencies if d.decay_score >= min_score]
        filtered_abandoned_branches = [b for b in report.abandoned_branches if b.decay_score >= min_score]
        filtered_ownership_risks = [r for r in report.ownership_risks if r.decay_score >= min_score]
        
        # Dead Symbols
        if filtered_dead_symbols:
            lines.append("## 🦴 Dead Functions/Classes")
            lines.append("")
            lines.append("| Symbol | File:Line | Last Modified | References | Score | Risk | Explanation |")
            lines.append("|--------|-----------|---------------|------------|-------|------|-------------|")
            
            for symbol in sorted(filtered_dead_symbols, key=lambda x: x.decay_score, reverse=True):
                last_mod = symbol.last_modified.strftime("%Y-%m-%d")
                risk_label = get_risk_label(symbol.decay_score)
                lines.append(
                    f"| `{symbol.symbol_name}` ({symbol.symbol_type}) | "
                    f"`{symbol.file_path}:{symbol.line_number}` | {last_mod} | "
                    f"{symbol.reference_count} | {symbol.decay_score} | {risk_label} | {symbol.explanation} |"
                )
            lines.append("")
        
        # Stale Files
        if filtered_stale_files:
            lines.append("## 📁 Stale Files")
            lines.append("")
            lines.append("| File | Language | Age (days) | References | Size | Score | Risk | Explanation |")
            lines.append("|------|----------|------------|------------|------|-------|------|-------------|")
            
            for file in sorted(filtered_stale_files, key=lambda x: x.decay_score, reverse=True):
                size_kb = file.size_bytes / 1024 if file.size_bytes >= 1024 else file.size_bytes
                size_str = f"{size_kb:.1f} KB" if file.size_bytes >= 1024 else f"{file.size_bytes} B"
                risk_label = get_risk_label(file.decay_score)
                lines.append(
                    f"| `{file.path}` | {file.language} | {file.git_age_days} | "
                    f"{file.reference_count} | {size_str} | {file.decay_score} | {risk_label} | {file.explanation} |"
                )
            lines.append("")
        
        # Unused Dependencies
        if filtered_unused_deps:
            lines.append("## 📦 Unused Dependencies")
            lines.append("")
            lines.append("| Package | Declared In | Version | Score | Risk | Explanation |")
            lines.append("|---------|-------------|---------|-------|------|-------------|")
            
            for dep in sorted(filtered_unused_deps, key=lambda x: x.decay_score, reverse=True):
                version = dep.version if dep.version else "N/A"
                risk_label = get_risk_label(dep.decay_score)
                lines.append(
                    f"| `{dep.name}` | `{dep.declared_in}` | `{version}` | "
                    f"{dep.decay_score} | {risk_label} | {dep.explanation} |"
                )
            lines.append("")
        
        # Abandoned Branches
        if filtered_abandoned_branches:
            lines.append("## 🌿 Abandoned Branches")
            lines.append("")
            lines.append("| Branch | Type | Last Commit | Age (days) | Commits | Merged | Score | Risk | Explanation |")
            lines.append("|--------|------|-------------|------------|---------|--------|-------|------|-------------|")
            
            for branch in sorted(filtered_abandoned_branches, key=lambda x: x.decay_score, reverse=True):
                branch_type = "remote" if branch.is_remote else "local"
                last_commit = branch.last_commit_date.strftime("%Y-%m-%d")
                merged = "✅" if branch.is_merged else "❌"
                risk_label = get_risk_label(branch.decay_score)
                lines.append(
                    f"| `{branch.name}` | {branch_type} | {last_commit} | "
                    f"{branch.age_days} | {branch.commit_count} | {merged} | "
                    f"{branch.decay_score} | {risk_label} | {branch.explanation} |"
                )
            lines.append("")
        
        # Ownership Risks
        if filtered_ownership_risks:
            lines.append("## 👤 Ownership Risk")
            lines.append("")
            lines.append("| Path | Primary Owner | Concentration | Owner Active | Score | Risk | Explanation |")
            lines.append("|------|---------------|---------------|--------------|-------|------|-------------|")
            
            for risk in sorted(filtered_ownership_risks, key=lambda x: x.decay_score, reverse=True):
                active = "✅" if risk.owner_still_active else "❌"
                concentration = f"{risk.owner_concentration:.0%}"
                risk_label = get_risk_label(risk.decay_score)
                lines.append(
                    f"| `{risk.path}` | {risk.primary_owner} | {concentration} | "
                    f"{active} | {risk.decay_score} | {risk_label} | {risk.explanation} |"
                )
            lines.append("")
        
        # Footer
        lines.append("---")
        lines.append(f"_Scan duration: {report.scan_duration_seconds:.1f} seconds_")
        lines.append("_Generated by [repo-archaeologist](https://github.com/yourusername/repo-archaeologist)_")
        lines.append("")
        
        return "\n".join(lines)
    
    def write_report(self, report: ArchaeologyReport, output_path: Path, min_score: int = 40):
        """
        Write a Markdown report to a file.
        
        Args:
            report: ArchaeologyReport to generate report from
            output_path: Path to write the report to
            min_score: Minimum score to include (default: 40)
        """
        markdown = self.generate_report(report, min_score)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(markdown)


def generate_markdown_report(report: ArchaeologyReport, min_score: int = 40) -> str:
    """
    Convenience function to generate a Markdown report.
    
    Args:
        report: ArchaeologyReport to generate report from
        min_score: Minimum score to include (default: 40)
        
    Returns:
        Markdown report as string
    """
    reporter = MarkdownReporter()
    return reporter.generate_report(report, min_score)


def write_markdown_report(report: ArchaeologyReport, output_path: Path, min_score: int = 40):
    """
    Convenience function to write a Markdown report to a file.
    
    Args:
        report: ArchaeologyReport to generate report from
        output_path: Path to write the report to
        min_score: Minimum score to include (default: 40)
    """
    reporter = MarkdownReporter()
    reporter.write_report(report, output_path, min_score)