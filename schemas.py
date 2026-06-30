from typing import List, Optional, Literal
from pydantic import BaseModel, Field

class CodeReviewRequest(BaseModel):
    """Schema representing a request to trigger a code review job."""
    repo_id: str = Field(
        ..., 
        description="The unique identifier of the repository to be reviewed."
    )

class FeedbackItem(BaseModel):
    """Schema representing a single code review feedback finding."""
    file_path: str = Field(
        ..., 
        description="Relative file path of the file containing the feedback item."
    )
    line_number: int = Field(
        ..., 
        description="The 1-indexed line number where the issue occurs."
    )
    severity: Literal["info", "warning", "error"] = Field(
        ..., 
        description="The severity level of the finding."
    )
    message: str = Field(
        ..., 
        description="The detailed feedback message containing description and recommendations."
    )

class JobStatusResponse(BaseModel):
    """Schema representing the current status and payload of a code review job."""
    job_id: str = Field(
        ..., 
        description="The unique identifier of the review job."
    )
    status: Literal["pending", "processing", "completed", "failed"] = Field(
        ..., 
        description="The current execution status of the job."
    )
    results: Optional[List[FeedbackItem]] = Field(
        None, 
        description="The generated feedback list if the job has completed, otherwise null."
    )
