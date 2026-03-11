import json
import re
from pathlib import Path
from typing import Dict, List, Set, Tuple

from models import UnusedDependency


def parse_package_json(file_path: Path) -> Tuple[Dict[str, str], Dict[str, str]]:
    """
    Parse a package.json file.
    
    Args:
        file_path: Path to package.json
        
    Returns:
        Tuple of (dependencies, devDependencies) dictionaries
    """
    dependencies = {}
    dev_dependencies = {}
    
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        dependencies = data.get("dependencies", {})
        dev_dependencies = data.get("devDependencies", {})
    
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        pass
    
    return dependencies, dev_dependencies


def find_js_dependency_files(repo_path: Path) -> Dict[str, Tuple[Dict[str, str], Dict[str, str]]]:
    """
    Find all package.json files in the repository.
    
    Args:
        repo_path: Path to the repository
        
    Returns:
        Dictionary mapping file paths to (dependencies, devDependencies) tuples
    """
    dependency_files = {}
    
    for pkg_file in repo_path.glob("**/package.json"):
        deps, dev_deps = parse_package_json(pkg_file)
        if deps or dev_deps:
            dependency_files[str(pkg_file.relative_to(repo_path))] = (deps, dev_deps)
    
    return dependency_files


def extract_imports_from_js_file(file_path: Path) -> Set[str]:
    """
    Extract imported packages from a JS/TS file.
    
    Args:
        file_path: Path to the JS/TS file
        
    Returns:
        Set of imported package names
    """
    imports = set()
    
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
        
        # Find import statements
        import_patterns = [
            r"import\s+.*from\s+['\"]([^'\"]+)['\"]",  # import X from 'package'
            r"import\s+['\"]([^'\"]+)['\"]",  # import 'package'
            r"require\s*\(\s*['\"]([^'\"]+)['\"]\s*\)",  # require('package')
            r"require\.resolve\s*\(\s*['\"]([^'\"]+)['\"]\s*\)",  # require.resolve('package')
        ]
        
        for pattern in import_patterns:
            matches = re.findall(pattern, content)
            for match in matches:
                # Extract package name (remove path components after package name)
                package_name = match.split('/')[0]
                # Handle scoped packages (@org/package)
                if package_name.startswith('@'):
                    parts = match.split('/')
                    if len(parts) >= 2:
                        package_name = f"{parts[0]}/{parts[1]}"
                imports.add(package_name)
    
    except (OSError, UnicodeDecodeError):
        pass
    
    return imports


def find_used_js_packages(repo_path: Path, js_files: List[Path]) -> Set[str]:
    """
    Find all packages imported in JS/TS files.
    
    Args:
        repo_path: Path to the repository
        js_files: List of JS/TS file paths (relative to repo)
        
    Returns:
        Set of used package names
    """
    used_packages = set()
    
    for file_path in js_files:
        full_path = repo_path / file_path
        imports = extract_imports_from_js_file(full_path)
        used_packages.update(imports)
    
    return used_packages


def analyze_js_dependencies(
    repo_path: Path,
    js_files: List[Path]
) -> List[UnusedDependency]:
    """
    Analyze JS dependencies and find unused ones.
    
    Args:
        repo_path: Path to the repository
        js_files: List of JS/TS file paths (relative to repo)
        
    Returns:
        List of UnusedDependency objects
    """
    # Find dependency files
    dependency_files = find_js_dependency_files(repo_path)
    
    if not dependency_files:
        return []
    
    # Find used packages
    used_packages = find_used_js_packages(repo_path, js_files)
    
    # Build tools that are often used via config files, not imports
    build_tools = {
        "jest", "mocha", "chai", "sinon", "cypress", "playwright",
        "eslint", "prettier", "stylelint", "husky", "lint-staged",
        "webpack", "vite", "rollup", "parcel", "esbuild",
        "typescript", "babel", "ts-node", "tsc",
        "nodemon", "pm2", "forever",
        "ava", "jasmine", "karma",
    }
    
    unused_dependencies = []
    
    for dep_file, (deps, dev_deps) in dependency_files.items():
        # Check regular dependencies
        for package_name, version in deps.items():
            # Check if package is used
            if package_name not in used_packages:
                unused_dependencies.append(UnusedDependency(
                    name=package_name,
                    declared_in=dep_file,
                    version=version,
                    decay_score=0,  # Will be calculated by scorer
                    explanation=f"Declared in {dep_file} but no import found in any scanned file."
                ))
        
        # Check devDependencies (with special handling for build tools)
        for package_name, version in dev_deps.items():
            # Skip build/test tools that are often used via config
            if package_name in build_tools:
                continue
            
            # Check if package is used
            if package_name not in used_packages:
                unused_dependencies.append(UnusedDependency(
                    name=package_name,
                    declared_in=dep_file + " (devDependencies)",
                    version=version,
                    decay_score=0,  # Will be calculated by scorer
                    explanation=f"Declared in {dep_file} (devDependencies) but no import found in any scanned file."
                ))
    
    return unused_dependencies


def find_unused_js_dependencies(
    repo_path: Path,
    js_files: List[Path]
) -> List[UnusedDependency]:
    """
    Convenience function to find unused JS dependencies.
    
    Args:
        repo_path: Path to the repository
        js_files: List of JS/TS file paths (relative to repo)
        
    Returns:
        List of UnusedDependency objects
    """
    return analyze_js_dependencies(repo_path, js_files)