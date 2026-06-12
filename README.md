# XML Proofread CLI

Production-grade command-line tool that proofreads `<p>` elements in XML files using OpenAI, injects `<error>` annotations without changing the underlying text, and writes `.corrected.xml` output files.

## Features

- OpenAI-powered proofreading for grammar, spelling, punctuation, capitalization, clarity, and style guide rules
- Two style guide integration modes:
  - `direct`: inject the full style guide document into each LLM prompt
  - `kb`: retrieve relevant style guide chunks from a ChromaDB knowledge base
- Strict length invariant: paragraph text content remains identical after stripping `<error>` tags
- Preserves XML structure, attributes, and namespaces
- Runtime and memory metrics summary
- Separate knowledge base builder script with heading-based chunking

## Project structure

```
proofread.py          # Main CLI
build_kb.py           # Build ChromaDB index from Style Guide.docx
comparison.md         # Direct vs KB mode guide (benchmarks, tuning, when to use each)
src/
  config.py           # Environment settings
  models.py           # Pydantic schemas
  xml_handler.py      # XML parsing and output
  injector.py         # Error tag injection
  proofreader.py      # OpenAI orchestration
  style_guide/        # Direct and RAG providers
  kb/                 # Chunking and Chroma indexing
tests/
  fixtures/           # Edge-case XML samples (CDATA, nested <p>, inline markup)
```

## Setup

### 1. Create a virtual environment

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

**Windows (Command Prompt)**

```cmd
python -m venv .venv
.venv\Scripts\activate.bat
```

**Windows (PowerShell)**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

If PowerShell blocks the activation script, run once as Administrator:

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

To deactivate on any platform: `deactivate`

### 2. Install dependencies

Includes the official `openai` Python SDK:

```bash
pip install -r requirements.txt
```

### 3. Configure environment variables

```bash
cp .env.example .env
```

On Windows (Command Prompt): `copy .env.example .env`

Edit `.env` and set at minimum `OPENAI_API_KEY`. All other variables have sensible defaults (see [Configuration](#configuration) below).

## Build the knowledge base

Run once before using `--mode kb`:

```bash
python build_kb.py --style-guide "Style Guide.docx" --output ./chroma_db --reset
```

This:

1. Reads the style guide `.docx`
2. Chunks it by heading sections
3. Embeds chunks with OpenAI
4. Stores them in ChromaDB collection `style_guide`

## Run proofreading

### Direct mode

Uses the full style guide document in each prompt:

```bash
python proofread.py example_input.xml --lang en --mode direct --style-guide "Style Guide.docx"
```

### Knowledge base mode

Uses retrieved ChromaDB chunks per paragraph:

```bash
python proofread.py sample_input.xml --lang en --mode kb --kb-path ./chroma_db
```

If `--kb-path` is omitted, the default from `CHROMA_PERSIST_DIR` is used.

## Direct vs KB mode — comparison guide

See **[comparison.md](comparison.md)** for the full write-up. It covers:

- **Quick recommendation** — which mode to pick for demos, accuracy, scale, or RAG architecture
- **How each mode works** — flow diagrams for direct (full guide in system prompt) vs KB (Chroma retrieval per paragraph)
- **Benchmarks** — example time, tokens, cost, and coverage on `sample_input.xml` (actual numbers depend on your `.env` settings; see [Performance](#performance))
- **Pros and cons** — trade-offs for small guides vs enterprise-scale workloads
- **Best configurations** — tuned `.env` presets for direct mode, KB mode, and KB speed-optimized
- **Cost model** — how token counts map to the estimated USD in the run summary

**Short version:** use **direct** for this assignment and small style guides; use **kb** when the guide is very large, you process many files, or you want a RAG-style architecture.

## Output

For input `sample_input.xml`, the tool writes:

```
sample_input.corrected.xml
```

Example annotation:

```xml
<p>My name is <error type="capitalization" correction="John" reason="Capitalize proper nouns.">john</error>.</p>
```

Paragraphs with no errors remain unchanged.

## Length invariant

For each `<p>` element, the visible text inside the paragraph must remain character-for-character identical to the original once all `<error>` tags and attributes are removed. The tool injects tags around incorrect spans without rewriting the paragraph.

## Configuration

All settings are read from `.env` (see `.env.example`). Copy the example file, then adjust as needed.

### OpenAI API


| Variable                 | Default                  | What it does                                                                                                            |
| ------------------------ | ------------------------ | ----------------------------------------------------------------------------------------------------------------------- |
| `OPENAI_API_KEY`         | *(required)*             | Your OpenAI API key. The CLI fails at startup if this is missing.                                                       |
| `OPENAI_MODEL`           | `gpt-5-nano`             | Chat model used for proofreading batches. Affects quality, speed, and cost.                                             |
| `OPENAI_EMBEDDING_MODEL` | `text-embedding-3-small` | Embedding model for KB mode only — used when building the Chroma index and when embedding paragraph text for retrieval. |


### Knowledge base (KB / RAG mode)


| Variable                 | Default       | What it does                                                                                                                                                               |
| ------------------------ | ------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `CHROMA_PERSIST_DIR`     | `./chroma_db` | Default directory for the ChromaDB index. Used when `--kb-path` is not passed on the CLI.                                                                                  |
| `RAG_TOP_K`              | `8`           | Number of style-guide chunks retrieved per paragraph from Chroma. Higher = more rule coverage but larger prompts; lower = faster/cheaper but may miss rules.               |
| `RAG_CORE_SECTIONS_MAX`  | `6`           | How many “core” style sections (e.g. dates, numbers) are always merged into retrieved context, on top of semantic search hits.                                             |
| `KB_INDIVIDUAL_FALLBACK` | `true`        | If a batch returns no errors for a paragraph, retry that paragraph in a solo LLM call. Improves coverage in KB mode at the cost of extra API calls. Set `false` for speed. |


### Throughput and batching


| Variable                  | Default | What it does                                                                                                                                                  |
| ------------------------- | ------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `BATCH_SIZE`              | `4`     | Paragraphs sent in one chat completion. Larger batches mean fewer API calls but bigger responses and slightly higher risk of batch-index mistakes in KB mode. |
| `EMBEDDING_BATCH_SIZE`    | `16`    | How many paragraph texts are embedded per OpenAI embedding request in KB mode.                                                                                |
| `MAX_CONCURRENT_REQUESTS` | `4`     | Maximum LLM batch requests running in parallel. Raise for speed on large files; lower if you hit rate limits or want less peak memory.                        |


### Cost reporting and prompt caching


| Variable                           | Default | What it does                                                                                                                                                   |
| ---------------------------------- | ------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `OPENAI_INPUT_PRICE_PER_1M`        | `0.05`  | USD per 1M **uncached** chat input tokens — used only for the estimated cost line in the run summary.                                                          |
| `OPENAI_CACHED_INPUT_PRICE_PER_1M` | `0.025` | USD per 1M **cached** chat input tokens (direct mode with prompt caching). Update if your model’s cached rate differs.                                         |
| `OPENAI_OUTPUT_PRICE_PER_1M`       | `0.40`  | USD per 1M chat output tokens for the cost summary.                                                                                                            |
| `OPENAI_EMBEDDING_PRICE_PER_1M`    | `0.02`  | USD per 1M embedding tokens for the cost summary (KB mode).                                                                                                    |
| `PROMPT_CACHE_ENABLED`             | `true`  | In **direct** mode, attach a stable `prompt_cache_key` so OpenAI can cache the system prompt (including the full style guide) across batch calls within a run. |


These prices do not change what OpenAI bills — they only affect the **estimated cost** printed at the end of each run. Match them to your model’s current pricing for accurate summaries.

For mode-specific tuning presets (e.g. `BATCH_SIZE=2` in KB mode), see [comparison.md](comparison.md#best-configurations).

## Performance

**Run time, token usage, and estimated cost are not fixed.** They vary with your project configuration (`.env`), the input XML (paragraph count and length), the style guide size, and whether you use `direct` or `kb` mode. The summary printed after each run reflects that specific combination — do not treat benchmark figures in [comparison.md](comparison.md) as guarantees for every setup.

Settings that most affect duration and cost:

| Setting | Effect on runtime / cost |
| ------- | ------------------------ |
| `OPENAI_MODEL` | Faster/cheaper models finish sooner; larger models take longer and cost more per token. |
| `BATCH_SIZE` | Larger batches = fewer API round-trips but bigger responses per call. |
| `MAX_CONCURRENT_REQUESTS` | Higher values shorten wall-clock time on large files; may increase peak memory and rate-limit risk. |
| `RAG_TOP_K`, `RAG_CORE_SECTIONS_MAX` | KB mode only — more retrieved context = longer prompts and higher input tokens. |
| `KB_INDIVIDUAL_FALLBACK` | When `true` (default), KB mode may issue extra per-paragraph calls, improving coverage at the cost of time. |
| `PROMPT_CACHE_ENABLED` | Direct mode — cached system prompts reduce input cost on later batches within a run. |

The tool is optimized to reduce API calls and memory usage:

- **Batch LLM requests**: processes `BATCH_SIZE` paragraphs per chat completion instead of one call per paragraph.
- **Direct mode**: the full style guide is attached once to the system prompt, not repeated in every user message.
- **OpenAI prompt caching (direct mode)**: repeated system prompts use `prompt_cache_key` so later batch calls can bill cached input tokens at a lower rate.
- **KB mode**: paragraph embeddings are created in bulk (`EMBEDDING_BATCH_SIZE`) and Chroma is queried with precomputed embeddings (one embedding round-trip for the whole file).
- **Parallel batches**: up to `MAX_CONCURRENT_REQUESTS` LLM batches run concurrently.
- **Lower log noise**: `httpx` request logs are suppressed unless `--verbose` is set.
- **File logging**: each run appends to `app.log` in the project root (timestamps included).

Tune for speed vs memory:

- Increase `BATCH_SIZE` and `MAX_CONCURRENT_REQUESTS` for faster runs on large files.
- Decrease them if you hit rate limits or want lower peak memory.

## Tests

Run from the **project root** (not from inside `tests/`):

```bash
pytest
```

Edge-case coverage (CDATA, nested `<p>`, inline markup):

```bash
pytest tests/test_xml_edge_cases.py -v
```

Tests cover:

- Error tag injection and XML escaping
- Length invariant preservation
- Example XML round-trip behavior
- CDATA round-trip, nested paragraphs, and inline markup behavior

## Example workflow

```bash
python build_kb.py --style-guide "Style Guide.docx" --output ./chroma_db --reset
python proofread.py example_input.xml --lang en --mode direct --style-guide "Style Guide.docx"
python proofread.py sample_input.xml --lang en --mode kb --kb-path ./chroma_db
```

Each run prints a summary with paragraph counts, runtime, memory usage, token counts, estimated API cost, and output path. Times and costs in that summary depend on the configuration active for that run — adjust `.env` (see [Configuration](#configuration)) and re-run to compare.