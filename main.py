import asyncio
import json
import logging
import os
import time
import uuid
from pathlib import Path
from typing import List, Dict, Any, Optional

from fastapi import FastAPI, UploadFile, File, BackgroundTasks, HTTPException, Request, status
from fastapi.responses import JSONResponse

from schemas import CodeReviewRequest, FeedbackItem, JobStatusResponse
from worker import review_repo_task, JOBS_STORE, JOBS_LOCK

# -----------------------------------------------------------------------------
# Structured Logging Configuration
# -----------------------------------------------------------------------------
class StructuredJSONFormatter(logging.Formatter):
    """Custom logging formatter that outputs logs in single-line JSON format."""
    def format(self, record: logging.LogRecord) -> str:
        log_record: Dict[str, Any] = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "name": record.name,
            "message": record.getMessage(),
            "filename": record.filename,
            "line_number": record.lineno,
        }
        # Include exception trace if present
        if record.exc_info:
            log_record["exception"] = self.formatException(record.exc_info)
        return json.dumps(log_record)

# Initialize and configure logging
logger = logging.getLogger("code_review_assistant")
logger.setLevel(logging.INFO)

# Console handler with JSON formatter
console_handler = logging.StreamHandler()
console_handler.setFormatter(StructuredJSONFormatter())
logger.addHandler(console_handler)

# Prevent log propagation to the root logger to avoid double logging under Uvicorn
logger.propagate = False

# -----------------------------------------------------------------------------
# FastAPI Application & Constants
# -----------------------------------------------------------------------------
app = FastAPI(
    title="AI Code Review Assistant Backend",
    description="Asynchronous backend API for managing repository uploads and scheduling AI code reviews.",
    version="1.0.0"
)

# Base directory inside the workspace for storing uploaded repository files
BASE_UPLOAD_DIR = Path("C:/Users/HP/.gemini/antigravity/scratch/ai_code_review_assistant/temp_repos")

@app.on_event("startup")
async def startup_event() -> None:
    """Startup hook to ensure target temporary directory structure exists."""
    logger.info("Initializing temporary repository storage path...")
    await asyncio.to_thread(BASE_UPLOAD_DIR.mkdir, parents=True, exist_ok=True)
    logger.info(f"Temporary storage initialized at: {BASE_UPLOAD_DIR}")

# -----------------------------------------------------------------------------
# Global Exception Handler
# -----------------------------------------------------------------------------
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Captures any unhandled exceptions, logs them with details, and returns a 500 error."""
    logger.exception(f"Unhandled Exception for route {request.method} {request.url.path}: {exc}")
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "detail": "An internal server error occurred during processing. Refer to server logs for trace details."
        }
    )

# -----------------------------------------------------------------------------
# Helper Functions
# -----------------------------------------------------------------------------
def _write_file_sync(data: bytes, path: Path) -> None:
    """Synchronous file writing utility called in non-blocking event loop executor."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)

# -----------------------------------------------------------------------------
# Routes
# -----------------------------------------------------------------------------
@app.post(
    "/api/upload",
    status_code=status.HTTP_201_CREATED,
    response_model=Dict[str, str],
    summary="Upload code repository files",
    description="Accepts multiple files, creates a nested workspace structure, and returns a unique repo_id."
)
async def upload_files(files: List[UploadFile] = File(...)) -> Dict[str, str]:
    """Accepts multiple uploaded files, saves them structure-safely, and returns a unique repo_id."""
    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No files were provided for upload."
        )

    # Generate a unique repository identifier
    repo_id = uuid.uuid4().hex
    repo_path = BASE_UPLOAD_DIR / repo_id

    logger.info(f"Received upload request. Generating repo_id: {repo_id}")

    for file in files:
        if not file.filename:
            continue
            
        # Clean relative path traversal characters out of standard filename field
        # Ensure filenames do not write to directories outside the repository root
        clean_filename = os.path.normpath(file.filename)
        if clean_filename.startswith("..") or Path(clean_filename).is_absolute():
            logger.warning(f"Prevented file traversal attempt for filename: {file.filename}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid file path format: {file.filename}"
            )
            
        dest_path = repo_path / clean_filename
        
        # Double check final path is resolved within the base repo path
        try:
            dest_path.relative_to(repo_path)
        except ValueError:
            logger.warning(f"Path traversal detected for filename: {file.filename}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid file path structure: {file.filename}"
            )
            
        # Read contents asynchronously
        file_content = await file.read()
        
        # Write to disk asynchronously via executor threadpool
        await asyncio.to_thread(_write_file_sync, file_content, dest_path)
        
    logger.info(f"Successfully processed upload of {len(files)} files into {repo_path}")
    return {"repo_id": repo_id}

@app.post(
    "/api/review",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=JobStatusResponse,
    summary="Schedule an asynchronous code review job",
    description="Registers a background task to process code validation and returns the job metadata."
)
async def schedule_review(
    request: CodeReviewRequest,
    background_tasks: BackgroundTasks
) -> JobStatusResponse:
    """Registers a code review background job for an uploaded repository."""
    repo_id = request.repo_id
    repo_path = BASE_UPLOAD_DIR / repo_id

    # Verify that the repository directory exists and has files
    is_dir = await asyncio.to_thread(repo_path.is_dir)
    if not is_dir:
        logger.error(f"Requested code review for invalid or missing repo_id: {repo_id}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository files not found for repo_id: {repo_id}"
        )

    # Generate a unique review job ID
    job_id = uuid.uuid4().hex

    # Thread-safely register the job state as 'pending'
    async with JOBS_LOCK:
        JOBS_STORE[job_id] = {
            "status": "pending",
            "results": None,
            "error": None
        }

    # Queue the heavy simulated LLM analyzer process as a background task
    background_tasks.add_task(review_repo_task, job_id, repo_id, str(repo_path))
    logger.info(f"Successfully scheduled job {job_id} for repository {repo_id}")

    return JobStatusResponse(
        job_id=job_id,
        status="pending",
        results=None
    )

@app.get(
    "/api/review/status/{job_id}",
    response_model=JobStatusResponse,
    summary="Retrieve code review job status and results",
    description="Returns the status ('pending', 'processing', 'completed', 'failed') and feedback if ready."
)
async def get_job_status(job_id: str) -> JobStatusResponse:
    """Checks and returns the real-time status of the code review background job."""
    async with JOBS_LOCK:
        job_data = JOBS_STORE.get(job_id)

    if not job_data:
        logger.error(f"Status check failed: Job {job_id} not found.")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Code review job not found for job_id: {job_id}"
        )

    status_str = job_data["status"]
    
    if status_str == "failed":
        # Even on job failure, return the job metadata with status failed
        # The client will see that it failed; let's log the detail internally
        logger.warning(f"Job {job_id} ended with status failed. Error detail: {job_data['error']}")
        
    return JobStatusResponse(
        job_id=job_id,
        status=status_str,
        results=job_data["results"]
    )
