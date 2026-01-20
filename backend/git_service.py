import os
import shutil
import tempfile
import subprocess
from typing import Optional, Dict, Any
import re


def extract_repo_info(url: str) -> Dict[str, str]:
    """Extract repository information from URL."""
    # Handle various GitHub URL formats
    patterns = [
        r'github\.com/([^/]+)/([^/]+?)(?:\.git)?/?$',
        r'github\.com/([^/]+)/([^/]+?)(?:/.*)?$',
    ]
    
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return {
                'owner': match.group(1),
                'name': match.group(2).replace('.git', ''),
                'full_name': f"{match.group(1)}/{match.group(2).replace('.git', '')}"
            }
    
    # Fallback: extract name from URL
    name = url.rstrip('/').split('/')[-1].replace('.git', '')
    return {'owner': 'unknown', 'name': name, 'full_name': name}


def clone_repository(url: str, target_dir: Optional[str] = None) -> str:
    """Clone a repository to a temporary directory."""
    if target_dir is None:
        target_dir = tempfile.mkdtemp(prefix='codebase_')
    
    # Use shallow clone for faster cloning
    try:
        result = subprocess.run(
            ['git', 'clone', '--depth', '1', url, target_dir],
            capture_output=True,
            text=True,
            timeout=300  # 5 minute timeout
        )
        
        if result.returncode != 0:
            raise Exception(f"Git clone failed: {result.stderr}")
        
        return target_dir
    except subprocess.TimeoutExpired:
        raise Exception("Clone operation timed out (5 minutes)")
    except FileNotFoundError:
        raise Exception("Git is not installed or not in PATH")


def get_repo_description(repo_path: str) -> str:
    """Try to get repository description from README."""
    readme_files = ['README.md', 'readme.md', 'README.rst', 'README.txt', 'README']
    
    for readme in readme_files:
        readme_path = os.path.join(repo_path, readme)
        if os.path.exists(readme_path):
            try:
                with open(readme_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                    # Get first meaningful paragraph
                    lines = content.split('\n')
                    description_lines = []
                    for line in lines:
                        line = line.strip()
                        # Skip headers and badges
                        if line.startswith('#') or line.startswith('!') or line.startswith('['):
                            continue
                        if line:
                            description_lines.append(line)
                            if len(' '.join(description_lines)) > 200:
                                break
                    return ' '.join(description_lines)[:500]
            except Exception:
                pass
    
    return ''


def cleanup_repo(repo_path: str):
    """Remove cloned repository directory."""
    if repo_path and os.path.exists(repo_path):
        try:
            shutil.rmtree(repo_path)
        except Exception as e:
            print(f"Warning: Could not cleanup {repo_path}: {e}")
