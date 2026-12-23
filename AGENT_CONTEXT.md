# AGENT_CONTEXT.md — AI Job-Fit & Schema Extraction Pipeline

## 1. System Identity & Constraints
* **Repo:** `VaibhavSi47/Job-Fit` (`main` branch)
* **Live Production App:** https://streamlit.app
* **Stack:** Python 3.12+, Streamlit, Pydantic v2, OpenAI SDK (multi-provider), `pypdf`, Pandas.
* **Hard Architectural Invariants:**
  1. **Strictly $0 Cost & Zero Server Secret Exposure:** Strict BYOK (`Bring Your Own Key`) in production UI; zero external databases, vector stores, or paid scrapers.
  2. **Single-Pass Primary Inference:** Keep core extraction inside one `client.beta.chat.completions.parse()` call using a flat `JobAnalysis` schema (required for Gemini `/v1beta/openai/` compatibility).
  3. **No Silent Regressions:** Every new parser/security helper must include a `0`-token deterministic unit assertion in `tests/eval.py`.

## 2. Current Codebase Map (Stage 15)
* `schema.py` — Flat `JobAnalysis` Pydantic v2 model (`role_title`, `job_family`, `seniority`, `salary_range`, `required_skills`, `nice_to_have_skills`, `missing_skills`, `score_reasoning`, `match_score`, `tailored_pitch`, `resume_bullet_rewrites: list[str]`).
* `parsers.py` — Pure-Python ingestion, security, and cryptography (`0` extra deps):
  * `redact_pii()`: Masks emails, phone numbers (preserves `2021 - 2024` date ranges), and street addresses.
  * `extract_text_from_pdf()`: `pypdf` with `extraction_mode="layout"` for multi-column resumes.
  * `extract_text_from_url()`: `urllib` + `HTMLParser` (`_JobPageTextExtractor`) stripping `<nav>`, `<footer>`, `<script>`, `<style>`, `<form>` controls, and `"Apply for this job"` footers.
  * `compute_lexical_overlap()`: `<2ms` technical keyword overlap gate (`0–100%`).
  * `split_batch_jobs()` / `parse_resume_variants()`: Splits `---`-delimited inputs (`MAX_BATCH_JOBS=10`, `MAX_RESUME_VARIANTS=5`).
  * `sanitize_csv_cell()`: Prefixes `=`, `+`, `-`, `@`, `\t`, `\r` with `'`.
  * `encrypt_workspace_vault()` / `decrypt_workspace_vault()`: 200,000-round `PBKDF2-HMAC-SHA256` + `HMAC-SHA256` `.vault` persistence for BYOK keys, `default_resume`, `history`, and `cache`.
* `analyzer.py` — Multi-provider client (`Gemini`, `Groq`, `OpenRouter`) with `PROMPT_VERSION_HASH` in `compute_cache_key()`, XML sandboxing (`15,000` chars), Python `0–100` score clamping, and automatic Groq failover on HTTP `429`/`503`.
* `app.py` — Streamlit UI with Strict BYOK, optional collapsible **Encrypted Workspace Vault**, single PDF/text, **A/B Resume Variants (2–5)**, **Fetch Job URL**, **Batch Triage (Multiple Jobs)** with `1.5s` pacing, leaderboards, and sanitized `.csv` export.
* `tests/eval.py` & `.github/workflows/eval.yml` — Automated CI running deterministic unit tests on push and 3 golden LLM anti-hallucination evals on PRs.

## 3. Completed Stages (1–15)
* **Stages 1–10:** Core Pydantic schema, Streamlit UI, CSV export, XML injection boundaries, PII redaction, SHA-256 cache, Groq `429`/`503` failover, Streamlit Cloud deploy, GitHub Actions CI, traceable bullet rewrites, and `<2ms` lexical gate.
* **Stages 11–13:** Date-safe phone regex, `pypdf` layout mode, prompt-versioned cache key, URL fetcher, **Batch Multi-Job Triage Leaderboard**, and **Multi-Resume A/B Variant Testing**.
* **Stages 14–15:** Flattened `list[str]` schema for Gemini `HTTP 400` fix, Greenhouse form-stripping URL parser, **Strict BYOK**, and **PBKDF2+HMAC Encrypted Workspace Vault**.

## 4. Next Backlog Items
1. **On-Demand Cold Outreach & Cover Note Generator:** Secondary button (only runs when clicked) drafting a 150-word recruiter DM + `.md` cover letter from already-extracted `JobAnalysis` JSON.
2. **OCR / Vision Fallback for Scanned PDFs:** Handle image-only PDFs where `pypdf` returns empty text.
