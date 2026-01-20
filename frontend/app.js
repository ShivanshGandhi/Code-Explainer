// API Configuration
const API_BASE = 'http://localhost:8000';

// State
let currentRepoId = null;
let repositories = [];

// DOM Elements
const elements = {
    repoList: document.getElementById('repoList'),
    welcomeView: document.getElementById('welcomeView'),
    repoView: document.getElementById('repoView'),
    searchView: document.getElementById('searchView'),
    addModal: document.getElementById('addModal'),
    fileModal: document.getElementById('fileModal'),
    toast: document.getElementById('toast'),
    searchInput: document.getElementById('searchInput'),
    repoUrl: document.getElementById('repoUrl'),
    addError: document.getElementById('addError'),
    submitText: document.getElementById('submitText'),
    submitLoading: document.getElementById('submitLoading'),
};

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    loadRepositories();
    setupEventListeners();
});

// Event Listeners
function setupEventListeners() {
    // Add repo buttons
    document.getElementById('addRepoBtn').addEventListener('click', openAddModal);
    document.getElementById('welcomeAddBtn').addEventListener('click', openAddModal);

    // Modal controls
    document.getElementById('closeAddModal').addEventListener('click', closeAddModal);
    document.getElementById('closeModal').addEventListener('click', closeFileModal);
    document.getElementById('submitRepo').addEventListener('click', submitRepository);

    // Search
    document.getElementById('searchBtn').addEventListener('click', performSearch);
    elements.searchInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') performSearch();
    });

    // Delete repo
    document.getElementById('deleteRepoBtn').addEventListener('click', deleteCurrentRepo);

    // Close modals on backdrop click
    elements.addModal.addEventListener('click', (e) => {
        if (e.target === elements.addModal) closeAddModal();
    });
    elements.fileModal.addEventListener('click', (e) => {
        if (e.target === elements.fileModal) closeFileModal();
    });

    // Enter key in URL input
    elements.repoUrl.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') submitRepository();
    });
}

// API Functions
async function apiRequest(endpoint, options = {}) {
    try {
        const response = await fetch(`${API_BASE}${endpoint}`, {
            headers: { 'Content-Type': 'application/json' },
            ...options
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || 'API request failed');
        }

        return data;
    } catch (error) {
        console.error('API Error:', error);
        throw error;
    }
}

// Load Repositories
async function loadRepositories() {
    try {
        elements.repoList.innerHTML = '<div class="loading">Loading...</div>';
        const data = await apiRequest('/api/repositories');
        repositories = data.repositories;
        renderRepoList();
    } catch (error) {
        elements.repoList.innerHTML = '<div class="loading">Failed to load repositories</div>';
        showToast('Failed to load repositories', 'error');
    }
}

// Render Repository List
function renderRepoList() {
    if (repositories.length === 0) {
        elements.repoList.innerHTML = '<div class="loading">No repositories yet</div>';
        return;
    }

    elements.repoList.innerHTML = repositories.map(repo => `
        <div class="repo-item ${repo.id === currentRepoId ? 'active' : ''}" 
             onclick="selectRepository(${repo.id})">
            <div class="repo-item-name">${escapeHtml(repo.name)}</div>
            <div class="repo-item-meta">
                <span>${repo.language || 'Unknown'}</span>
                <span>${repo.total_files} files</span>
            </div>
        </div>
    `).join('');
}

// Select Repository
async function selectRepository(repoId) {
    try {
        currentRepoId = repoId;
        renderRepoList();

        const data = await apiRequest(`/api/repositories/${repoId}`);
        renderRepoDetails(data);

        elements.welcomeView.classList.add('hidden');
        elements.searchView.classList.add('hidden');
        elements.repoView.classList.remove('hidden');
    } catch (error) {
        showToast('Failed to load repository', 'error');
    }
}

// Render Repository Details
function renderRepoDetails(data) {
    const { repository, files, dependencies, language_stats } = data;

    document.getElementById('repoName').textContent = repository.name;
    document.getElementById('repoDescription').textContent = repository.description || 'No description';
    document.getElementById('repoLanguage').textContent = repository.language || 'Unknown';
    document.getElementById('repoFiles').textContent = repository.total_files;
    document.getElementById('repoLines').textContent = formatNumber(repository.total_lines);

    // Language Stats
    const langColors = {
        'Python': 'lang-python',
        'JavaScript': 'lang-javascript',
        'TypeScript': 'lang-typescript',
        'Java': 'lang-java',
        'Go': 'lang-go',
        'Rust': 'lang-rust',
        'HTML': 'lang-html',
        'CSS': 'lang-css',
        'Markdown': 'lang-markdown'
    };

    document.getElementById('langStats').innerHTML = language_stats.map(stat => `
        <div class="lang-item">
            <div class="lang-dot ${langColors[stat.language] || 'lang-default'}"></div>
            <span>${stat.language}</span>
            <span style="color: var(--text-secondary)">${stat.file_count} files, ${formatNumber(stat.lines)} lines</span>
        </div>
    `).join('');

    // Dependencies
    if (dependencies.length > 0) {
        document.getElementById('dependencies').innerHTML = dependencies.map(dep => `
            <span class="dep-item">${dep.name}<span class="version">${dep.version}</span></span>
        `).join('');
    } else {
        document.getElementById('dependencies').innerHTML = '<span style="color: var(--text-secondary)">No dependencies detected</span>';
    }

    // Files
    const fileIcons = {
        '.py': '🐍', '.js': '📜', '.ts': '📘', '.html': '🌐', '.css': '🎨',
        '.json': '📋', '.md': '📝', '.go': '🔵', '.rs': '🦀', '.java': '☕'
    };

    document.getElementById('fileList').innerHTML = files.map(file => `
        <div class="file-item" onclick="openFile(${repository.id}, ${file.id})">
            <div class="file-info">
                <span class="file-icon">${fileIcons[file.extension] || '📄'}</span>
                <span class="file-path">${escapeHtml(file.path)}</span>
            </div>
            <div class="file-meta">
                <span>${file.language}</span>
                <span>${file.line_count} lines</span>
            </div>
        </div>
    `).join('');
}

// Open File Modal
let currentFileId = null;

async function openFile(repoId, fileId) {
    try {
        currentFileId = fileId;
        const data = await apiRequest(`/api/repositories/${repoId}/files/${fileId}`);
        const { file, entities } = data;

        document.getElementById('fileName').textContent = file.path;
        document.getElementById('fileLang').textContent = file.language;
        document.getElementById('fileLines').textContent = `${file.line_count} lines`;

        // Entities with expandable code
        if (entities.length > 0) {
            document.getElementById('entityList').innerHTML = entities.map(e => `
                <div class="entity-item-wrapper">
                    <div class="entity-item clickable" onclick="toggleEntityCode(${repoId}, ${fileId}, ${e.id}, this)">
                        <span class="entity-type ${e.entity_type}">${e.entity_type}</span>
                        <span class="entity-name">${escapeHtml(e.signature || e.name)}</span>
                        <span class="entity-lines">L${e.start_line}-${e.end_line}</span>
                        <span class="entity-toggle">▼</span>
                    </div>
                    <div class="entity-code-container hidden" id="entity-code-${e.id}">
                        <div class="entity-code-loading">Loading code...</div>
                    </div>
                </div>
            `).join('');
        } else {
            document.getElementById('entityList').innerHTML = '<span style="color: var(--text-secondary)">No entities detected</span>';
        }

        // Content
        document.getElementById('fileContent').textContent = file.content || 'No content available';

        elements.fileModal.classList.remove('hidden');
    } catch (error) {
        showToast('Failed to load file', 'error');
    }
}

// Toggle entity code dropdown
async function toggleEntityCode(repoId, fileId, entityId, element) {
    const container = document.getElementById(`entity-code-${entityId}`);
    const toggle = element.querySelector('.entity-toggle');

    if (container.classList.contains('hidden')) {
        // Expand
        container.classList.remove('hidden');
        toggle.textContent = '▲';

        // Check if already loaded
        if (container.querySelector('.entity-code-loading')) {
            try {
                const data = await apiRequest(`/api/repositories/${repoId}/files/${fileId}/entities/${entityId}`);
                const { entity, code } = data;

                container.innerHTML = `
                    <div class="entity-code-header">
                        <span class="entity-code-info">Lines ${entity.start_line} - ${entity.end_line}</span>
                        ${entity.github_url ? `<a href="${entity.github_url}" target="_blank" class="github-link">View on GitHub ↗</a>` : ''}
                    </div>
                    ${entity.docstring ? `<div class="entity-docstring">${escapeHtml(entity.docstring)}</div>` : ''}
                    <pre class="entity-code">${escapeHtml(code)}</pre>
                `;
            } catch (error) {
                container.innerHTML = '<div class="entity-code-error">Failed to load code</div>';
            }
        }
    } else {
        // Collapse
        container.classList.add('hidden');
        toggle.textContent = '▼';
    }
}

// Search
async function performSearch() {
    const query = elements.searchInput.value.trim();
    if (query.length < 2) {
        showToast('Search query must be at least 2 characters', 'error');
        return;
    }

    try {
        const data = await apiRequest(`/api/search?q=${encodeURIComponent(query)}`);

        elements.welcomeView.classList.add('hidden');
        elements.repoView.classList.add('hidden');
        elements.searchView.classList.remove('hidden');

        if (data.results.length === 0) {
            document.getElementById('searchResults').innerHTML =
                '<div class="loading">No results found</div>';
        } else {
            document.getElementById('searchResults').innerHTML = data.results.map(r => `
                <div class="search-item" onclick="selectRepository(${r.repo_id})">
                    <span class="entity-type ${r.entity_type}">${r.entity_type}</span>
                    <div class="search-item-info">
                        <h4>${escapeHtml(r.name)}</h4>
                        <p>${escapeHtml(r.file_path)} in ${escapeHtml(r.repo_name)}</p>
                    </div>
                </div>
            `).join('');
        }
    } catch (error) {
        showToast('Search failed', 'error');
    }
}

// Add Repository
function openAddModal() {
    elements.repoUrl.value = '';
    elements.addError.classList.add('hidden');
    elements.addModal.classList.remove('hidden');
    elements.repoUrl.focus();
}

function closeAddModal() {
    elements.addModal.classList.add('hidden');
}

async function submitRepository() {
    const url = elements.repoUrl.value.trim();

    if (!url) {
        showError('Please enter a repository URL');
        return;
    }

    if (!url.includes('github.com')) {
        showError('Please enter a valid GitHub URL');
        return;
    }

    setLoading(true);

    try {
        await apiRequest('/api/repositories', {
            method: 'POST',
            body: JSON.stringify({ url })
        });

        closeAddModal();
        showToast('Repository analyzed successfully!', 'success');
        await loadRepositories();

        // Select the newly added repo
        if (repositories.length > 0) {
            selectRepository(repositories[0].id);
        }
    } catch (error) {
        showError(error.message);
    } finally {
        setLoading(false);
    }
}

// Delete Repository
async function deleteCurrentRepo() {
    if (!currentRepoId) return;

    if (!confirm('Are you sure you want to delete this repository?')) return;

    try {
        await apiRequest(`/api/repositories/${currentRepoId}`, {
            method: 'DELETE'
        });

        showToast('Repository deleted', 'success');
        currentRepoId = null;
        elements.repoView.classList.add('hidden');
        elements.welcomeView.classList.remove('hidden');
        await loadRepositories();
    } catch (error) {
        showToast('Failed to delete repository', 'error');
    }
}

// File Modal
function closeFileModal() {
    elements.fileModal.classList.add('hidden');
}

// UI Helpers
function showError(message) {
    elements.addError.textContent = message;
    elements.addError.classList.remove('hidden');
}

function setLoading(loading) {
    elements.submitText.classList.toggle('hidden', loading);
    elements.submitLoading.classList.toggle('hidden', !loading);
}

function showToast(message, type = 'success') {
    elements.toast.textContent = message;
    elements.toast.className = `toast ${type}`;
    elements.toast.classList.remove('hidden');

    setTimeout(() => {
        elements.toast.classList.add('hidden');
    }, 3000);
}

function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function formatNumber(num) {
    if (!num) return '0';
    return num.toLocaleString();
}
