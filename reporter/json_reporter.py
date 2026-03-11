"""JSON report generator for CI/CD use."""

import json
from datetime import datetime
from pathlib import Path

from models import ArchaeologyReport


def _serialize(obj):
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, Path):
        return str(obj)
    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")


def generate_json_report(report: ArchaeologyReport, min_score: int = 0) -> str:
    """Serialize ArchaeologyReport to JSON string, sorted by decay_score desc."""
    data = {
        "repo_path": str(report.repo_path),
        "scan_date": report.scan_date.isoformat(),
        "language": report.language,
        "overall_decay_score": report.overall_decay_score,
        "scan_duration_seconds": round(report.scan_duration_seconds, 2),
        "summary": {
            "dead_symbols": len(report.dead_symbols),
            "stale_files": len(report.stale_files),
            "unused_dependencies": len(report.unused_dependencies),
            "abandoned_branches": len(report.abandoned_branches),
            "ownership_risks": len(report.ownership_risks),
        },
        "dead_symbols": sorted([
            {
                "file_path": str(s.file_path),
                "symbol_name": s.symbol_name,
                "symbol_type": s.symbol_type,
                "last_modified": s.last_modified.isoformat(),
                "reference_count": s.reference_count,
                "decay_score": s.decay_score,
                "line_number": s.line_number,
                "explanation": s.explanation,
            }
            for s in report.dead_symbols if s.decay_score >= min_score
        ], key=lambda x: x["decay_score"], reverse=True),
        "stale_files": sorted([
            {
                "path": str(f.path),
                "language": f.language,
                "git_age_days": f.git_age_days,
                "last_modified": f.last_modified.isoformat(),
                "reference_count": f.reference_count,
                "size_bytes": f.size_bytes,
                "decay_score": f.decay_score,
                "explanation": f.explanation,
            }
            for f in report.stale_files if f.decay_score >= min_score
        ], key=lambda x: x["decay_score"], reverse=True),
        "unused_dependencies": sorted([
            {"name": d.name, "declared_in": d.declared_in, "version": d.version, "decay_score": d.decay_score, "explanation": d.explanation}
            for d in report.unused_dependencies if d.decay_score >= min_score
        ], key=lambda x: x["decay_score"], reverse=True),
        "abandoned_branches": sorted([
            {
                "name": b.name, "is_remote": b.is_remote,
                "last_commit_date": b.last_commit_date.isoformat(),
                "age_days": b.age_days, "commit_count": b.commit_count,
                "is_merged": b.is_merged, "decay_score": b.decay_score,
                "explanation": b.explanation,
            }
            for b in report.abandoned_branches if b.decay_score >= min_score
        ], key=lambda x: x["decay_score"], reverse=True),
        "ownership_risks": sorted([
            {
                "path": str(r.path), "primary_owner": r.primary_owner,
                "owner_concentration": round(r.owner_concentration, 4),
                "owner_still_active": r.owner_still_active, "decay_score": r.decay_score,
                "explanation": r.explanation,
            }
            for r in report.ownership_risks if r.decay_score >= min_score
        ], key=lambda x: x["decay_score"], reverse=True),
    }
    return json.dumps(data, indent=2, default=_serialize)


def write_json_report(report: ArchaeologyReport, output_path: Path, min_score: int = 0):
    """Write JSON report to file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(generate_json_report(report, min_score), encoding="utf-8")
