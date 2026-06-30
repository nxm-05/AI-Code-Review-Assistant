import React, { useState, useEffect, useRef } from "react";

// ============================================================================
// Types & Schema Definitions
// ============================================================================
export interface FeedbackItem {
  file_path: string;
  line_number: number;
  severity: "info" | "warning" | "error";
  message: string;
}

export type JobStatus = "idle" | "pending" | "processing" | "completed" | "failed";

// ============================================================================
// Mock Codebase & Feedback Datasets (Based on audited workspace)
// ============================================================================
const MOCK_FILES: Record<string, string> = {
  "app/main.py": `import os
from math import *  # Wildcard import check

def process_data(data):
    # TODO: Add data validation logic
    try:
        result = data * 2
        return result
    except:
        print("Error processing data")
        return None
`,
  "web/index.js": `var count = 0; // Use of var check

function increment() {
    count++;
    console.log("Count is now: ", count); // console.log check
}
`,
  "rag_service.py": `import asyncio
import logging
import ast
from pathlib import Path
from typing import List, Dict, Any

def chunk_python_code(file_content: str, file_path: str) -> List[Dict[str, Any]]:
    """
    Parses Python code and extracts structural chunks.
    """
    lines = file_content.splitlines()
    try:
        tree = ast.parse(file_content)
    except Exception as e:
        return []
        
    # Extracted AST chunks...
    return [{"text": file_content, "metadata": {"type": "module"}}]
`,
  "worker.py": `import asyncio
from rag_service import CodeVectorDB

vector_db = CodeVectorDB()

async def review_repo_task(job_id: str, repo_id: str, repo_path: str) -> None:
    # Update job state to processing
    await vector_db.index_repository(repo_id, repo_path)
    
    # Run mock query check
    context_matches = await vector_db.query_context(
        repo_id=repo_id, 
        query="security vulnerabilities edge cases", 
        top_k=1
    )
`,
  "requirements.txt": `fastapi>=0.100.0
uvicorn>=0.22.0
pydantic>=2.0.0
chromadb>=0.4.0
sentence-transformers>=2.2.0
`
};

const MOCK_FEEDBACK: FeedbackItem[] = [
  {
    file_path: "app/main.py",
    line_number: 2,
    severity: "warning",
    message: "Avoid wildcard imports ('from module import *'). It makes namespace tracking difficult and can introduce name collisions."
  },
  {
    file_path: "app/main.py",
    line_number: 5,
    severity: "info",
    message: "Function 'process_data' is missing a descriptive docstring. Consider documenting parameters, return values, and behavior."
  },
  {
    file_path: "app/main.py",
    line_number: 6,
    severity: "info",
    message: "Found unresolved developer note: '# TODO: Add data validation logic'. Resolve this task before pushing to production."
  },
  {
    file_path: "app/main.py",
    line_number: 9,
    severity: "warning",
    message: "Caught bare exception. Prefer catching specific Exceptions to avoid masking unexpected system issues (e.g. SystemExit, KeyboardInterrupt)."
  },
  {
    file_path: "app/main.py",
    line_number: 1,
    severity: "info",
    message: "Semantic index match verified. Code chunk verified against internal security vectors."
  },
  {
    file_path: "web/index.js",
    line_number: 1,
    severity: "warning",
    message: "Block-scoped variables ('let' or 'const') are preferred over 'var' to prevent variable hoisting bugs."
  },
  {
    file_path: "web/index.js",
    line_number: 5,
    severity: "info",
    message: "Clean up debug 'console.log' statements prior to deploying code to production environments."
  }
];

// ============================================================================
// Core Dashboard Component
// ============================================================================
export default function Dashboard() {
  const [selectedFile, setSelectedFile] = useState<string>("app/main.py");
  const [selectedLine, setSelectedLine] = useState<number | null>(null);
  const [status, setStatus] = useState<JobStatus>("idle");
  const [progress, setProgress] = useState<number>(0);
  const [apiEndpoint, setApiEndpoint] = useState<string>("http://127.0.0.1:8000");
  const [isApiOnline, setIsApiOnline] = useState<boolean | null>(null);
  const [feedback, setFeedback] = useState<FeedbackItem[]>([]);
  const [isSandboxMode, setIsSandboxMode] = useState<boolean>(true);
  
  const lineRefs = useRef<Record<number, HTMLDivElement | null>>({});

  // Check API health on mount and endpoint updates
  useEffect(() => {
    const checkApi = async () => {
      try {
        const res = await fetch(`${apiEndpoint}/api/docs`, { method: "HEAD", mode: "no-cors" });
        setIsApiOnline(true);
      } catch (err) {
        setIsApiOnline(false);
      }
    };
    checkApi();
  }, [apiEndpoint]);

  // Synchronized scrolling inside central code pane when selecting a feedback card
  const handleFeedbackClick = (filePath: string, lineNumber: number) => {
    setSelectedFile(filePath);
    setSelectedLine(lineNumber);
    
    setTimeout(() => {
      const lineElement = lineRefs.current[lineNumber];
      if (lineElement) {
        lineElement.scrollIntoView({
          behavior: "smooth",
          block: "center"
        });
      }
    }, 150);
  };

  // Handles simulated codebase upload and review process
  const triggerReviewScan = async () => {
    setStatus("pending");
    setProgress(15);
    setFeedback([]);
    setSelectedLine(null);

    if (isSandboxMode || !isApiOnline) {
      // Run Sandbox Pipeline Simulation (local fallback)
      await new Promise((resolve) => setTimeout(resolve, 1200));
      setStatus("processing");
      setProgress(55);
      
      await new Promise((resolve) => setTimeout(resolve, 1500));
      setProgress(85);
      
      await new Promise((resolve) => setTimeout(resolve, 1000));
      setProgress(100);
      setStatus("completed");
      setFeedback(MOCK_FEEDBACK);
    } else {
      // Connect to Real FastAPI Endpoints
      try {
        // 1. Upload simulated workspace files
        const formData = new FormData();
        Object.entries(MOCK_FILES).forEach(([path, content]) => {
          const blob = new Blob([content], { type: "text/plain" });
          formData.append("files", blob, path);
        });

        const uploadRes = await fetch(`${apiEndpoint}/api/upload`, {
          method: "POST",
          body: formData
        });
        if (!uploadRes.ok) throw new Error("Upload stage failed");
        const { repo_id } = await uploadRes.json();
        
        // 2. Schedule Review
        setProgress(40);
        setStatus("processing");
        const reviewRes = await fetch(`${apiEndpoint}/api/review`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ repo_id })
        });
        if (!reviewRes.ok) throw new Error("Scheduling stage failed");
        const { job_id } = await reviewRes.json();

        // 3. Poll Status
        let attempts = 0;
        const interval = setInterval(async () => {
          attempts++;
          try {
            const statusRes = await fetch(`${apiEndpoint}/api/review/status/${job_id}`);
            const data = await statusRes.json();
            
            if (data.status === "completed") {
              clearInterval(interval);
              setProgress(100);
              setStatus("completed");
              setFeedback(data.results || []);
            } else if (data.status === "failed") {
              clearInterval(interval);
              setStatus("failed");
            } else {
              // Update mock polling progression
              setProgress(Math.min(95, 40 + attempts * 10));
            }
          } catch (e) {
            clearInterval(interval);
            setStatus("failed");
          }
        }, 1200);

      } catch (err) {
        console.error("API error encountered, switching to fallback:", err);
        // Failover to local simulation immediately so the user remains unblocked
        setIsSandboxMode(true);
        setStatus("failed");
      }
    }
  };

  // Helper counters
  const errorsCount = feedback.filter((item) => item.severity === "error").length;
  const warningsCount = feedback.filter((item) => item.severity === "warning").length;
  const infoCount = feedback.filter((item) => item.severity === "info").length;

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-50 font-sans flex flex-col antialiased selection:bg-emerald-500/35 selection:text-white">
      {/* =======================================================================
          Header Pane
          ======================================================================= */}
      <header className="h-16 border-b border-zinc-900 px-6 flex items-center justify-between bg-zinc-900/20 backdrop-blur-md sticky top-0 z-50">
        <div className="flex items-center space-x-3">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-tr from-emerald-500 to-teal-400 flex items-center justify-center font-bold text-zinc-950 tracking-tighter">
            AG
          </div>
          <div>
            <h1 className="text-sm font-semibold tracking-tight text-zinc-200">Antigravity Audit Engine</h1>
            <p className="text-[10px] text-zinc-500 font-mono">v1.2.0-beta // backend-rag-review</p>
          </div>
        </div>

        {/* Real-time Status / Config */}
        <div className="flex items-center space-x-4">
          <div className="flex items-center space-x-2 bg-zinc-900/60 border border-zinc-800 rounded-lg px-3 py-1.5 text-[11px] font-mono">
            <span className="text-zinc-500">API:</span>
            <input
              type="text"
              value={apiEndpoint}
              onChange={(e) => setApiEndpoint(e.target.value)}
              className="bg-transparent text-zinc-300 border-none outline-none focus:ring-0 w-36 text-xs"
            />
            <div className={`w-1.5 h-1.5 rounded-full ${isApiOnline ? "bg-emerald-500 animate-pulse" : "bg-red-500"}`} />
          </div>

          <button
            onClick={() => setIsSandboxMode(!isSandboxMode)}
            className={`px-3 py-1.5 text-xs rounded-lg border font-mono transition-all duration-200 ${
              isSandboxMode 
                ? "bg-amber-500/10 border-amber-500/30 text-amber-400" 
                : "bg-zinc-900 border-zinc-800 text-zinc-400 hover:text-zinc-200"
            }`}
          >
            {isSandboxMode ? "[MODE: SANDBOX MOCK]" : "[MODE: LIVE CONNECTION]"}
          </button>
        </div>
      </header>

      {/* =======================================================================
          Main Stage Area
          ====================================================================== */}
      {status === "idle" ? (
        // Drop-zone Landing Page
        <div className="flex-1 flex flex-col items-center justify-center p-6 max-w-4xl mx-auto w-full">
          <div className="text-center space-y-4 mb-8">
            <h2 className="text-3xl font-bold tracking-tight bg-gradient-to-r from-zinc-100 via-zinc-300 to-zinc-500 bg-clip-text text-transparent">
              Architectural Code Quality & Security Audit
            </h2>
            <p className="text-zinc-400 max-w-lg text-sm leading-relaxed mx-auto">
              Scan repositories with abstract syntax trees (AST) and vectorize logical code blocks for deep semantic validation against threat databases.
            </p>
          </div>

          {/* Trigger Zone / Action Card */}
          <div 
            onClick={triggerReviewScan}
            className="w-full max-w-xl bg-zinc-900/35 border-2 border-dashed border-zinc-800 hover:border-emerald-500/40 rounded-2xl p-10 flex flex-col items-center justify-center cursor-pointer transition-all duration-300 group hover:bg-zinc-900/50 hover:shadow-[0_0_50px_-12px_rgba(16,185,129,0.1)]"
          >
            <div className="w-14 h-14 rounded-full bg-zinc-950 border border-zinc-800 flex items-center justify-center mb-4 group-hover:scale-105 group-hover:border-emerald-500/40 transition-all duration-300">
              <svg className="w-6 h-6 text-zinc-500 group-hover:text-emerald-400 transition-colors" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
              </svg>
            </div>
            <h3 className="text-sm font-semibold text-zinc-200 mb-1 group-hover:text-zinc-100">Upload Code Repository</h3>
            <p className="text-xs text-zinc-500 text-center mb-6 max-w-xs leading-normal">
              Click to upload and parse the simulated workspace files (main.py, worker.py, index.js, rag_service.py).
            </p>

            <button className="bg-emerald-500 hover:bg-emerald-400 text-zinc-950 font-medium px-5 py-2.5 rounded-lg text-xs tracking-tight transition-all duration-200 shadow-lg shadow-emerald-500/10">
              Start Scan & Analysis
            </button>
          </div>
        </div>
      ) : (status === "pending" || status === "processing") ? (
        // Loading / Polling Stage
        <div className="flex-1 flex flex-col items-center justify-center p-6 max-w-md mx-auto w-full">
          <div className="w-full bg-zinc-900/40 border border-zinc-800 rounded-2xl p-6 space-y-6 text-center shadow-2xl">
            <div className="relative w-16 h-16 mx-auto">
              {/* Spinning/pulsing status badge */}
              <div className="absolute inset-0 rounded-full border border-emerald-500/20 animate-ping" />
              <div className="w-16 h-16 rounded-full bg-zinc-950 border border-zinc-800 flex items-center justify-center">
                <svg className="w-6 h-6 text-emerald-400 animate-spin" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 1121.21 7.89M9 11l3-3m0 0l3 3m-3-3v12" />
                </svg>
              </div>
            </div>

            <div className="space-y-1">
              <h3 className="text-sm font-semibold text-zinc-200 capitalize font-mono">Job State: {status}</h3>
              <p className="text-xs text-zinc-500 font-mono">
                {status === "pending" 
                  ? "Indexing codebase and initializing vectors..." 
                  : "Scanning components & evaluating AST contexts..."}
              </p>
            </div>

            {/* Progress bar container */}
            <div className="space-y-2">
              <div className="w-full h-1.5 bg-zinc-950 border border-zinc-900 rounded-full overflow-hidden">
                <div 
                  className="h-full bg-gradient-to-r from-emerald-500 to-teal-400 rounded-full transition-all duration-500 ease-out"
                  style={{ width: `${progress}%` }}
                />
              </div>
              <div className="flex items-center justify-between text-[10px] font-mono text-zinc-500">
                <span>STAGE_PROGRESS</span>
                <span>{progress}%</span>
              </div>
            </div>
          </div>
        </div>
      ) : (
        // Completed Code Review Dashboard (Three-Panel)
        <div className="flex-1 flex overflow-hidden">
          {/* ===================================================================
              Panel 1: Left Workspace Sidebar
              =================================================================== */}
          <aside className="w-64 border-r border-zinc-900 flex flex-col bg-zinc-900/10 flex-shrink-0">
            {/* Summary Metrics */}
            <div className="p-4 border-b border-zinc-900 space-y-3">
              <div className="flex items-center justify-between text-[11px] font-mono text-zinc-500 uppercase tracking-wider">
                <span>Security Indicators</span>
                <span className="text-emerald-400 animate-pulse font-bold">READY</span>
              </div>

              <div className="grid grid-cols-3 gap-2">
                <div className="bg-red-500/10 border border-red-500/20 rounded p-2 text-center">
                  <span className="block text-xs font-bold text-red-400">{errorsCount}</span>
                  <span className="text-[9px] text-zinc-500">Errors</span>
                </div>
                <div className="bg-amber-500/10 border border-amber-500/20 rounded p-2 text-center">
                  <span className="block text-xs font-bold text-amber-400">{warningsCount}</span>
                  <span className="text-[9px] text-zinc-500">Warn</span>
                </div>
                <div className="bg-emerald-500/10 border border-emerald-500/20 rounded p-2 text-center">
                  <span className="block text-xs font-bold text-emerald-400">{infoCount}</span>
                  <span className="text-[9px] text-zinc-500">Info</span>
                </div>
              </div>
            </div>

            {/* File Navigator List */}
            <div className="flex-1 overflow-y-auto p-3 space-y-4">
              <div>
                <span className="px-2 text-[10px] font-semibold text-zinc-500 tracking-wider uppercase font-mono block mb-2">
                  Repository Files
                </span>
                
                <div className="space-y-0.5">
                  {Object.keys(MOCK_FILES).map((path) => {
                    const isSelected = selectedFile === path;
                    const hasIssues = feedback.some(item => item.file_path === path);
                    const fileIssues = feedback.filter(item => item.file_path === path);
                    
                    return (
                      <button
                        key={path}
                        onClick={() => {
                          setSelectedFile(path);
                          setSelectedLine(null);
                        }}
                        className={`w-full flex items-center justify-between px-2.5 py-2 rounded-lg text-left text-xs font-mono transition-all ${
                          isSelected 
                            ? "bg-zinc-900 border border-zinc-800 text-zinc-200" 
                            : "hover:bg-zinc-900/40 text-zinc-500 hover:text-zinc-300"
                        }`}
                      >
                        <div className="flex items-center space-x-2 truncate">
                          <svg className={`w-3.5 h-3.5 ${isSelected ? "text-emerald-400" : "text-zinc-600"}`} fill="none" viewBox="0 0 24 24" stroke="currentColor">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                          </svg>
                          <span className="truncate">{path}</span>
                        </div>

                        {/* File issue indicator tag */}
                        {hasIssues && (
                          <span className="w-4 h-4 rounded-full bg-zinc-950 border border-zinc-800 flex items-center justify-center text-[9px] font-bold text-zinc-400">
                            {fileIssues.length}
                          </span>
                        )}
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>

            {/* Restart/Reset scan bar */}
            <div className="p-3 border-t border-zinc-900">
              <button
                onClick={() => setStatus("idle")}
                className="w-full py-2 bg-zinc-900/50 border border-zinc-800 hover:bg-zinc-900 hover:border-zinc-700 text-zinc-400 hover:text-zinc-200 font-mono text-[10px] rounded-lg transition-all"
              >
                ← RE-RUN SECURITY AUDIT
              </button>
            </div>
          </aside>

          {/* ===================================================================
              Panel 2: Central Code Viewer
              =================================================================== */}
          <main className="flex-1 border-r border-zinc-900 flex flex-col bg-zinc-950 overflow-hidden">
            {/* Path Header */}
            <div className="h-10 border-b border-zinc-900 bg-zinc-900/5 px-4 flex items-center justify-between text-xs font-mono text-zinc-400 flex-shrink-0">
              <div className="flex items-center space-x-2">
                <span className="text-zinc-600">workspace /</span>
                <span className="text-zinc-200">{selectedFile}</span>
              </div>
              <span className="text-[10px] text-zinc-600 uppercase font-mono">UTF-8 // ReadOnly</span>
            </div>

            {/* Render Code Pane */}
            <div className="flex-1 overflow-y-auto p-4 font-mono text-[13px] leading-relaxed selection:bg-emerald-500/20">
              <div className="min-w-full">
                {(MOCK_FILES[selectedFile] || "").split("\n").map((line, index) => {
                  const lineNumber = index + 1;
                  const isHighlighted = selectedLine === lineNumber;
                  
                  // Find all feedbacks matching this file & line
                  const lineFeedbacks = feedback.filter(
                    (item) => item.file_path === selectedFile && item.line_number === lineNumber
                  );

                  return (
                    <div 
                      key={lineNumber}
                      ref={(el) => { lineRefs.current[lineNumber] = el; }}
                      className={`group transition-all duration-200 ${
                        isHighlighted 
                          ? "bg-zinc-900/90 border-l-2 border-emerald-500 pl-1" 
                          : "hover:bg-zinc-900/25 border-l-2 border-transparent"
                      }`}
                    >
                      {/* Code row content wrapper */}
                      <div className="flex items-start">
                        {/* Line number block */}
                        <span className={`w-10 text-right pr-4 select-none font-mono font-semibold text-[11px] ${
                          isHighlighted ? "text-emerald-400" : "text-zinc-600 group-hover:text-zinc-400"
                        }`}>
                          {lineNumber}
                        </span>

                        {/* Actual Code segment line */}
                        <pre className={`flex-1 overflow-x-auto whitespace-pre-wrap ${
                          isHighlighted ? "text-zinc-100 font-medium" : "text-zinc-300"
                        }`}>
                          {line || " "}
                        </pre>

                        {/* Inline issue quick-indicator dot */}
                        {lineFeedbacks.length > 0 && !isHighlighted && (
                          <span className={`w-1.5 h-1.5 rounded-full mt-2 mr-2 ${
                            lineFeedbacks[0].severity === "error" 
                              ? "bg-red-500" 
                              : lineFeedbacks[0].severity === "warning" 
                                ? "bg-amber-500" 
                                : "bg-teal-400"
                          }`} />
                        )}
                      </div>

                      {/* Expanded inline finding card inside code view when highlighted */}
                      {isHighlighted && lineFeedbacks.map((item, idx) => (
                        <div 
                          key={idx} 
                          className={`ml-10 my-2 mr-4 p-3 rounded-lg border text-xs font-sans ${
                            item.severity === "error"
                              ? "bg-red-500/10 border-red-500/30 text-red-300"
                              : item.severity === "warning"
                                ? "bg-amber-500/10 border-amber-500/30 text-amber-300"
                                : "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
                          }`}
                        >
                          <div className="flex items-center space-x-1.5 uppercase font-mono text-[9px] font-bold mb-1 tracking-wider">
                            <span>[Severity: {item.severity}]</span>
                            <span>•</span>
                            <span>Line {item.line_number}</span>
                          </div>
                          <p className="leading-relaxed">{item.message}</p>
                        </div>
                      ))}
                    </div>
                  );
                })}
              </div>
            </div>
          </main>

          {/* ===================================================================
              Panel 3: Right AI Insights Sidebar
              =================================================================== */}
          <aside className="w-80 border-l border-zinc-900 bg-zinc-900/10 flex flex-col flex-shrink-0">
            {/* Header */}
            <div className="p-4 border-b border-zinc-900 flex items-center justify-between flex-shrink-0">
              <span className="text-xs font-semibold text-zinc-300 uppercase font-mono tracking-wider">
                AI Audit Findings
              </span>
              <span className="text-[10px] bg-zinc-900 px-2 py-0.5 rounded text-zinc-400 border border-zinc-800 font-mono">
                {feedback.length} items
              </span>
            </div>

            {/* Findings List */}
            <div className="flex-1 overflow-y-auto p-3 space-y-3">
              {feedback.length === 0 ? (
                <div className="h-full flex flex-col items-center justify-center text-center p-4">
                  <p className="text-xs text-zinc-500 font-sans">No architectural audit findings generated yet.</p>
                </div>
              ) : (
                feedback.map((item, idx) => {
                  const isSelected = selectedFile === item.file_path && selectedLine === item.line_number;
                  
                  return (
                    <div
                      key={idx}
                      onClick={() => handleFeedbackClick(item.file_path, item.line_number)}
                      className={`p-3 rounded-xl border cursor-pointer transition-all duration-200 ${
                        isSelected
                          ? "bg-zinc-900/90 border-emerald-500/60 shadow-[0_0_15px_-3px_rgba(16,185,129,0.1)] scale-[1.01]"
                          : "bg-zinc-900/35 border-zinc-800 hover:border-zinc-700 hover:bg-zinc-900/50"
                      }`}
                    >
                      <div className="flex items-center justify-between mb-1.5">
                        <span className="text-[10px] text-zinc-400 font-mono truncate max-w-[140px]">
                          {item.file_path.split("/").pop()}
                        </span>
                        
                        {/* Severity tag */}
                        <span className={`text-[9px] font-mono px-1.5 py-0.5 rounded font-bold uppercase ${
                          item.severity === "error"
                            ? "bg-red-500/15 text-red-400 border border-red-500/20"
                            : item.severity === "warning"
                              ? "bg-amber-500/15 text-amber-400 border border-amber-500/20"
                              : "bg-emerald-500/15 text-emerald-400 border border-emerald-500/20"
                        }`}>
                          {item.severity}
                        </span>
                      </div>

                      <p className="text-xs text-zinc-300 leading-normal line-clamp-3 font-sans">
                        {item.message}
                      </p>

                      <div className="mt-2 pt-2 border-t border-zinc-900/40 flex items-center justify-between text-[9px] text-zinc-500 font-mono">
                        <span>LINE_ANCHOR: {item.line_number}</span>
                        {isSelected && <span className="text-emerald-400 font-semibold">ACTIVE_FOCUS</span>}
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
