# Direct vs Knowledge Base (RAG) — Comparison Guide

This document compares the two style-guide integration modes in the XML Proofread CLI: **`direct`** and **`kb`** (ChromaDB RAG). Use it to choose the right approach for your workload and to tune `.env` settings.

---

## Quick recommendation

| Situation | Recommended mode |
|-----------|------------------|
| Assignment demo, small style guide (~30 KB), few XML files | **Direct** |
| Best accuracy on a single document | **Direct** |
| Lowest latency and simplest setup | **Direct** |
| Very large style guide (50+ pages) | **KB** |
| Many XML files processed daily | **KB** |
| Style guide updated often (rebuild KB vs huge prompts) | **KB** |
| Need to show RAG / ML engineering architecture | **KB** |
| Token budget matters at high volume with massive guides | **KB** |

**For this project’s `Style Guide.docx` and `sample_input.xml`, direct mode is the better default.** KB mode is the scalable design for production when the style guide and document volume grow.

---

## How each mode works

### Direct mode (`--mode direct`)

```text
Style Guide.docx
       │
       ▼
Load full text once
       │
       ▼
For each LLM batch:
  System prompt = proofreading rules + FULL style guide
  User prompt   = paragraph batch (text only)
       │
       ▼
OpenAI returns errors per paragraph
       │
       ▼
Inject <error> tags → write .corrected.xml
```

**Commands:**

```bash
python proofread.py sample_input.xml --lang en --mode direct --style-guide "Style Guide.docx"
```

**Key idea:** The model always sees **every rule** in the style guide. Nothing is retrieved or guessed.

**OpenAI prompt caching:** In direct mode, the static system prompt (including the style guide) can be cached across batch calls within a run and across files, reducing input cost on repeated prefixes.

---

### KB / RAG mode (`--mode kb`)

```text
Style Guide.docx
       │
       ▼
build_kb.py → chunk by headings → embed → ChromaDB
       │
       ▼
For each run:
  1. Embed all paragraph texts (batched)
  2. Query Chroma for top-k relevant chunks per paragraph
  3. Optionally merge core sections + keyword-based rules
  4. For each LLM batch:
       System prompt = proofreading rules only
       User prompt   = paragraph + retrieved rules for each paragraph
       │
       ▼
OpenAI returns errors → validate → inject tags
       │
       ▼
If batch misses a paragraph → individual retry (KB_INDIVIDUAL_FALLBACK)
```

**Commands:**

```bash
python build_kb.py --style-guide "Style Guide.docx" --output ./chroma_db --reset
python proofread.py sample_input.xml --lang en --mode kb --kb-path ./chroma_db
```

**Key idea:** Only **relevant** style-guide sections are sent per paragraph, so the design scales when the guide is huge and you process many files.

---

## Observed results on `sample_input.xml` (14 paragraphs)

Benchmarks from local runs with `gpt-5-nano` (your environment may vary slightly).

| Metric | Direct | KB (RAG) |
|--------|--------|----------|
| Paragraphs with errors | 14 / 14 | 14 / 14 |
| Total time | ~70 s | ~122–125 s |
| Peak memory | ~111 MB | ~134 MB |
| Chat API calls | 4 | 7–8 |
| Embedding calls | 0 | 1 |
| Chat input tokens | ~11,660 | ~30,000–33,000 |
| Chat output tokens | ~35,920 | ~48,000–50,000 |
| Estimated cost (USD) | ~$0.015 | ~$0.020–$0.021 |
| Individual paragraph retries | Rare | Often (e.g. ¶ 0, 7, 11) |

**Takeaway for this assignment:** Direct is **faster, cheaper, and simpler** on a small style guide. KB still reaches full coverage here but costs more time and tokens because retrieved rules are repeated per paragraph inside each batch.

---

## Pros and cons

### Direct mode

| Pros | Cons |
|------|------|
| Full style-guide coverage every run | Entire guide in prompt (grows with guide size) |
| Highest accuracy on small/medium guides | Input tokens rise as the guide grows |
| Simpler — no KB build step | Less impressive as a “RAG architecture” story |
| Faster on this project’s sample file | Parallel batches still repeat system prefix (mitigated by prompt caching) |
| Fewer dropped spans / batch index issues | Not ideal if the guide exceeds model context |
| Prompt caching lowers cost on repeated runs | — |

### KB / RAG mode

| Pros | Cons |
|------|------|
| Scales to **very large** style guides | Extra setup: `build_kb.py`, ChromaDB |
| Smaller per-paragraph context when guide is huge | On **small** guides, can use **more** tokens than direct (repeated chunks per batch) |
| Good ML engineering / extra-credit story | Retrieval can miss rules if chunks or `RAG_TOP_K` are wrong |
| Rebuild KB when guide changes; prompts stay stable | Batch + wrong `paragraph_index` → dropped spans, individual retries |
| Efficient at **enterprise scale** (many files, massive docs) | Slower and more API calls on this assignment’s sample |
| Keyword + core-section boosting improves recall | Tuning chunking, top-k, and fallback adds complexity |

---

## Best configurations

### Direct mode — recommended for normal / assignment use

**When:** Single files or small batches, style guide under ~50 pages, accuracy priority.

```env
# .env
OPENAI_MODEL=gpt-5-nano
BATCH_SIZE=4
MAX_CONCURRENT_REQUESTS=4
PROMPT_CACHE_ENABLED=true
OPENAI_INPUT_PRICE_PER_1M=0.05
OPENAI_CACHED_INPUT_PRICE_PER_1M=0.005
OPENAI_OUTPUT_PRICE_PER_1M=0.40
```

| Setting | Value | Why |
|---------|-------|-----|
| `BATCH_SIZE` | `4` | Balance speed and reliability; 14 ¶ → 4 API calls |
| `BATCH_SIZE` | `14` | One call per file — fastest single run; slightly less reliable on huge outputs |
| `PROMPT_CACHE_ENABLED` | `true` | Caches system prompt + style guide across batch calls |
| `MAX_CONCURRENT_REQUESTS` | `4` | Parallel batches when file has many paragraphs |

**Command:**

```bash
python proofread.py sample_input.xml --lang en --mode direct --style-guide "Style Guide.docx"
```

---

### KB mode — recommended for scalable / production-style use

**When:** Large style guides, many XML files, long-term operation, RAG demonstration.

```env
# .env
OPENAI_MODEL=gpt-5-nano
BATCH_SIZE=2
RAG_TOP_K=5
RAG_CORE_SECTIONS_MAX=3
KB_INDIVIDUAL_FALLBACK=true
EMBEDDING_BATCH_SIZE=16
MAX_CONCURRENT_REQUESTS=4
```

| Setting | Value | Why |
|---------|-------|-----|
| `BATCH_SIZE` | `2` | Reduces wrong paragraph indexing in batch JSON |
| `RAG_TOP_K` | `5` | Enough rules without bloating every prompt |
| `RAG_CORE_SECTIONS_MAX` | `3` | Always include Dates/Numbers-style sections; don’t over-repeat |
| `KB_INDIVIDUAL_FALLBACK` | `true` | Retry empty paragraphs after batch — better coverage |
| `KB_INDIVIDUAL_FALLBACK` | `false` | Faster/cheaper; may miss errors on failed batches |

**Commands:**

```bash
python build_kb.py --style-guide "Style Guide.docx" --output ./chroma_db --reset
python proofread.py sample_input.xml --lang en --mode kb --kb-path ./chroma_db
```

**KB mode — speed-optimized (less accurate):**

```env
BATCH_SIZE=4
KB_INDIVIDUAL_FALLBACK=false
RAG_TOP_K=3
RAG_CORE_SECTIONS_MAX=2
```

---

## When direct wins vs when KB wins

### Direct wins (normal lineup)

- One-off or occasional proofreading
- Style guide fits comfortably in the model context
- You want **14/14 paragraph coverage** with minimal tuning
- Reviewers run a single command with no KB prep
- Cost and time matter on **small** guides (as shown in benchmarks)

```text
Small guide + few files  →  Direct  →  full rules, fast, cheap
```

### KB wins (scalable lineup)

- Style guide is **hundreds of pages** or split across many topics
- **Hundreds of XML files** per day — caching embeddings and retrieval beats sending the full guide every time
- Different paragraphs need **different subsets** of rules (dates vs IP vs headings)
- Ops team updates the `.docx` weekly — rebuild KB, don’t redeploy prompt logic
- You need to demonstrate **retrieval-augmented generation** for an ML role

```text
Huge guide + many files  →  KB  →  retrieve only what each paragraph needs
```

---

## Architecture at a glance

```mermaid
flowchart LR
    subgraph direct [Direct Mode]
        SG1[Style Guide.docx] --> Full[Full text in system prompt]
        XML1[XML paragraphs] --> LLM1[OpenAI batches]
        Full --> LLM1
        LLM1 --> Out1[.corrected.xml]
    end

    subgraph kb [KB Mode]
        SG2[Style Guide.docx] --> Build[build_kb.py]
        Build --> Chroma[(ChromaDB)]
        XML2[XML paragraphs] --> Embed[Embed paragraphs]
        Embed --> Retrieve[Retrieve top-k chunks]
        Chroma --> Retrieve
        Retrieve --> LLM2[OpenAI batches]
        XML2 --> LLM2
        LLM2 --> Out2[.corrected.xml]
    end
```

---

## Cost model (per run)

Pricing used in the CLI summary (configurable in `.env`):

| Token type | Default rate (per 1M tokens) |
|------------|------------------------------|
| Chat input | $0.05 |
| Cached chat input (direct) | $0.005 |
| Chat output | $0.40 |
| Embeddings | $0.02 |

Formula:

```text
cost = (uncached_input / 1e6 × input_price)
     + (cached_input / 1e6 × cached_input_price)
     + (output / 1e6 × output_price)
     + (embedding / 1e6 × embedding_price)
```

Each run prints token counts and estimated cost in the terminal and appends details to `app.log`.

---

## Summary

| | Direct | KB (RAG) |
|--|--------|----------|
| **Best for** | This assignment, small guides, accuracy | Large guides, high volume, ML/RAG story |
| **Setup** | None | `build_kb.py` once per guide version |
| **Speed (sample_input)** | ~70 s | ~120 s |
| **Cost (sample_input)** | ~$0.015 | ~$0.021 |
| **Coverage (sample_input)** | 14/14 | 14/14 (with fallback) |
| **Complexity** | Low | Medium |

**Practical advice:** Ship and demo with **direct mode**. Document **KB mode** as the path for production scale when the style guide and file volume grow beyond what fits efficiently in a single prompt.
