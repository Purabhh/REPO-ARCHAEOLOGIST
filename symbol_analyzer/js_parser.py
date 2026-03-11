import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Set, Tuple

from models import DeadSymbol, RepoFile


class JSSymbolExtractor:
    """Extract symbols from JavaScript/TypeScript files using regex."""
    
    def __init__(self):
        self.symbol_index = defaultdict(list)  # symbol_name -> list of (file_path, symbol_type)
        self.file_symbols = defaultdict(list)  # file_path -> list of symbol names
        
        # Regex patterns for extracting symbols
        self.patterns = [
            # function name(
            (r'function\s+([a-zA-Z_$][a-zA-Z0-9_$]*)\s*\(', 'function'),
            # const name = (
            (r'const\s+([a-zA-Z_$][a-zA-Z0-9_$]*)\s*=\s*(?:async\s*)?\(', 'function'),
            # let name = (
            (r'let\s+([a-zA-Z_$][a-zA-Z0-9_$]*)\s*=\s*(?:async\s*)?\(', 'function'),
            # var name = (
            (r'var\s+([a-zA-Z_$][a-zA-Z0-9_$]*)\s*=\s*(?:async\s*)?\(', 'function'),
            # export function name
            (r'export\s+(?:async\s+)?function\s+([a-zA-Z_$][a-zA-Z0-9_$]*)\s*\(', 'function'),
            # export default function name
            (r'export\s+default\s+(?:async\s+)?function\s+([a-zA-Z_$][a-zA-Z0-9_$]*)\s*\(', 'function'),
            # class Name
            (r'class\s+([a-zA-Z_$][a-zA-Z0-9_$]*)\s*(?:extends|\{|$)', 'class'),
            # export class Name
            (r'export\s+class\s+([a-zA-Z_$][a-zA-Z0-9_$]*)\s*(?:extends|\{|$)', 'class'),
        ]
    
    def extract_symbols_from_file(self, file_path: Path, content: str) -> List[Tuple[str, str]]:
        """
        Extract all function and class definitions from a JS/TS file.
        
        Args:
            file_path: Path to the file
            content: File content as string
            
        Returns:
            List of (symbol_name, symbol_type) tuples
        """
        symbols = []
        seen_symbols = set()
        
        for pattern, symbol_type in self.patterns:
            matches = re.finditer(pattern, content)
            for match in matches:
                symbol_name = match.group(1)
                
                # Skip symbols we've already seen (from other patterns)
                if symbol_name in seen_symbols:
                    continue
                
                # Skip short names (likely not meaningful)
                if len(symbol_name) < 3:
                    continue
                
                # Skip default exports (anonymous functions)
                if symbol_name == "default":
                    continue
                
                # Skip test functions
                if symbol_name.startswith("test") or symbol_name.endswith("Test"):
                    continue
                
                symbols.append((symbol_name, symbol_type))
                seen_symbols.add(symbol_name)
        
        return symbols
    
    def index_file(self, file_path: Path, content: str):
        """Index symbols from a file."""
        symbols = self.extract_symbols_from_file(file_path, content)
        
        for symbol_name, symbol_type in symbols:
            self.symbol_index[symbol_name].append((file_path, symbol_type))
        
        self.file_symbols[file_path] = [s[0] for s in symbols]
    
    def count_references(self, file_path: Path, content: str) -> Dict[str, int]:
        """
        Count references to symbols in a file.
        
        Args:
            file_path: Path to the file
            content: File content as string
            
        Returns:
            Dictionary mapping symbol names to reference counts in this file
        """
        reference_counts = defaultdict(int)
        
        # Simple word-based search
        for symbol_name in self.symbol_index.keys():
            # Skip if symbol name is too common (like "get", "set", etc.)
            if len(symbol_name) < 3:
                continue
            
            # Count occurrences of the symbol name as a whole word
            # Use regex to match word boundaries
            pattern = r'\b' + re.escape(symbol_name) + r'\b'
            matches = re.findall(pattern, content)
            
            # Subtract definitions (function/class declarations)
            definition_patterns = [
                r'function\s+' + re.escape(symbol_name) + r'\s*\(',
                r'const\s+' + re.escape(symbol_name) + r'\s*=',
                r'let\s+' + re.escape(symbol_name) + r'\s*=',
                r'var\s+' + re.escape(symbol_name) + r'\s*=',
                r'class\s+' + re.escape(symbol_name),
            ]
            
            definition_count = 0
            for def_pattern in definition_patterns:
                definition_count += len(re.findall(def_pattern, content))
            
            reference_count = len(matches) - definition_count
            if reference_count > 0:
                reference_counts[symbol_name] += reference_count
        
        return reference_counts


def analyze_js_symbols(
    repo_files: List[RepoFile],
    repo_path: Path
) -> List[DeadSymbol]:
    """
    Analyze JS/TS files and find dead symbols.
    
    Args:
        repo_files: List of RepoFile objects (JS/TS files only)
        repo_path: Path to the repository
        
    Returns:
        List of DeadSymbol objects
    """
    extractor = JSSymbolExtractor()
    dead_symbols = []
    
    # First pass: index all symbols
    # BUG 1: Removed print statements that were polluting stdout
    for repo_file in repo_files:
        if repo_file.language not in ["javascript", "typescript"]:
            continue
        
        file_path = repo_path / repo_file.path
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
            extractor.index_file(repo_file.path, content)
        except (OSError, UnicodeDecodeError):
            continue
    
    # Second pass: count references
    total_references = defaultdict(int)
    
    for repo_file in repo_files:
        if repo_file.language not in ["javascript", "typescript"]:
            continue
        
        file_path = repo_path / repo_file.path
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
            
            file_refs = extractor.count_references(repo_file.path, content)
            for symbol_name, count in file_refs.items():
                total_references[symbol_name] += count
        except (OSError, UnicodeDecodeError):
            continue
    
    # Third pass: identify dead symbols
    for symbol_name, locations in extractor.symbol_index.items():
        reference_count = total_references.get(symbol_name, 0)
        
        # A symbol is dead if it has no references
        if reference_count == 0:
            for file_path, symbol_type in locations:
                # Find the RepoFile for this path
                repo_file = next((rf for rf in repo_files if rf.path == file_path), None)
                if repo_file:
                    dead_symbols.append(DeadSymbol(
                        file_path=file_path,
                        symbol_name=symbol_name,
                        symbol_type=symbol_type,
                        last_modified=repo_file.last_modified,
                        reference_count=0,
                        decay_score=0  # Will be calculated by scorer
                    ))
    
    return dead_symbols


def find_dead_js_symbols(
    repo_path: Path,
    js_files: List[RepoFile]
) -> List[DeadSymbol]:
    """
    Convenience function to find dead JS/TS symbols.
    
    Args:
        repo_path: Path to the repository
        js_files: List of RepoFile objects (JS/TS files only)
        
    Returns:
        List of DeadSymbol objects
    """
    return analyze_js_symbols(js_files, repo_path)