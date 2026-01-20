"""
Automated API Test Suite for Codebase Explainer
Run with: pytest test_api.py -v
"""
import requests
import time

BASE_URL = "http://localhost:8000"

# Test repo - small public repo for quick testing
TEST_REPO_URL = "https://github.com/kelseyhightower/nocode"


def test_health_check():
    """Test the health check endpoint."""
    print("\n🔍 Testing: Health Check")
    response = requests.get(f"{BASE_URL}/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    print(f"✅ Health check passed: {data['message']}")
    return True


def test_list_repositories_empty():
    """Test listing repositories when empty."""
    print("\n🔍 Testing: List Repositories (initially)")
    response = requests.get(f"{BASE_URL}/api/repositories")
    assert response.status_code == 200
    data = response.json()
    assert "repositories" in data
    print(f"✅ List repos passed: Found {len(data['repositories'])} repositories")
    return data["repositories"]


def test_analyze_repository():
    """Test analyzing a new repository."""
    print(f"\n🔍 Testing: Analyze Repository ({TEST_REPO_URL})")
    print("   This may take a moment...")
    
    response = requests.post(
        f"{BASE_URL}/api/repositories",
        json={"url": TEST_REPO_URL}
    )
    
    assert response.status_code == 200, f"Failed: {response.text}"
    data = response.json()
    
    assert "repository" in data
    repo = data["repository"]
    assert repo["name"] is not None
    assert repo["url"] == TEST_REPO_URL
    
    print(f"✅ Analyze repo passed!")
    print(f"   - Name: {repo['name']}")
    print(f"   - Language: {repo.get('language', 'N/A')}")
    print(f"   - Files: {repo.get('total_files', 0)}")
    print(f"   - Lines: {repo.get('total_lines', 0)}")
    
    return repo["id"]


def test_get_repository(repo_id: int):
    """Test getting repository details."""
    print(f"\n🔍 Testing: Get Repository Details (ID: {repo_id})")
    
    response = requests.get(f"{BASE_URL}/api/repositories/{repo_id}")
    assert response.status_code == 200
    data = response.json()
    
    assert "repository" in data
    assert "files" in data
    assert "dependencies" in data
    assert "language_stats" in data
    
    print(f"✅ Get repo details passed!")
    print(f"   - Files: {len(data['files'])}")
    print(f"   - Dependencies: {len(data['dependencies'])}")
    print(f"   - Languages: {[s['language'] for s in data['language_stats']]}")
    
    return data["files"]


def test_get_file_details(repo_id: int, file_id: int):
    """Test getting file details with code entities."""
    print(f"\n🔍 Testing: Get File Details (Repo: {repo_id}, File: {file_id})")
    
    response = requests.get(f"{BASE_URL}/api/repositories/{repo_id}/files/{file_id}")
    assert response.status_code == 200
    data = response.json()
    
    assert "file" in data
    assert "entities" in data
    
    file_info = data["file"]
    print(f"✅ Get file details passed!")
    print(f"   - Path: {file_info['path']}")
    print(f"   - Language: {file_info['language']}")
    print(f"   - Lines: {file_info['line_count']}")
    print(f"   - Entities: {len(data['entities'])}")
    
    return True


def test_search_code(query: str = "README"):
    """Test searching for code entities."""
    print(f"\n🔍 Testing: Search Code (query: '{query}')")
    
    response = requests.get(f"{BASE_URL}/api/search", params={"q": query})
    assert response.status_code == 200
    data = response.json()
    
    assert "results" in data
    print(f"✅ Search passed: Found {len(data['results'])} results")
    
    for result in data["results"][:3]:
        print(f"   - {result['name']} ({result['entity_type']}) in {result['file_path']}")
    
    return data["results"]


def test_search_invalid():
    """Test search with invalid query (too short)."""
    print("\n🔍 Testing: Search with Invalid Query")
    
    response = requests.get(f"{BASE_URL}/api/search", params={"q": "a"})
    assert response.status_code == 400
    print("✅ Invalid search rejected correctly")
    return True


def test_get_nonexistent_repo():
    """Test getting a repository that doesn't exist."""
    print("\n🔍 Testing: Get Non-existent Repository")
    
    response = requests.get(f"{BASE_URL}/api/repositories/99999")
    assert response.status_code == 404
    print("✅ Non-existent repo returns 404 correctly")
    return True


def test_delete_repository(repo_id: int):
    """Test deleting a repository."""
    print(f"\n🔍 Testing: Delete Repository (ID: {repo_id})")
    
    response = requests.delete(f"{BASE_URL}/api/repositories/{repo_id}")
    assert response.status_code == 200
    data = response.json()
    assert "message" in data
    print(f"✅ Delete repo passed: {data['message']}")
    
    # Verify it's deleted
    response = requests.get(f"{BASE_URL}/api/repositories/{repo_id}")
    assert response.status_code == 404
    print("✅ Verified: Repository no longer exists")
    
    return True


def run_all_tests():
    """Run all API tests in sequence."""
    print("=" * 60)
    print("🚀 CODEBASE EXPLAINER API TEST SUITE")
    print("=" * 60)
    print(f"Base URL: {BASE_URL}")
    print(f"Test Repo: {TEST_REPO_URL}")
    print("=" * 60)
    
    try:
        # Test health
        test_health_check()
        
        # Test list (might have existing repos)
        existing_repos = test_list_repositories_empty()
        
        # Test analyze
        repo_id = test_analyze_repository()
        
        # Test get repo details
        files = test_get_repository(repo_id)
        
        # Test get file details (if we have files)
        if files:
            test_get_file_details(repo_id, files[0]["id"])
        
        # Test search
        test_search_code("main")
        
        # Test invalid search
        test_search_invalid()
        
        # Test 404
        test_get_nonexistent_repo()
        
        # Test delete
        test_delete_repository(repo_id)
        
        print("\n" + "=" * 60)
        print("🎉 ALL TESTS PASSED!")
        print("=" * 60)
        
    except AssertionError as e:
        print(f"\n❌ TEST FAILED: {e}")
        raise
    except requests.exceptions.ConnectionError:
        print(f"\n❌ CONNECTION ERROR: Is the server running at {BASE_URL}?")
        print("   Start the server with: python app.py")
        raise


if __name__ == "__main__":
    run_all_tests()
