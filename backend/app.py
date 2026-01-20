from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List
from database import init_db, get_db
from parser import analyze_directory, parse_dependencies
from git_service import clone_repository, extract_repo_info, get_repo_description, cleanup_repo

app = FastAPI(title="Codebase Explainer API", version="1.0.0")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize database on startup
@app.on_event("startup")
def startup():
    init_db()


# Pydantic models
class RepoRequest(BaseModel):
    url: str


class RepoResponse(BaseModel):
    id: int
    name: str
    url: str
    description: Optional[str]
    language: Optional[str]
    total_files: int
    total_lines: int


# Health check
@app.get("/api/health")
def health_check():
    return {"status": "ok", "message": "Codebase Explainer API is running"}


# List all repositories
@app.get("/api/repositories")
def list_repositories():
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT id, name, url, description, language, analyzed_at, 
                   total_files, total_lines 
            FROM repositories 
            ORDER BY analyzed_at DESC
            
        ''')
        repos = [dict(row) for row in cursor.fetchall()]
    return {"repositories": repos}


# Analyze a new repository
@app.post("/api/repositories")
def analyze_repository(request: RepoRequest):
    repo_url = request.url
    
    if not repo_url:
        raise HTTPException(status_code=400, detail="Repository URL is required")
    
    repo_path = None
    try:
        # Extract repo info
        repo_info = extract_repo_info(repo_url)
        
        # Clone repository
        repo_path = clone_repository(repo_url)
        
        # Get description from README
        description = get_repo_description(repo_path)
        
        # Analyze codebase
        analysis = analyze_directory(repo_path)
        
        # Parse dependencies
        dependencies = parse_dependencies(repo_path)
        
        # Store in database
        with get_db() as conn:
            cursor = conn.cursor()
            
            # Check if repo already exists
            cursor.execute('SELECT id FROM repositories WHERE url = ?', (repo_url,))
            existing = cursor.fetchone()
            
            if existing:
                repo_id = existing['id']
                cursor.execute('''
                    UPDATE repositories 
                    SET name=?, description=?, language=?, total_files=?, 
                        total_lines=?, analyzed_at=CURRENT_TIMESTAMP
                    WHERE id=?
                ''', (repo_info['name'], description, analysis['primary_language'],
                      analysis['total_files'], analysis['total_lines'], repo_id))
                
                cursor.execute('DELETE FROM files WHERE repo_id = ?', (repo_id,))
                cursor.execute('DELETE FROM dependencies WHERE repo_id = ?', (repo_id,))
            else:
                cursor.execute('''
                    INSERT INTO repositories (name, url, description, language, total_files, total_lines)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (repo_info['name'], repo_url, description, analysis['primary_language'],
                      analysis['total_files'], analysis['total_lines']))
                repo_id = cursor.lastrowid
            
            # Insert files and entities
            for file_data in analysis['files']:
                cursor.execute('''
                    INSERT INTO files (repo_id, path, filename, extension, language, 
                                       line_count, size_bytes, content)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ''', (repo_id, file_data['path'], file_data['filename'],
                      file_data['extension'], file_data['language'],
                      file_data['line_count'], file_data['size_bytes'],
                      file_data['content']))
                file_id = cursor.lastrowid
                
                for entity in file_data.get('entities', []):
                    cursor.execute('''
                        INSERT INTO code_entities (file_id, entity_type, name, 
                                                   start_line, end_line, signature, docstring)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    ''', (file_id, entity['entity_type'], entity['name'],
                          entity['start_line'], entity['end_line'],
                          entity['signature'], entity['docstring']))
            
            for dep in dependencies:
                cursor.execute('''
                    INSERT INTO dependencies (repo_id, name, version, dep_type)
                    VALUES (?, ?, ?, ?)
                ''', (repo_id, dep['name'], dep['version'], dep['dep_type']))
        
        return {
            "message": "Repository analyzed successfully",
            "repository": {
                "id": repo_id,
                "name": repo_info['name'],
                "url": repo_url,
                "description": description,
                "language": analysis['primary_language'],
                "total_files": analysis['total_files'],
                "total_lines": analysis['total_lines'],
                "language_stats": analysis['language_stats']
            }
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if repo_path:
            cleanup_repo(repo_path)


# Get repository details
@app.get("/api/repositories/{repo_id}")
def get_repository(repo_id: int):
    with get_db() as conn:
        cursor = conn.cursor()
        
        cursor.execute('SELECT * FROM repositories WHERE id = ?', (repo_id,))
        repo = cursor.fetchone()
        
        if not repo:
            raise HTTPException(status_code=404, detail="Repository not found")
        
        cursor.execute('''
            SELECT id, path, filename, extension, language, line_count, size_bytes
            FROM files WHERE repo_id = ?
            ORDER BY path
        ''', (repo_id,))
        files = [dict(row) for row in cursor.fetchall()]
        
        cursor.execute('SELECT name, version, dep_type FROM dependencies WHERE repo_id = ?', (repo_id,))
        dependencies = [dict(row) for row in cursor.fetchall()]
        
        cursor.execute('''
            SELECT language, SUM(line_count) as lines, COUNT(*) as file_count
            FROM files WHERE repo_id = ?
            GROUP BY language
            ORDER BY lines DESC
        ''', (repo_id,))
        language_stats = [dict(row) for row in cursor.fetchall()]
        
    return {
        "repository": dict(repo),
        "files": files,
        "dependencies": dependencies,
        "language_stats": language_stats
    }


# Get file details
@app.get("/api/repositories/{repo_id}/files/{file_id}")
def get_file_details(repo_id: int, file_id: int):
    with get_db() as conn:
        cursor = conn.cursor()
        
        cursor.execute('SELECT * FROM files WHERE id = ? AND repo_id = ?', (file_id, repo_id))
        file = cursor.fetchone()
        
        if not file:
            raise HTTPException(status_code=404, detail="File not found")
        
        cursor.execute('''
            SELECT id, entity_type, name, start_line, end_line, signature, docstring
            FROM code_entities WHERE file_id = ?
            ORDER BY start_line
        ''', (file_id,))
        entities = [dict(row) for row in cursor.fetchall()]
        
    return {"file": dict(file), "entities": entities}


# Delete repository
@app.delete("/api/repositories/{repo_id}")
def delete_repository(repo_id: int):
    with get_db() as conn:
        cursor = conn.cursor()
        
        cursor.execute('SELECT id FROM repositories WHERE id = ?', (repo_id,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="Repository not found")
        
        cursor.execute('DELETE FROM repositories WHERE id = ?', (repo_id,))
    
    return {"message": "Repository deleted successfully"}


# Search code entities
@app.get("/api/search")
def search_code(q: str, type: Optional[str] = None):
    if len(q) < 2:
        raise HTTPException(status_code=400, detail="Query must be at least 2 characters")
    
    with get_db() as conn:
        cursor = conn.cursor()
        
        sql = '''
            SELECT 
                ce.name, ce.entity_type, ce.signature, ce.docstring,
                f.path as file_path, f.filename,
                r.name as repo_name, r.id as repo_id
            FROM code_entities ce
            JOIN files f ON ce.file_id = f.id
            JOIN repositories r ON f.repo_id = r.id
            WHERE ce.name LIKE ?
        '''
        params = [f'%{q}%']
        
        if type:
            sql += ' AND ce.entity_type = ?'
            params.append(type)
        
        sql += ' ORDER BY ce.name LIMIT 50'
        
        cursor.execute(sql, params)
        results = [dict(row) for row in cursor.fetchall()]
    
    return {"results": results}


# Get code for a specific entity
@app.get("/api/repositories/{repo_id}/files/{file_id}/entities/{entity_id}")
def get_entity_code(repo_id: int, file_id: int, entity_id: int):
    """Get the actual code for a specific function or class."""
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Get the entity
        cursor.execute('''
            SELECT ce.*, f.content, f.path, r.url
            FROM code_entities ce
            JOIN files f ON ce.file_id = f.id
            JOIN repositories r ON f.repo_id = r.id
            WHERE ce.id = ? AND f.id = ? AND f.repo_id = ?
        ''', (entity_id, file_id, repo_id))
        
        result = cursor.fetchone()
        
        if not result:
            raise HTTPException(status_code=404, detail="Entity not found")
        
        result = dict(result)
        content = result.get('content', '')
        start_line = result.get('start_line', 1)
        end_line = result.get('end_line', start_line)
        
        # Extract the code for this entity
        lines = content.split('\n')
        # Adjust for 0-based index
        start_idx = max(0, start_line - 1)
        end_idx = min(len(lines), end_line)
        entity_code = '\n'.join(lines[start_idx:end_idx])
        
        # Build GitHub URL for this entity
        repo_url = result.get('url', '')
        github_url = None
        if 'github.com' in repo_url:
            # Convert to blob URL with line numbers
            base_url = repo_url.rstrip('/').replace('.git', '')
            file_path = result.get('path', '')
            github_url = f"{base_url}/blob/main/{file_path}#L{start_line}-L{end_line}"
        
        return {
            "entity": {
                "id": entity_id,
                "name": result.get('name'),
                "entity_type": result.get('entity_type'),
                "signature": result.get('signature'),
                "docstring": result.get('docstring'),
                "start_line": start_line,
                "end_line": end_line,
                "file_path": result.get('path'),
                "github_url": github_url
            },
            "code": entity_code
        }













if __name__ == "__main__":
    import uvicorn
    uvicorn.run('app', host="0.0.0.0", port=8000,reload=True)
