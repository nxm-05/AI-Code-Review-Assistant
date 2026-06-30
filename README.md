# AI Code Review Assistant

An asynchronous, container-ready backend service designed to run code review diagnostics. The project leverages Abstract Syntax Trees (AST) to decompose modules, generates semantic text embeddings, indexes them into a localized vector database, and executes review tasks asynchronously.

---

## Architecture Overview

The system uses a decoupled gate-worker architecture to handle computationally intensive AI workloads without blocking the HTTP event loop:

* **[main.py](file:///c:/Users/HP/.gemini/antigravity/scratch/ai_code_review_assistant/main.py) (FastAPI Gateway)**: Runs as the entry point API. Manages multipart file uploads, generates unique repository and job identifiers, updates the job state store, and queues analysis tasks to the background.
* **[worker.py](file:///c:/Users/HP/.gemini/antigravity/scratch/ai_code_review_assistant/worker.py) (Async Task Worker)**: Processes code review tasks in a separate execution loop. Traverses file trees, runs linting checks, indexes components, and queries vectors.
* **[rag_service.py](file:///c:/Users/HP/.gemini/antigravity/scratch/ai_code_review_assistant/rag_service.py) (Retrieval-Augmented Generation / Semantic Search)**: 
  * *AST Chunker*: Decomposes python files structurally into logical objects (classes, functions, and module blocks).
  * *Embedding Generator*: Utilizes `SentenceTransformers` (`all-MiniLM-L6-v2`) to create semantic vectors from code blocks.
  * *Vector Database Orchestration*: Manages ChromaDB Persistent collections isolated by repository ID for query context retrievals.

---

## Getting Started

### 1. Installation

Install all required python dependencies inside your virtual environment:
```bash
pip install -r requirements.txt
```

### 2. Start the Backend Server

Launch the FastAPI application server using Uvicorn:
```bash
uvicorn main:app --port 8000
```
Once started, you can access the visual interactive API documentation control panel at:
* Swagger UI: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
* Redoc: [http://127.0.0.1:8000/redoc](http://127.0.0.1:8000/redoc)

### 3. Run Automated Verifications

The workspace contains two test clients to verify separate layers:

* **Vector DB & AST parsing verification**:
  ```bash
  python test_rag.py
  ```
* **End-to-End API Integration verification**:
  ```bash
  python test_client.py
  ```

---

## Presentation Layer (Frontend SPA)

The main dashboard template is available at [frontend/Dashboard.tsx](file:///c:/Users/HP/.gemini/antigravity/scratch/ai_code_review_assistant/frontend/Dashboard.tsx). It models a three-panel IDE-style code analysis screen with active line highlighting and progress polling.
