import asyncio
import logging
import os
from pathlib import Path
from typing import Dict, Any, List, Optional, Literal
from schemas import FeedbackItem
from rag_service import CodeVectorDB

# Configure logger for worker module
logger = logging.getLogger("code_review_assistant")

# Global thread-safe in-memory job state store
# Keys are job_ids, values are dictionaries with job metadata and results
JOBS_STORE: Dict[str, Dict[str, Any]] = {}
JOBS_LOCK = asyncio.Lock()

# Initialize global CodeVectorDB orchestrator
vector_db = CodeVectorDB()

def _find_files_sync(repo_path: str) -> List[Path]:
    """Synchronous helper to list all files recursively inside the repo path."""
    path = Path(repo_path)
    if not path.exists() or not path.is_dir():
        return []
    
    file_list: List[Path] = []
    for root, _, files in os.walk(path):
        for file in files:
            file_list.append(Path(root) / file)
    return file_list

def _read_file_lines_sync(file_path: Path) -> List[str]:
    """Synchronous helper to read file lines safely, fallback to empty list on error."""
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            return f.readlines()
    except Exception as e:
        logger.error(f"Error reading file {file_path}: {e}")
        return []

def _generate_mock_feedback(file_path: Path, relative_path: str, lines: List[str]) -> List[FeedbackItem]:
    """Analyzes file contents to generate mock semantic feedback based on basic patterns."""
    feedback: List[FeedbackItem] = []
    
    # Analyze files based on file extension
    ext = file_path.suffix.lower()
    
    if ext == ".py":
        has_docstring_candidate = False
        for idx, line in enumerate(lines):
            line_num = idx + 1
            stripped = line.strip()
            
            # Wildcard import check
            if "import *" in stripped:
                feedback.append(FeedbackItem(
                    file_path=relative_path,
                    line_number=line_num,
                    severity="warning",
                    message="Avoid wildcard imports ('from module import *'). It makes namespace tracking difficult."
                ))
            
            # Bare except check
            if stripped.startswith("except:") or stripped.startswith("except :"):
                feedback.append(FeedbackItem(
                    file_path=relative_path,
                    line_number=line_num,
                    severity="warning",
                    message="Caught bare exception. Prefer catching specific Exceptions to avoid masking unexpected system issues."
                ))
                
            # TODO/FIXME check
            if "TODO" in stripped or "FIXME" in stripped:
                feedback.append(FeedbackItem(
                    file_path=relative_path,
                    line_number=line_num,
                    severity="info",
                    message=f"Found unresolved developer note: '{stripped}'. Resolve this tasks before pushing to production."
                ))
                
            # Track function docstring candidate
            if stripped.startswith("def ") or stripped.startswith("async def "):
                has_docstring_candidate = True
            elif has_docstring_candidate:
                if not (stripped.startswith('"""') or stripped.startswith("'''")):
                    feedback.append(FeedbackItem(
                        file_path=relative_path,
                        line_number=line_num - 1,
                        severity="info",
                        message="Function is missing a descriptive docstring. Document inputs and return types."
                    ))
                has_docstring_candidate = False

    elif ext in [".js", ".ts", ".jsx", ".tsx"]:
        for idx, line in enumerate(lines):
            line_num = idx + 1
            stripped = line.strip()
            
            # Use of var check
            if stripped.startswith("var ") or " var " in stripped:
                feedback.append(FeedbackItem(
                    file_path=relative_path,
                    line_number=line_num,
                    severity="warning",
                    message="Block-scoped variables ('let' or 'const') are preferred over 'var'."
                ))
                
            # Debug statements check
            if "console.log" in stripped:
                feedback.append(FeedbackItem(
                    file_path=relative_path,
                    line_number=line_num,
                    severity="info",
                    message="Clean up debug console.log statement prior to deploying code to environment."
                ))
                
            # TODO/FIXME check
            if "TODO" in stripped or "FIXME" in stripped:
                feedback.append(FeedbackItem(
                    file_path=relative_path,
                    line_number=line_num,
                    severity="info",
                    message=f"Found unresolved developer note: '{stripped}'."
                ))
    else:
        # Default fallback feedback for other files
        if lines:
            feedback.append(FeedbackItem(
                file_path=relative_path,
                line_number=1,
                severity="info",
                message="File scanned. Consider adding specific validation checks for this file extension."
            ))
            
    return feedback

async def review_repo_task(job_id: str, repo_id: str, repo_path: str) -> None:
    """
    Asynchronous task processor simulating heavy LLM inference.
    Traverses repository, reads contents, generates semantic feedback, and updates job state safely.
    """
    logger.info(f"Starting review job {job_id} for repo {repo_id}")
    
    # Update job state to 'processing'
    async with JOBS_LOCK:
        JOBS_STORE[job_id] = {
            "status": "processing",
            "results": None,
            "error": None
        }
        
    try:
        # Index repository in CodeVectorDB
        try:
            logger.info(f"Job {job_id}: Indexing repository {repo_id}...")
            await vector_db.index_repository(repo_id, repo_path)
        except Exception as e:
            logger.error(f"Job {job_id}: Indexing failed for repo {repo_id}: {e}", exc_info=True)

        # List files recursively in a non-blocking threadpool
        files = await asyncio.to_thread(_find_files_sync, repo_path)
        logger.info(f"Job {job_id}: Found {len(files)} files to scan.")
        
        all_feedback: List[FeedbackItem] = []
        
        for file_path in files:
            # Skip hidden files and virtual environment directories
            relative_parts = file_path.relative_to(Path(repo_path)).parts
            if any(part.startswith('.') or part in ['venv', 'env', '__pycache__', 'node_modules'] for part in relative_parts):
                continue
                
            relative_path = str(file_path.relative_to(Path(repo_path)))
            logger.info(f"Job {job_id}: Scanning file {relative_path}")
            
            # Read file contents asynchronously
            lines = await asyncio.to_thread(_read_file_lines_sync, file_path)
            
            # Simulate heavy LLM inference block safely without freezing event loop
            await asyncio.sleep(1.0)
            
            # Analyze contents and generate findings
            file_feedback = _generate_mock_feedback(file_path, relative_path, lines)
            all_feedback.extend(file_feedback)
            
            # Mock query check for python files
            if file_path.suffix.lower() == ".py":
                try:
                    context_matches = await vector_db.query_context(
                        repo_id=repo_id,
                        query="security vulnerabilities edge cases",
                        top_k=1
                    )
                    if context_matches:
                        all_feedback.append(FeedbackItem(
                            file_path=relative_path,
                            line_number=1,
                            severity="info",
                            message="Semantic index match verified. Code chunk verified against internal security vectors."
                        ))
                except Exception as e:
                    logger.error(f"Job {job_id}: Semantic query check failed for {relative_path}: {e}", exc_info=True)
            
        # Update job status to 'completed' thread-safely
        async with JOBS_LOCK:
            JOBS_STORE[job_id] = {
                "status": "completed",
                "results": all_feedback,
                "error": None
            }
        logger.info(f"Job {job_id} completed successfully. Generated {len(all_feedback)} items.")
        
    except Exception as e:
        logger.exception(f"Job {job_id} failed during execution: {e}")
        async with JOBS_LOCK:
            JOBS_STORE[job_id] = {
                "status": "failed",
                "results": None,
                "error": str(e)
            }
