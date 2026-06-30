import asyncio
import logging
import os
import ast
from pathlib import Path
from typing import List, Dict, Any, Optional

import chromadb
from sentence_transformers import SentenceTransformer

# -----------------------------------------------------------------------------
# Logger Configuration
# -----------------------------------------------------------------------------
logger = logging.getLogger("code_review_assistant.rag")
logger.setLevel(logging.INFO)

# -----------------------------------------------------------------------------
# Code Chunker
# -----------------------------------------------------------------------------
def chunk_python_code(file_content: str, file_path: str) -> List[Dict[str, Any]]:
    """
    Parses Python code and extracts structural chunks (classes, functions, and 
    module-level blocks) using the built-in Abstract Syntax Tree (AST).
    
    Each chunk contains:
    - 'text': The source code block
    - 'metadata': { 'file_path': str, 'start_line': int, 'type': str }
    """
    lines = file_content.splitlines()
    total_lines = len(lines)
    
    if not file_content.strip():
        return []

    try:
        tree = ast.parse(file_content)
    except Exception as e:
        logger.warning(f"AST parsing failed for file {file_path}. Falling back to single module-level chunk. Error: {e}")
        return [{
            "text": file_content,
            "metadata": {
                "file_path": file_path,
                "start_line": 1,
                "type": "module_level"
            }
        }]

    chunks: List[Dict[str, Any]] = []
    
    # Retrieve top-level structural definitions (classes and functions)
    structural_nodes = []
    for node in tree.body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            structural_nodes.append(node)
            
    # Sort nodes by their starting line number (1-indexed)
    structural_nodes.sort(key=lambda n: n.lineno)
    
    covered_ranges: List[tuple] = []
    
    for node in structural_nodes:
        start_line = node.lineno
        # AST lineno is 1-indexed. end_lineno was introduced in Python 3.8.
        end_line = getattr(node, "end_lineno", total_lines)
        covered_ranges.append((start_line, end_line))
        
        # Slicing lines (0-indexed to line numbers)
        node_text = "\n".join(lines[start_line - 1 : end_line])
        node_type = "class" if isinstance(node, ast.ClassDef) else "function"
        
        chunks.append({
            "text": node_text,
            "metadata": {
                "file_path": file_path,
                "start_line": start_line,
                "type": node_type
            }
        })
        
    # Extract code gaps (module-level logic outside functions and classes)
    current_line = 1
    for start_line, end_line in covered_ranges:
        if start_line > current_line:
            gap_text = "\n".join(lines[current_line - 1 : start_line - 1])
            if gap_text.strip():
                chunks.append({
                    "text": gap_text,
                    "metadata": {
                        "file_path": file_path,
                        "start_line": current_line,
                        "type": "module_level"
                    }
                })
        current_line = end_line + 1
        
    # Append trailing module-level blocks
    if current_line <= total_lines:
        gap_text = "\n".join(lines[current_line - 1 :])
        if gap_text.strip():
            chunks.append({
                "text": gap_text,
                "metadata": {
                    "file_path": file_path,
                    "start_line": current_line,
                    "type": "module_level"
                }
            })
            
    return chunks

# -----------------------------------------------------------------------------
# Vector Database Orchestrator
# -----------------------------------------------------------------------------
class CodeVectorDB:
    """
    Manages vector index storage and retrieval. Encapsulates Chromadb client
    and SentenceTransformers for embedding-driven semantic search.
    """
    _model: Optional[SentenceTransformer] = None
    _model_lock = asyncio.Lock()
    
    def __init__(self) -> None:
        # DB directory path inside the workspace
        self.db_dir = Path("C:/Users/HP/.gemini/antigravity/scratch/ai_code_review_assistant/chroma_db")
        self.db_dir.mkdir(parents=True, exist_ok=True)
        
        # Initialize Persistent Chroma DB client
        self.client = chromadb.PersistentClient(path=str(self.db_dir))
        
    @classmethod
    async def _get_model(cls) -> SentenceTransformer:
        """Asynchronously loads the sentence-transformers model in a thread-safe singleton pattern."""
        if cls._model is None:
            async with cls._model_lock:
                if cls._model is None:
                    logger.info("Initializing SentenceTransformer 'all-MiniLM-L6-v2' (downloading if not cached)...")
                    # Offload model loading to threadpool to avoid blocking loop
                    cls._model = await asyncio.to_thread(SentenceTransformer, "all-MiniLM-L6-v2")
                    logger.info("SentenceTransformer model loaded successfully.")
        return cls._model

    def _get_python_files_sync(self, repo_path: str) -> List[Path]:
        """Traverses the path synchronously to find all python files."""
        path = Path(repo_path)
        if not path.exists() or not path.is_dir():
            return []
        
        py_files = []
        for root, _, files in os.walk(path):
            # Skip hidden files and python dependency environments
            parts = Path(root).relative_to(path).parts
            if any(p.startswith(".") or p in ["venv", "env", "__pycache__", "node_modules"] for p in parts):
                continue
            for file in files:
                if file.endswith(".py"):
                    py_files.append(Path(root) / file)
        return py_files

    def _read_file_sync(self, path: Path) -> str:
        """Reads file text synchronously."""
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()

    async def index_repository(self, repo_id: str, repo_path: str) -> None:
        """
        Scans a repository for Python files, parses them into logical structural chunks,
        embeds each block, and stores them in a Chroma collection isolated by the repo_id.
        """
        logger.info(f"Indexing repository {repo_id} located at {repo_path}")
        
        # Gather all python files
        py_files = await asyncio.to_thread(self._get_python_files_sync, repo_path)
        if not py_files:
            logger.info(f"No python files found to index in repository {repo_id}.")
            return
            
        all_chunks: List[Dict[str, Any]] = []
        
        # Extract structural code chunks from each file
        for file_path in py_files:
            relative_path = str(file_path.relative_to(Path(repo_path)))
            
            # Read file safely in threadpool
            content = await asyncio.to_thread(self._read_file_sync, file_path)
            
            # Chunk file (AST parsing is fast, but we wrap in threadpool for safety)
            file_chunks = await asyncio.to_thread(chunk_python_code, content, relative_path)
            all_chunks.extend(file_chunks)
            
        if not all_chunks:
            logger.info(f"No code chunks extracted from repository {repo_id}.")
            return
            
        logger.info(f"Extracted {len(all_chunks)} code chunks. Preparing embeddings...")
        
        # Retrieve embedding model
        model = await self._get_model()
        
        # Prepare content lists for Chroma indexing
        texts = [chunk["text"] for chunk in all_chunks]
        metadatas = [chunk["metadata"] for chunk in all_chunks]
        
        # Chroma IDs must be unique strings
        ids = [f"{repo_id}_{meta['file_path']}_{meta['start_line']}_{idx}" for idx, meta in enumerate(metadatas)]
        
        # Generate embeddings in threadpool
        embeddings = await asyncio.to_thread(model.encode, texts)
        embeddings_list = [emb.tolist() for emb in embeddings]
        
        # Chroma collection names must start/end with alpha-numeric, be 3-63 chars, and contain lowercase/digits/hyphens/underscores
        collection_name = f"repo_{repo_id}"
        
        # Initialize and upsert to chroma database collection
        collection = await asyncio.to_thread(self.client.get_or_create_collection, name=collection_name)
        await asyncio.to_thread(
            collection.upsert,
            ids=ids,
            embeddings=embeddings_list,
            documents=texts,
            metadatas=metadatas
        )
        
        logger.info(f"Successfully indexed {len(all_chunks)} chunks for collection '{collection_name}' in ChromaDB.")

    async def query_context(self, repo_id: str, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        """
        Performs semantic similarity query on the isolated repository collection.
        Returns the top_k matching chunks with their text and metadata.
        """
        collection_name = f"repo_{repo_id}"
        logger.info(f"Querying ChromaDB collection '{collection_name}' with query: '{query}'")
        
        try:
            collection = await asyncio.to_thread(self.client.get_collection, name=collection_name)
        except Exception as e:
            logger.warning(f"ChromaDB collection '{collection_name}' not found: {e}")
            return []
            
        # Get embedding model
        model = await self._get_model()
        
        # Compute query embedding
        query_embedding = await asyncio.to_thread(model.encode, [query])
        query_emb_list = query_embedding[0].tolist()
        
        # Query database collection in threadpool
        results = await asyncio.to_thread(
            collection.query,
            query_embeddings=[query_emb_list],
            n_results=top_k
        )
        
        formatted_results: List[Dict[str, Any]] = []
        if results and results["documents"] and len(results["documents"]) > 0:
            docs = results["documents"][0]
            metas = results["metadatas"][0]
            for idx in range(len(docs)):
                formatted_results.append({
                    "text": docs[idx],
                    "metadata": metas[idx]
                })
                
        logger.info(f"Query completed. Found {len(formatted_results)} relevant contexts.")
        return formatted_results
