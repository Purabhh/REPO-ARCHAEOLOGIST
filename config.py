"""Config loading from .repo-archaeologist.toml"""

from pathlib import Path
from typing import Any, Dict

try:
    import tomllib
except ImportError:
    try:
        import tomli as tomllib
    except ImportError:
        tomllib = None

CONFIG_FILE = ".repo-archaeologist.toml"

DEFAULTS: Dict[str, Any] = {
    "thresholds": {"stale_days": 180, "branch_days": 90, "min_score": 40},
    "ignore": {"files": [], "symbols": [], "dependencies": [], "branches": []},
    "language": {"default": "all"},
}


def load_config(repo_path: Path) -> Dict[str, Any]:
    """Load config from .repo-archaeologist.toml, falling back to defaults."""
    config_path = repo_path / CONFIG_FILE
    if not config_path.exists() or tomllib is None:
        return dict(DEFAULTS)
    try:
        with open(config_path, "rb") as f:
            user_config = tomllib.load(f)
        merged = dict(DEFAULTS)
        for section, values in user_config.items():
            if section in merged and isinstance(merged[section], dict):
                merged[section] = {**merged[section], **values}
            else:
                merged[section] = values
        return merged
    except Exception:
        return dict(DEFAULTS)
