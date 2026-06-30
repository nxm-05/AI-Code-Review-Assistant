import urllib.request
import json
import uuid
import time
import sys

# Constants for API endpoints
BASE_URL = "http://127.0.0.1:8000/api"
UPLOAD_URL = f"{BASE_URL}/upload"
REVIEW_URL = f"{BASE_URL}/review"
STATUS_URL = f"{BASE_URL}/review/status"

# Mock files to upload
MOCK_FILES = {
    "app/main.py": """
import * from math
import os

def process_data(data):
    # TODO: Add data validation logic
    try:
        result = data * 2
        return result
    except:
        print("Error processing data")
""",
    "web/index.js": """
var count = 0;

function increment() {
    count++;
    console.log("Count is now: ", count);
}
"""
}

def create_multipart_body(files: dict, boundary: str) -> bytes:
    """Helper to assemble a multipart/form-data raw request body."""
    body_parts = []
    for filepath, content in files.items():
        body_parts.append(f"--{boundary}".encode("utf-8"))
        body_parts.append(f'Content-Disposition: form-data; name="files"; filename="{filepath}"'.encode("utf-8"))
        body_parts.append(b"Content-Type: text/plain")
        body_parts.append(b"")
        body_parts.append(content.encode("utf-8"))
    body_parts.append(f"--{boundary}--".encode("utf-8"))
    body_parts.append(b"")
    return b"\r\n".join(body_parts)

def post_multipart(url: str, files: dict) -> dict:
    """Performs a POST multipart/form-data upload using only the standard library."""
    boundary = f"Boundary-{uuid.uuid4().hex}"
    body = create_multipart_body(files, boundary)
    
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    req.add_header("Content-Length", str(len(body)))
    
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        print(f"Upload failed: {e.code} - {e.read().decode('utf-8')}")
        sys.exit(1)

def post_json(url: str, payload: dict) -> dict:
    """Performs a POST request with JSON payload using only the standard library."""
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", "application/json")
    
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        print(f"JSON POST failed: {e.code} - {e.read().decode('utf-8')}")
        sys.exit(1)

def get_json(url: str) -> dict:
    """Performs a GET request using only the standard library."""
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        print(f"GET failed: {e.code} - {e.read().decode('utf-8')}")
        sys.exit(1)

def run_verification():
    print("=== AI Code Review Assistant Test Client ===")
    print("1. Uploading mock repository files...")
    upload_response = post_multipart(UPLOAD_URL, MOCK_FILES)
    repo_id = upload_response.get("repo_id")
    print(f"   -> Upload successful. repo_id: {repo_id}")

    print("\n2. Submitting code review request...")
    review_response = post_json(REVIEW_URL, {"repo_id": repo_id})
    job_id = review_response.get("job_id")
    initial_status = review_response.get("status")
    print(f"   -> Job created. job_id: {job_id} | Initial Status: {initial_status}")

    print("\n3. Polling review status...")
    max_attempts = 100
    for attempt in range(max_attempts):
        status_response = get_json(f"{STATUS_URL}/{job_id}")
        current_status = status_response.get("status")
        print(f"   -> Attempt {attempt + 1}: Job Status is '{current_status}'")
        
        if current_status in ["completed", "failed"]:
            print("\n=== Review Job Completed ===")
            print(json.dumps(status_response, indent=2))
            break
            
        time.sleep(1.5)
    else:
        print("\n[Timeout] Review job did not complete within the time limit.")

if __name__ == "__main__":
    # Ensure server is running before attempting to test
    try:
        urllib.request.urlopen("http://127.0.0.1:8000/docs", timeout=2)
    except Exception:
        print("Error: The FastAPI server does not appear to be running at http://127.0.0.1:8000.")
        print("Please start it using: uvicorn main:app --reload")
        sys.exit(1)
        
    run_verification()
