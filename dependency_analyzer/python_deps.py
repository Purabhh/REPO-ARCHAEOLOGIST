try:
    import tomllib
except ImportError:
    import tomli as tomllib
import re
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Set, Tuple

from models import UnusedDependency


def parse_requirements_file(file_path: Path) -> List[Tuple[str, str]]:
    """
    Parse a requirements.txt file.
    
    Args:
        file_path: Path to requirements.txt
        
    Returns:
        List of (package_name, version_spec) tuples
    """
    dependencies = []
    
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                
                # Skip comments and empty lines
                if not line or line.startswith("#"):
                    continue
                
                # Handle -r includes
                if line.startswith("-r "):
                    include_file = line[3:].strip()
                    include_path = file_path.parent / include_file
                    if include_path.exists():
                        dependencies.extend(parse_requirements_file(include_path))
                    continue
                
                # Extract package name (everything before first version specifier)
                # This is a simplified parser
                match = re.match(r'^([a-zA-Z0-9_.-]+)', line)
                if match:
                    package_name = match.group(1).lower()
                    # Normalize: replace - with _
                    package_name = package_name.replace("-", "_")
                    dependencies.append((package_name, line))
    
    except (OSError, UnicodeDecodeError):
        pass
    
    return dependencies


def parse_pyproject_toml(file_path: Path) -> List[Tuple[str, str]]:
    """
    Parse a pyproject.toml file.
    
    Args:
        file_path: Path to pyproject.toml
        
    Returns:
        List of (package_name, version_spec) tuples
    """
    dependencies = []
    
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            data = tomllib.loads(f.read())
        
        # Check poetry dependencies
        if "tool" in data and "poetry" in data["tool"]:
            poetry_deps = data["tool"]["poetry"].get("dependencies", {})
            for package_name, spec in poetry_deps.items():
                if package_name.lower() != "python":
                    normalized_name = package_name.lower().replace("-", "_")
                    version = str(spec) if not isinstance(spec, dict) else spec.get("version", "")
                    dependencies.append((normalized_name, version))
        
        # Check project dependencies (PEP 621)
        elif "project" in data and "dependencies" in data["project"]:
            for dep in data["project"]["dependencies"]:
                # Extract package name from dependency spec
                match = re.match(r'^([a-zA-Z0-9_.-]+)', dep)
                if match:
                    package_name = match.group(1).lower()
                    normalized_name = package_name.replace("-", "_")
                    dependencies.append((normalized_name, dep))
    
    except (tomllib.TOMLDecodeError, OSError, UnicodeDecodeError):
        pass
    
    return dependencies


def find_python_dependency_files(repo_path: Path) -> Dict[str, List[Tuple[str, str]]]:
    """
    Find all Python dependency files in the repository.
    
    Args:
        repo_path: Path to the repository
        
    Returns:
        Dictionary mapping file paths to list of dependencies
    """
    dependency_files = {}
    
    # Look for requirements.txt files
    for req_file in repo_path.glob("**/requirements.txt"):
        deps = parse_requirements_file(req_file)
        if deps:
            dependency_files[str(req_file.relative_to(repo_path))] = deps
    
    # Look for pyproject.toml files
    for toml_file in repo_path.glob("**/pyproject.toml"):
        deps = parse_pyproject_toml(toml_file)
        if deps:
            dependency_files[str(toml_file.relative_to(repo_path))] = deps
    
    return dependency_files


def extract_imports_from_python_file(file_path: Path) -> Set[str]:
    """
    Extract imported packages from a Python file.
    
    Args:
        file_path: Path to the Python file
        
    Returns:
        Set of imported package names (normalized)
    """
    imports = set()
    
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
        
        # Find all import statements
        import_patterns = [
            r'^\s*import\s+([a-zA-Z0-9_.]+)',  # import package
            r'^\s*from\s+([a-zA-Z0-9_.]+)\s+import',  # from package import
        ]
        
        for line in content.split('\n'):
            for pattern in import_patterns:
                match = re.search(pattern, line)
                if match:
                    import_name = match.group(1)
                    # Extract top-level package name
                    top_level = import_name.split('.')[0]
                    # Normalize: replace - with _
                    normalized = top_level.lower().replace("-", "_")
                    imports.add(normalized)
    
    except (OSError, UnicodeDecodeError):
        pass
    
    return imports


def find_used_packages(repo_path: Path, python_files: List[Path]) -> Set[str]:
    """
    Find all packages imported in Python files.
    
    Args:
        repo_path: Path to the repository
        python_files: List of Python file paths (relative to repo)
        
    Returns:
        Set of used package names (normalized)
    """
    used_packages = set()
    
    for file_path in python_files:
        full_path = repo_path / file_path
        imports = extract_imports_from_python_file(full_path)
        used_packages.update(imports)
    
    return used_packages


def analyze_python_dependencies(
    repo_path: Path,
    python_files: List[Path]
) -> List[UnusedDependency]:
    """
    Analyze Python dependencies and find unused ones.
    
    Args:
        repo_path: Path to the repository
        python_files: List of Python file paths (relative to repo)
        
    Returns:
        List of UnusedDependency objects
    """
    # Find dependency files
    dependency_files = find_python_dependency_files(repo_path)
    
    if not dependency_files:
        return []
    
    # Find used packages
    used_packages = find_used_packages(repo_path, python_files)
    
    # Common packages that are often runtime-only (should be excluded)
    runtime_packages = {
        "gunicorn", "uvicorn", "celery", "daphne",
        "hypercorn", "waitress", "mod_wsgi",
        "python", "pip", "setuptools", "wheel",
        "tqdm",  # BUG 2: tqdm is used internally by libraries
    }
    
    # Build alias table for common packages
    common_aliases = {
        "np": "numpy",
        "pd": "pandas",
        "plt": "matplotlib",
        "sns": "seaborn",
        "tf": "tensorflow",
        "torch": "pytorch",
        "sk": "sklearn",
        "cv2": "opencv_python",
        "scikit-learn": "sklearn",  # BUG 2: scikit-learn is imported as sklearn
        "scikit_learn": "sklearn",  # BUG 2: normalized name
    }
    
    # Map from dependency names to import names
    dependency_to_import = {
        "scikit_learn": "sklearn",
        "scikit-learn": "sklearn",
        "opencv_python": "cv2",
        "pytorch": "torch",
        "tensorflow": "tf",
    }
    
    # Add aliases to used packages
    for alias, package in common_aliases.items():
        if alias in used_packages:
            used_packages.add(package)
    
    unused_dependencies = []
    
    for dep_file, dependencies in dependency_files.items():
        for package_name, version_spec in dependencies:
            # Skip runtime-only packages
            if package_name in runtime_packages:
                continue
            
            # Check if package is used
            is_used = package_name in used_packages
            
            # Also check if package maps to an import name
            if not is_used and package_name in dependency_to_import:
                import_name = dependency_to_import[package_name]
                is_used = import_name in used_packages
            
            if not is_used:
                unused_dependencies.append(UnusedDependency(
                    name=package_name,
                    declared_in=dep_file,
                    version=version_spec if version_spec else None,
                    decay_score=0,  # Will be calculated by scorer
                    explanation=f"Declared in {dep_file} but no import found in any scanned file."
                ))
    
    return unused_dependencies


def find_unused_python_dependencies(
    repo_path: Path,
    python_files: List[Path]
) -> List[UnusedDependency]:
    """
    Convenience function to find unused Python dependencies.
    
    Args:
        repo_path: Path to the repository
        python_files: List of Python file paths (relative to repo)
        
    Returns:
        List of UnusedDependency objects
    """
    return analyze_python_dependencies(repo_path, python_files)