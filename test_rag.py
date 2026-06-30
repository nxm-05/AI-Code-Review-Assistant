import asyncio
import shutil
from pathlib import Path
from rag_service import CodeVectorDB, chunk_python_code

# Mock codebase to test structural parsing and index upsert
MOCK_CODE = """
class DataPipeline:
    def __init__(self, source: str):
        self.source = source
        
    def process(self):
        print("Processing source data pipeline")
        return True

def run_standalone_job(config_path: str) -> None:
    # TODO: Add config validation
    pipeline = DataPipeline(source=config_path)
    pipeline.process()

# Module level execution code block
if __name__ == "__main__":
    run_standalone_job("config.json")
"""

async def test_workflow():
    print("=== Testing AST Chunker ===")
    chunks = chunk_python_code(MOCK_CODE, "pipeline.py")
    for idx, chunk in enumerate(chunks):
        print(f"Chunk {idx + 1} | Type: {chunk['metadata']['type']} | Start Line: {chunk['metadata']['start_line']}")
        print("-----")
        print(chunk["text"])
        print("==============================")
        
    # Check that we got at least one class, one function, and one module_level chunk
    chunk_types = [c["metadata"]["type"] for c in chunks]
    assert "class" in chunk_types, "Class chunking failed"
    assert "function" in chunk_types, "Function chunking failed"
    assert "module_level" in chunk_types, "Module level chunking failed"
    print("AST Chunker assertions passed!")

    print("\n=== Testing Vector Database Index & Query ===")
    # Define a temporary testing repo path
    test_repo_dir = Path("C:/Users/HP/.gemini/antigravity/scratch/ai_code_review_assistant/test_rag_repo")
    test_repo_dir.mkdir(parents=True, exist_ok=True)
    
    # Save mock file
    file_path = test_repo_dir / "pipeline.py"
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(MOCK_CODE)
        
    db = CodeVectorDB()
    test_repo_id = "test_repo_12345"
    
    try:
        # Index repository
        print("Indexing mock repository...")
        await db.index_repository(test_repo_id, str(test_repo_dir))
        
        # Query context
        print("\nQuerying: 'how does the pipeline process data?'")
        results = await db.query_context(test_repo_id, "how does the pipeline process data?", top_k=2)
        
        print(f"\nRetrieved {len(results)} contexts:")
        for idx, res in enumerate(results):
            print(f"Result {idx + 1}:")
            print(f"  File: {res['metadata']['file_path']}")
            print(f"  Type: {res['metadata']['type']}")
            print(f"  Start Line: {res['metadata']['start_line']}")
            print(f"  Code Segment:\n{res['text']}")
            print("-" * 30)
            
        assert len(results) > 0, "No results returned from query"
        print("VectorDB indexing and retrieval tests passed!")
        
    finally:
        # Clean up temporary directory
        if test_repo_dir.exists():
            shutil.rmtree(test_repo_dir)
            print("\nCleaned up temporary testing repository directory.")

if __name__ == "__main__":
    asyncio.run(test_workflow())
