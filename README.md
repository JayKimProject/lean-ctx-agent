# Lean-Ctx Code Agent

A Claude-powered code agent that routes all file reads and shell calls through **[lean-ctx](https://github.com/yvgude/lean-ctx)** — a context runtime that compresses output before it reaches the model.

## Why lean-ctx

Shell output is the silent token sink in agentic loops. A single `npm install` or `cargo build` can dump thousands of tokens of noise. lean-ctx intercepts every file read and shell call and strips it down:

| What | Token reduction |
|---|---|
| File reads (smart modes) | 60–95% |
| Cached re-reads | ~13 tokens flat |
| Shell output (git, npm, cargo, docker…) | 60–90% via 95+ patterns |
| Batch file reads | 1 call instead of N |

On top of compression, lean-ctx builds a **property graph** (import → call → export edges) so the `analyze_impact` tool can rank files by how much a change will ripple through the codebase.

## Architecture

```
User Task
    │
    ▼
LeanCtxAgent  (claude-opus-4-7 + adaptive thinking)
    │
    ├── get_overview      →  ctx_overview   (project summary)
    ├── file_tree         →  ctx_tree       (directory structure)
    ├── read_file         →  ctx_read       (auto/map/signatures/full/lines:N-M)
    ├── read_files        →  ctx_multi_read (batch, default: signatures mode)
    ├── search_code       →  ctx_search     (grep-style)
    ├── semantic_search   →  ctx_semantic_search (embedding-based)
    ├── find_symbol       →  ctx_symbol     (definition + usages)
    ├── analyze_impact    →  ctx_impact     (property graph ranking)
    ├── run_shell         →  ctx_shell      (compressed output)
    ├── edit_file         →  ctx_edit       (write files)
    └── get_context       →  ctx_context    (task-scoped smart context)

lean-ctx HTTP server (localhost:8080)
    │
    └── Codebase on disk
```

## Setup

### 1. Install lean-ctx

```bash
# macOS/Linux
curl -fsSL https://leanctx.com/install.sh | sh

# Homebrew
brew install lean-ctx

# npm
npm i -g lean-ctx

# Cargo
cargo install lean-ctx
```

### 2. Start the lean-ctx server

```bash
# Point it at your project root
lean-ctx serve --project-root /path/to/your/project

# Custom port
lean-ctx serve --project-root . --port 9000
```

### 3. Install agent dependencies

```bash
pip install -r requirements.txt
cp .env.example .env
# Add your ANTHROPIC_API_KEY to .env
```

## Usage

```bash
# Basic usage (lean-ctx must be running on localhost:8080)
python main.py --project /path/to/project --task "add type hints to all functions"

# Write and run tests
python main.py --project . --task "write unit tests for the auth module and run them"

# Bug fix with impact analysis
python main.py --project . --task "find and fix the memory leak in the request handler"

# Refactor
python main.py --project . --task "refactor utils.py to use dataclasses"

# Custom lean-ctx server URL
python main.py --project . --task "explain the codebase" --ctx-url http://127.0.0.1:9000

# Quiet mode — only final result
python main.py --project . --task "fix all linting errors" --quiet
```

## Sample Output

```
══════════════════════════════════════════════════════════════
  LEAN-CTX CODE AGENT
══════════════════════════════════════════════════════════════
  Project : /Users/jay/my-project
  Server  : http://127.0.0.1:8080
  Task    : add type hints to all functions
══════════════════════════════════════════════════════════════

  [get_overview] {}
  [analyze_impact] {"path": "src/utils.py"}
    → {"ranked": ["src/utils.py", "src/auth.py", "src/models.py"], ...}
  [read_files] {"paths": ["src/utils.py", "src/auth.py"], "mode": "signatures"}
  [read_file] {"path": "src/utils.py", "mode": "full"}
  [edit_file] {"path": "src/utils.py", "content": "..."}
  [run_shell] {"command": "mypy src/"}
    → Success: no errors [exit 0]

  [tokens] in=4,821  out=1,203

╔══════════════════════════════════════════════════════════════════════╗
║                             RESULT                                   ║
╚══════════════════════════════════════════════════════════════════════╝

Added type hints to utils.py, auth.py, and models.py.
mypy passes with 0 errors.
```

## Read Modes

lean-ctx supports 10 read modes. The agent picks `auto` by default, but you can override:

| Mode | Description | Typical token reduction |
|---|---|---|
| `auto` | lean-ctx picks the best mode | varies |
| `map` | Structure only (classes, functions, imports) | ~80% |
| `signatures` | Function/class signatures without bodies | ~70% |
| `full` | Raw file content | 0% |
| `aggressive` | Maximum compression | ~95% |
| `lines:N-M` | Specific line range | proportional |
| `diff` | Only changed sections | varies |
| `entropy` | High-information sections | ~60% |
| `task` | Task-relevant sections | ~75% |
| `reference` | Docstrings and type info | ~85% |

## Project Structure

```
lean-ctx-agent/
├── main.py               # CLI entry point
├── agent.py              # LeanCtxAgent: Claude loop + tool dispatch
├── lean_ctx_client.py    # Thin Python HTTP client for lean-ctx
├── requirements.txt
└── .env.example
```

## Claude API Features Used

| Feature | Where |
|---|---|
| `claude-opus-4-7` | Agent model |
| Adaptive thinking | Agent reasoning |
| Tool use (manual loop) | All 11 lean-ctx tools |
| Prompt caching | System prompt (`cache_control: ephemeral`) |
| Token usage tracking | Logged after each run |

## Requirements

- Python 3.10+
- `anthropic >= 0.40.0`
- `requests >= 2.31.0`
- `python-dotenv >= 1.0.0`
- lean-ctx binary running as HTTP server
