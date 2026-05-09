import json
import os

import anthropic

from lean_ctx_client import LeanCtxClient, LeanCtxError

MODEL = "claude-opus-4-7"

SYSTEM_PROMPT = """You are an expert code agent powered by lean-ctx context compression.

lean-ctx sits between you and the codebase, compressing file reads and shell output before
they reach you — 60-95% token reduction, ~13 tokens per cached re-read.

Files are returned in smart read modes (auto/map/signatures) rather than raw full content.
Shell output is stripped of noise by 95+ patterns (git, npm, cargo, docker, etc.).
The impact tool uses a property graph (import/call/export edges) to rank files by relevance.

Workflow for any coding task:
1. Start with get_overview or file_tree to orient yourself in the codebase
2. Use analyze_impact on the entry point to find which files actually matter
3. Read files with read_file — lean-ctx picks the right compression mode automatically
4. Use search_code or semantic_search to locate symbols and patterns
5. Run commands with run_shell — output is compressed before you see it
6. Write changes with edit_file; verify with run_shell (tests/linter)

Always prefer read_files (batch) over multiple read_file calls to save tokens."""

TOOLS = [
    {
        "name": "get_overview",
        "description": (
            "Get a high-level overview of the project: structure, main entry points, "
            "tech stack, and key modules. Best first call for any new task."
        ),
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "file_tree",
        "description": "List the directory tree of the project or a subdirectory.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Root path to tree. Defaults to project root."},
                "max_depth": {"type": "integer", "description": "Max depth (default 3)."},
            },
            "required": [],
        },
    },
    {
        "name": "read_file",
        "description": (
            "Read a file through lean-ctx compression. "
            "Mode controls compression level: "
            "'auto' (lean-ctx decides), 'map' (structure only), "
            "'signatures' (function/class signatures), 'full' (raw), "
            "'lines:N-M' (specific line range)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path relative to project root."},
                "mode": {
                    "type": "string",
                    "description": "Read mode: auto, map, signatures, full, lines:N-M. Default: auto.",
                    "default": "auto",
                },
            },
            "required": ["path"],
        },
    },
    {
        "name": "read_files",
        "description": (
            "Batch-read multiple files in one call — cheaper than repeated read_file. "
            "Returns compressed content for each file."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of file paths to read.",
                },
                "mode": {
                    "type": "string",
                    "description": "Read mode applied to all files. Default: signatures.",
                    "default": "signatures",
                },
            },
            "required": ["paths"],
        },
    },
    {
        "name": "search_code",
        "description": "Search for a pattern or symbol across the codebase using grep-style search.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query or regex pattern."},
                "path": {"type": "string", "description": "Directory to search in. Defaults to project root."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "semantic_search",
        "description": (
            "Embedding-based semantic search across the codebase. "
            "Better than search_code for conceptual queries like 'authentication logic' or 'error handling'."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Natural language search query."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "find_symbol",
        "description": "Find the definition and all usages of a symbol (function, class, variable).",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {"type": "string", "description": "Symbol name to look up."},
            },
            "required": ["symbol"],
        },
    },
    {
        "name": "analyze_impact",
        "description": (
            "Use lean-ctx's property graph (import/call/export edges) to rank files "
            "by their impact relative to a given file. Shows which files will be affected "
            "by changes and which files this one depends on."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File to analyze impact for."},
            },
            "required": ["path"],
        },
    },
    {
        "name": "run_shell",
        "description": (
            "Run a shell command in the project directory. lean-ctx compresses the output "
            "using 95+ patterns (strips git noise, npm install spam, cargo build verbosity, "
            "docker layer output, etc.) before returning it."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Shell command to run."},
            },
            "required": ["command"],
        },
    },
    {
        "name": "edit_file",
        "description": "Write or overwrite a file in the project.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path to write."},
                "content": {"type": "string", "description": "Full file content."},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "get_context",
        "description": (
            "Get smart context for a specific task: lean-ctx selects and compresses "
            "the most relevant files from the property graph automatically."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "task": {"type": "string", "description": "Description of the task you need context for."},
            },
            "required": ["task"],
        },
    },
]


class LeanCtxAgent:
    def __init__(
        self,
        project_root: str,
        client: anthropic.Anthropic,
        lean_ctx_url: str = "http://127.0.0.1:8080",
        lean_ctx_token: str = "",
        verbose: bool = True,
    ):
        self.project_root = project_root
        self.client = client
        self.verbose = verbose
        self.ctx = LeanCtxClient(base_url=lean_ctx_url, bearer_token=lean_ctx_token)
        self._token_savings: list[dict] = []

    def _call_ctx(self, tool: str, args: dict | None = None) -> str:
        try:
            return self.ctx.call(tool, args)
        except LeanCtxError as e:
            return f"[lean-ctx error] {e}"
        except Exception as e:
            return f"[error] {e}"

    def _dispatch(self, name: str, inputs: dict) -> str:
        match name:
            case "get_overview":
                return self._call_ctx("ctx_overview")

            case "file_tree":
                args: dict = {}
                if inputs.get("path"):
                    args["path"] = inputs["path"]
                if inputs.get("max_depth"):
                    args["max_depth"] = inputs["max_depth"]
                return self._call_ctx("ctx_tree", args or None)

            case "read_file":
                return self._call_ctx("ctx_read", {
                    "path": inputs["path"],
                    "mode": inputs.get("mode", "auto"),
                })

            case "read_files":
                return self._call_ctx("ctx_multi_read", {
                    "paths": inputs["paths"],
                    "mode": inputs.get("mode", "signatures"),
                })

            case "search_code":
                args = {"query": inputs["query"]}
                if inputs.get("path"):
                    args["path"] = inputs["path"]
                return self._call_ctx("ctx_search", args)

            case "semantic_search":
                return self._call_ctx("ctx_semantic_search", {"query": inputs["query"]})

            case "find_symbol":
                return self._call_ctx("ctx_symbol", {"symbol": inputs["symbol"]})

            case "analyze_impact":
                return self._call_ctx("ctx_impact", {"path": inputs["path"]})

            case "run_shell":
                return self._call_ctx("ctx_shell", {"command": inputs["command"]})

            case "edit_file":
                return self._call_ctx("ctx_edit", {
                    "path": inputs["path"],
                    "content": inputs["content"],
                })

            case "get_context":
                return self._call_ctx("ctx_context", {"task": inputs["task"]})

            case _:
                return json.dumps({"error": f"unknown tool: {name}"})

    def _check_server(self) -> bool:
        try:
            self.ctx.health()
            return True
        except Exception:
            return False

    def run(self, task: str) -> str:
        if self.verbose:
            print(f"\n{'═' * 62}")
            print("  LEAN-CTX CODE AGENT")
            print(f"{'═' * 62}")
            print(f"  Project : {self.project_root}")
            print(f"  Server  : {self.ctx.base_url}")
            print(f"  Task    : {task}")
            print(f"{'═' * 62}")

            if not self._check_server():
                print(f"\n  [warn] lean-ctx server not reachable at {self.ctx.base_url}")
                print("         Start it with: lean-ctx serve --project-root .")
                print()

        messages = [{"role": "user", "content": task}]
        input_tokens_total = 0
        output_tokens_total = 0

        while True:
            response = self.client.messages.create(
                model=MODEL,
                max_tokens=8096,
                thinking={"type": "adaptive"},
                system=[{
                    "type": "text",
                    "text": SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral"},
                }],
                tools=TOOLS,
                messages=messages,
            )

            input_tokens_total += response.usage.input_tokens
            output_tokens_total += response.usage.output_tokens

            messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "end_turn":
                if self.verbose:
                    print(f"\n  [tokens] in={input_tokens_total:,}  out={output_tokens_total:,}")
                return next((b.text for b in response.content if hasattr(b, "text")), "")

            tool_results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                if self.verbose:
                    args_preview = json.dumps(block.input)[:100]
                    print(f"  [{block.name}] {args_preview}")
                result = self._dispatch(block.name, block.input)
                if self.verbose and len(result) < 300:
                    print(f"    → {result[:280]}")
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result,
                })

            messages.append({"role": "user", "content": tool_results})
