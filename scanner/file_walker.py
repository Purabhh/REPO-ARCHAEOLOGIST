import os
import subprocess
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from models import RepoFile


class FileWalker:
    """Walks the repo and returns a list of files to analyze."""

    def __init__(self, repo_path: Path, language_filter: Optional[str] = None):
        self.repo_path = repo_path
        self.language_filter = language_filter
        self._gitignore_patterns = self._load_gitignore()

    def _load_gitignore(self) -> List[str]:
        """Load .gitignore patterns."""
        gitignore_path = self.repo_path / ".gitignore"
        patterns = []
        if gitignore_path.exists():
            with open(gitignore_path, "r") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        patterns.append(line)
        return patterns

    def _is_gitignored(self, file_path: Path) -> bool:
        """Check if a file is gitignored."""
        # Simple implementation - for MVP, we'll skip known directories
        # A full gitignore implementation would be more complex
        rel_path = file_path.relative_to(self.repo_path)
        for pattern in self._gitignore_patterns:
            # Simple pattern matching (not full gitignore semantics)
            if pattern in str(rel_path):
                return True
        return False

    def _detect_language(self, file_path: Path) -> str:
        """Detect language by file extension."""
        ext = file_path.suffix.lower()
        language_map = {
            ".py": "python",
            ".js": "javascript",
            ".jsx": "javascript",
            ".ts": "typescript",
            ".tsx": "typescript",
            ".mjs": "javascript",
            ".cjs": "javascript",
        }
        return language_map.get(ext, "unknown")

    def _should_skip(self, file_path: Path) -> bool:
        """Determine if a file should be skipped."""
        # Skip directories
        if not file_path.is_file():
            return True

        # Skip binary files and known lockfiles
        skip_extensions = {
            ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".svg",
            ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
            ".zip", ".tar", ".gz", ".bz2", ".7z", ".rar",
            ".mp3", ".mp4", ".avi", ".mov", ".wmv",
            ".exe", ".dll", ".so", ".dylib",
            ".lock", ".log", ".tmp", ".swp",
        }
        if file_path.suffix.lower() in skip_extensions:
            return True

        # Skip known directories
        skip_dirs = {
            ".git", ".venv", "venv", "env", ".env",
            "node_modules", "__pycache__", ".pytest_cache",
            "dist", "build", "out", "target",
            ".idea", ".vscode", ".vs",
        }
        for part in file_path.parts:
            if part in skip_dirs:
                return True

        # Check gitignore
        if self._is_gitignored(file_path):
            return True

        # Check language filter
        if self.language_filter and self.language_filter != "all":
            language = self._detect_language(file_path)
            if language != self.language_filter:
                return True

        return False

    def walk(self) -> List[RepoFile]:
        """Walk the repository and return list of RepoFile objects."""
        files = []
        
        for root, dirs, filenames in os.walk(self.repo_path):
            # Skip hidden directories
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            
            for filename in filenames:
                file_path = Path(root) / filename
                
                if self._should_skip(file_path):
                    continue
                
                language = self._detect_language(file_path)
                if language == "unknown":
                    continue  # Skip files we don't know how to parse
                
                try:
                    size_bytes = file_path.stat().st_size
                    # Get last modified time from filesystem as fallback
                    mtime = datetime.fromtimestamp(file_path.stat().st_mtime)
                    
                    files.append(RepoFile(
                        path=file_path.relative_to(self.repo_path),
                        language=language,
                        last_modified=mtime,
                        size_bytes=size_bytes,
                        git_age_days=0,  # Will be filled by git_analyzer
                        reference_count=0,  # Will be filled by symbol_analyzer
                        primary_owner=None,
                        owner_concentration=0.0,
                    ))
                except (OSError, PermissionError):
                    # Skip files we can't read
                    continue
        
        return files


def walk_repo(repo_path: Path, language_filter: Optional[str] = None) -> List[RepoFile]:
    """Convenience function to walk a repository."""
    walker = FileWalker(repo_path, language_filter)
    return walker.walk()