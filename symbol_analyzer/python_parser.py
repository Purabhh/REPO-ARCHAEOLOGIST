import ast
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Set, Tuple

from models import DeadSymbol, RepoFile


class PythonSymbolExtractor:
    """Extract symbols from Python files using AST."""

    def __init__(self):
        self.symbol_index = defaultdict(list)
        self.file_symbols = defaultdict(list)

    def extract_symbols_from_file(self, file_path: Path, content: str) -> List[Tuple[str, str, int]]:
        symbols = []
        try:
            tree = ast.parse(content)
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    name = node.name
                    if name.startswith('_') or name.startswith('test_') or name in ('__init__', '__main__', 'main'):
                        continue
                    symbols.append((name, 'function', node.lineno))
                elif isinstance(node, ast.ClassDef):
                    name = node.name
                    if name.startswith('_'):
                        continue
                    symbols.append((name, 'class', node.lineno))
        except (SyntaxError, UnicodeDecodeError):
            pass
        return symbols

    def index_file(self, file_path: Path, content: str):
        symbols = self.extract_symbols_from_file(file_path, content)
        for symbol_name, symbol_type, line_number in symbols:
            self.symbol_index[symbol_name].append((file_path, symbol_type, line_number))
        self.file_symbols[file_path] = [s[0] for s in symbols]

    def count_references(self, file_path: Path, content: str) -> Dict[str, int]:
        """Count cross-file references using regex word boundaries, excluding definitions."""
        reference_counts = defaultdict(int)
        try:
            for symbol_name in self.symbol_index.keys():
                pattern = re.compile(r'\b' + re.escape(symbol_name) + r'\b')
                for line in content.splitlines():
                    stripped = line.strip()
                    # Skip definition lines
                    if re.match(r'(async\s+)?def\s+' + re.escape(symbol_name) + r'\s*\(', stripped):
                        continue
                    if re.match(r'class\s+' + re.escape(symbol_name) + r'[\s(:{]', stripped):
                        continue
                    if pattern.search(stripped):
                        reference_counts[symbol_name] += 1
        except (UnicodeDecodeError, re.error):
            pass
        return reference_counts


def analyze_python_symbols(repo_files: List[RepoFile], repo_path: Path) -> List[DeadSymbol]:
    extractor = PythonSymbolExtractor()
    dead_symbols = []

    # BUG 1: Removed print statements that were polluting stdout
    for repo_file in repo_files:
        if repo_file.language != 'python':
            continue
        file_path = repo_path / repo_file.path
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            extractor.index_file(repo_file.path, content)
        except (OSError, UnicodeDecodeError):
            continue

    total_references = defaultdict(int)
    for repo_file in repo_files:
        if repo_file.language != 'python':
            continue
        file_path = repo_path / repo_file.path
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            file_refs = extractor.count_references(repo_file.path, content)
            for symbol_name, count in file_refs.items():
                total_references[symbol_name] += count
        except (OSError, UnicodeDecodeError):
            continue

    for symbol_name, locations in extractor.symbol_index.items():
        reference_count = total_references.get(symbol_name, 0)
        if reference_count == 0:
            for file_path, symbol_type, line_number in locations:
                repo_file = next((rf for rf in repo_files if rf.path == file_path), None)
                if repo_file:
                    # Calculate age in days
                    from datetime import datetime, timezone
                    age_days = (datetime.now(timezone.utc) - repo_file.last_modified).days
                    total_file_count = len([rf for rf in repo_files if rf.language == 'python'])
                    explanation = f"Defined on line {line_number}. Searched {total_file_count} files, found 0 references. Last modified {age_days} days ago."
                    
                    dead_symbols.append(DeadSymbol(
                        file_path=file_path,
                        symbol_name=symbol_name,
                        symbol_type=symbol_type,
                        last_modified=repo_file.last_modified,
                        reference_count=0,
                        decay_score=0,
                        line_number=line_number,
                        explanation=explanation,
                    ))

    return dead_symbols


def find_dead_python_symbols(repo_path: Path, python_files: List[RepoFile]) -> List[DeadSymbol]:
    return analyze_python_symbols(python_files, repo_path)
