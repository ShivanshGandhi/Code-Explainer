import sqlite3
import os
from contextlib import contextmanager

DB_PATH = os.path.join(os.path.dirname(__file__), 'codebase.db')


def get_connection():
    """Create a database connection."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def get_db():
    """Context manager for database connections."""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """Initialize the database with required tables."""
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Repositories table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS repositories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                url TEXT UNIQUE NOT NULL,
                description TEXT,
                language TEXT,
                analyzed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                total_files INTEGER DEFAULT 0,
                total_lines INTEGER DEFAULT 0
            )
        ''')
        
        # Files table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_id INTEGER NOT NULL,
                path TEXT NOT NULL,
                filename TEXT NOT NULL,
                extension TEXT,
                language TEXT,
                line_count INTEGER DEFAULT 0,
                size_bytes INTEGER DEFAULT 0,
                content TEXT,
                summary TEXT,
                FOREIGN KEY (repo_id) REFERENCES repositories(id) ON DELETE CASCADE
            )
        ''')
        
        # Functions/Classes table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS code_entities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_id INTEGER NOT NULL,
                entity_type TEXT NOT NULL,
                name TEXT NOT NULL,
                start_line INTEGER,
                end_line INTEGER,
                signature TEXT,
                docstring TEXT,
                FOREIGN KEY (file_id) REFERENCES files(id) ON DELETE CASCADE
            )
        ''')
        
        # Dependencies table (external packages)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS dependencies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                version TEXT,
                dep_type TEXT,
                FOREIGN KEY (repo_id) REFERENCES repositories(id) ON DELETE CASCADE
            )
        ''')
        
        # =================================================================
        # NEW TABLES FOR GRAPH ANALYSIS
        # =================================================================
        
        # Call Graph table - Function/Method call relationships
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS call_graph (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                caller_entity_id INTEGER NOT NULL,
                callee_entity_id INTEGER NOT NULL,
                call_type TEXT,
                call_count INTEGER DEFAULT 1,
                FOREIGN KEY (caller_entity_id) REFERENCES code_entities(id) ON DELETE CASCADE,
                FOREIGN KEY (callee_entity_id) REFERENCES code_entities(id) ON DELETE CASCADE
            )
        ''')
        
        # File Dependencies table - Import/include relationships between files
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS file_dependencies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_file_id INTEGER NOT NULL,
                target_file_id INTEGER NOT NULL,
                dependency_type TEXT,
                symbol TEXT,
                FOREIGN KEY (source_file_id) REFERENCES files(id) ON DELETE CASCADE,
                FOREIGN KEY (target_file_id) REFERENCES files(id) ON DELETE CASCADE
            )
        ''')
        
        # Static Metrics table - Pre-computed static analysis metrics
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS static_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entity_id INTEGER,
                file_id INTEGER,
                metric_type TEXT NOT NULL,
                metric_value REAL,
                details TEXT,
                FOREIGN KEY (entity_id) REFERENCES code_entities(id) ON DELETE CASCADE,
                FOREIGN KEY (file_id) REFERENCES files(id) ON DELETE CASCADE
            )
        ''')
        
        # =================================================================
        # INDEXES
        # =================================================================
        
        # Existing indexes
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_files_repo ON files(repo_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_entities_file ON code_entities(file_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_deps_repo ON dependencies(repo_id)')
        
        # Call graph indexes
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_call_graph_caller ON call_graph(caller_entity_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_call_graph_callee ON call_graph(callee_entity_id)')
        
        # File dependencies indexes
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_file_deps_source ON file_dependencies(source_file_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_file_deps_target ON file_dependencies(target_file_id)')
        
        # Static metrics indexes
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_metrics_entity ON static_metrics(entity_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_metrics_file ON static_metrics(file_id)')
        
        print("Database initialized successfully!")


if __name__ == '__main__':
    init_db()
