import os
import re
import ast
from typing import Dict, List, Any

# File extensions to analyze
CODE_EXTENSIONS = {
    '.py': 'Python',
    '.js': 'JavaScript',
    '.ts': 'TypeScript',
    '.jsx': 'JavaScript',
    '.tsx': 'TypeScript',
    '.java': 'Java',
    '.go': 'Go',
    '.rs': 'Rust',
    '.rb': 'Ruby',
    '.php': 'PHP',
    '.c': 'C',
    '.cpp': 'C++',
    '.h': 'C/C++ Header',
    '.cs': 'C#',
    '.swift': 'Swift',
    '.kt': 'Kotlin',
    '.scala': 'Scala',
    '.vue': 'Vue',
    '.html': 'HTML',
    '.css': 'CSS',
    '.scss': 'SCSS',
    '.md': 'Markdown',
    '.json': 'JSON',
    '.yaml': 'YAML',
    '.yml': 'YAML',
    '.sh': 'Shell',
    '.sql': 'SQL',
}

# Directories to skip
SKIP_DIRS = {
    'node_modules', '.git', '__pycache__', '.venv', 'venv', 
    'env', '.env', 'dist', 'build', '.next', '.cache',
    'coverage', '.idea', '.vscode', 'vendor', 'target'
}

# Files to skip
SKIP_FILES = {
    '.gitignore', '.DS_Store', 'package-lock.json', 'yarn.lock',
    'Thumbs.db', '.env', '.env.local'
}


def get_file_language(filename: str) -> str:
    """Get the programming language based on file extension."""
    ext = os.path.splitext(filename)[1].lower()
    return CODE_EXTENSIONS.get(ext, 'Unknown')


def count_lines(content: str) -> int:
    """Count non-empty lines in content."""
    return len([line for line in content.split('\n') if line.strip()])


def parse_python_file(content: str) -> List[Dict[str, Any]]:
    """Parse Python file to extract functions and classes."""
    entities = []
    try:
        tree = ast.parse(content)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
                docstring = ast.get_docstring(node) or ''
                args = ', '.join(arg.arg for arg in node.args.args)
                entities.append({
                    'entity_type': 'function',
                    'name': node.name,
                    'start_line': node.lineno,
                    'end_line': node.end_lineno,
                    'signature': f"def {node.name}({args})",
                    'docstring': docstring[:500] if docstring else None
                })
            elif isinstance(node, ast.ClassDef):
                docstring = ast.get_docstring(node) or ''
                bases = ', '.join(
                    getattr(base, 'id', str(base)) for base in node.bases
                )
                entities.append({
                    'entity_type': 'class',
                    'name': node.name,
                    'start_line': node.lineno,
                    'end_line': node.end_lineno,
                    'signature': f"class {node.name}({bases})" if bases else f"class {node.name}",
                    'docstring': docstring[:500] if docstring else None
                })
    except SyntaxError:
        pass  # Skip files with syntax errors
    return entities


def parse_js_ts_file(content: str) -> List[Dict[str, Any]]:
    """Parse JavaScript/TypeScript file to extract functions and classes."""
    entities = []
    lines = content.split('\n')
    
    # Function patterns
    func_patterns = [
        r'(?:export\s+)?(?:async\s+)?function\s+(\w+)\s*\([^)]*\)',
        r'(?:export\s+)?const\s+(\w+)\s*=\s*(?:async\s+)?\([^)]*\)\s*=>',
        r'(?:export\s+)?const\s+(\w+)\s*=\s*(?:async\s+)?function',
    ]
    
    # Class pattern
    class_pattern = r'(?:export\s+)?class\s+(\w+)(?:\s+extends\s+\w+)?'
    
    for i, line in enumerate(lines, 1):
        # Check for functions
        for pattern in func_patterns:
            match = re.search(pattern, line)
            if match:
                entities.append({
                    'entity_type': 'function',
                    'name': match.group(1),
                    'start_line': i,
                    'end_line': i,
                    'signature': line.strip()[:100],
                    'docstring': None
                })
                break
        
        # Check for classes
        class_match = re.search(class_pattern, line)
        if class_match:
            entities.append({
                'entity_type': 'class',
                'name': class_match.group(1),
                'start_line': i,
                'end_line': i,
                'signature': line.strip()[:100],
                'docstring': None
            })
    
    return entities


def parse_file(filepath: str, content: str) -> List[Dict[str, Any]]:
    """Parse a file and extract code entities."""
    ext = os.path.splitext(filepath)[1].lower()
    
    if ext == '.py':
        return parse_python_file(content)
    elif ext in ['.js', '.ts', '.jsx', '.tsx']:
        return parse_js_ts_file(content)
    
    return []


def analyze_directory(repo_path: str) -> Dict[str, Any]:
    """Analyze all files in a directory."""
    files_data = []
    total_lines = 0
    language_stats = {}
    
    for root, dirs, files in os.walk(repo_path):
        # Skip unwanted directories
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        
        for filename in files:
            if filename in SKIP_FILES:
                continue
            
            filepath = os.path.join(root, filename)
            relative_path = os.path.relpath(filepath, repo_path)
            ext = os.path.splitext(filename)[1].lower()
            
            # Skip non-code files
            if ext not in CODE_EXTENSIONS:
                continue
            
            try:
                with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                
                language = get_file_language(filename)
                line_count = count_lines(content)
                file_size = os.path.getsize(filepath)
                entities = parse_file(filepath, content)
                
                files_data.append({
                    'path': relative_path,
                    'filename': filename,
                    'extension': ext,
                    'language': language,
                    'line_count': line_count,
                    'size_bytes': file_size,
                    'content': content[:10000],  # Limit stored content
                    'entities': entities
                })
                
                total_lines += line_count
                language_stats[language] = language_stats.get(language, 0) + line_count
                
            except Exception as e:
                print(f"Error processing {filepath}: {e}")
    
    # Determine primary language
    primary_language = max(language_stats, key=language_stats.get) if language_stats else 'Unknown'
    
    return {
        'files': files_data,
        'total_files': len(files_data),
        'total_lines': total_lines,
        'primary_language': primary_language,
        'language_stats': language_stats
    }


def parse_dependencies(repo_path: str) -> List[Dict[str, str]]:
    """Parse dependency files to extract dependencies."""
    dependencies = []
    
    # Python requirements.txt
    req_path = os.path.join(repo_path, 'requirements.txt')
    if os.path.exists(req_path):
        try:
            with open(req_path, 'r') as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#'):
                        match = re.match(r'^([a-zA-Z0-9_-]+)(?:([>=<]+.*))?', line)
                        if match:
                            dependencies.append({
                                'name': match.group(1),
                                'version': match.group(2) or '',
                                'dep_type': 'python'
                            })
        except Exception:
            pass
    
    # package.json
    pkg_path = os.path.join(repo_path, 'package.json')
    if os.path.exists(pkg_path):
        try:
            import json
            with open(pkg_path, 'r') as f:
                pkg = json.load(f)
            
            for dep_type in ['dependencies', 'devDependencies']:
                if dep_type in pkg:
                    for name, version in pkg[dep_type].items():
                        dependencies.append({
                            'name': name,
                            'version': version,
                            'dep_type': 'npm'
                        })
        except Exception:
            pass
    
    return dependencies
