# Engineering Challenges, Vulnerabilities & Applied Solutions

This document tracks architectural bottlenecks, security risks, and reliability issues identified during development, along with the production fixes applied at each stage.

---

## Stage 10: Stateless Session Snapshot Persistence

### Issue 11: Ephemeral Container State Loss on Free Cloud Hosting
* **Stage Identified:** Stage 10 (Production Architecture Review)
* **Severity:** Medium (User Experience & Cache Durability)
* **Root Cause:** Streamlit Community Cloud resets `st.session_state` on container sleep or page refresh, wiping evaluated job history and SHA-256 deduplication hashes.
* **Applied Solution (`parsers.py` & `app.py`):** Implemented Pydantic-validated `.json` session snapshot export and restore in the sidebar, rebuilding `st.session_state.cache` on upload without external database overhead.

---

## Stage 9: Tiered Inference & Pre-LLM Lexical Gate

### Issue 10: Unnecessary Token Burn on Off-Domain Job Postings
* **Stage Identified:** Stage 9 (Tiered Inference Optimization)
* **Severity:** Low-Medium (Quota & Latency Efficiency)
* **Root Cause:** Sending completely unrelated resumes and job descriptions directly to LLM APIs consumed free-tier rate limits and added 5–10s latency for obvious non-matches.
* **Applied Solution (`parsers.py` & `app.py`):** Implemented a zero-dependency `<2ms` lexical overlap gate (`compute_lexical_overlap`) with a configurable sidebar threshold and manual override toggle.

---

## Stage 5: Privacy Compliance, Spreadsheet Security, Caching & Dynamic Role Calibration

### Issue 4: Unredacted PII Leakage to Third-Party Free APIs
* **Stage Identified:** Stage 4 (Senior Security & Compliance Audit)
* **Severity:** High (Data Privacy & Compliance)
* **Root Cause:** `extract_text_from_pdf()` and raw text inputs passed emails, phone numbers, and street addresses directly to external free-tier LLM endpoints (where prompts may be logged or reviewed for model improvement). Relying on manual user redaction fails in practice.
* **Applied Solution (`parsers.py` & `app.py`):**
  1. Implemented regex-based `redact_pii()` in `parsers.py` to mask email addresses, phone numbers, and physical street addresses with `[REDACTED_EMAIL]`, `[REDACTED_PHONE]`, and `[REDACTED_ADDRESS]`.
  2. Enabled `auto_redact_pii=True` by default across both PDF uploads and pasted resume inputs before calling external APIs.

### Issue 5: CSV Formula Injection (Spreadsheet Payload Execution)
* **Stage Identified:** Stage 4 (Senior Security & Compliance Audit)
* **Severity:** Medium-High (Client-Side Export Security)
* **Root Cause:** `df.to_csv()` exported untrusted LLM-extracted fields (`role_title`, `tailored_pitch`, `salary_range`) directly to `.csv`. A malicious job posting containing strings prefixed with `=`, `+`, `-`, or `@` (e.g., `=HYPERLINK(...)` or DDE commands) could execute formulas when opened in Excel or Google Sheets.
* **Applied Solution (`parsers.py` & `app.py`):**
  1. Added `sanitize_csv_cell()` to prefix any cell starting with `=`, `+`, `-`, `@`, `\t`, or `\r` with a single quote (`'`) immediately prior to CSV serialization.

### Issue 6: Zero Request Deduplication & Rate-Limit Exhaustion
* **Stage Identified:** Stage 4 (Senior Reliability & Cost Audit)
* **Severity:** Medium (Quota Resilience & UX)
* **Root Cause:** Repeated clicks or identical re-runs fired duplicate external API calls, exhausting strict free-tier rate limits (`429 Too Many Requests`) and polluting the CSV export table with duplicate entries.
* **Applied Solution (`analyzer.py` & `app.py`):**
  1. Added deterministic SHA-256 hashing (`compute_cache_key()`) over `(provider, model, sanitized_resume, sanitized_job)`.
  2. Cached validated results in `st.session_state.cache` so duplicate submissions resolve in `0.00s` with `0` tokens consumed.

### Issue 7: Static Prompt Bias Across Diverse Tech Archetypes & Skill Synonyms
* **Stage Identified:** Stage 4 (Prompt Engineering Audit)
* **Severity:** Medium (Cross-Domain Accuracy)
* **Root Cause:** A single generic prompt treated SDE, Data Engineering, AI/ML, Cloud/SRE, and Forward-Deployed Engineer (FDE) postings identically and penalized equivalent terminology (e.g., `Postgres` vs. `PostgreSQL`, `K8s` vs. `Kubernetes`) as false-positive `missing_skills`.
* **Applied Solution (`schema.py` & `analyzer.py`):**
  1. Added a dynamic `job_family` routing field to `JobAnalysis` so the LLM classifies the primary engineering track before scoring.
  2. Upgraded `SYSTEM_PROMPT` with conditional weighting lenses for SDE, AI/ML, DE, Cloud/SRE, FDE, and arbitrary tech roles, plus explicit canonical skill-normalization rules.

### Issue 8: Silent Seniority Hallucination on Unspecified Postings
* **Stage Identified:** Stage 5 (Automated Golden-Dataset Eval Run)
* **Severity:** Low-Medium (Extraction Grounding)
* **Root Cause:** When a job posting omitted explicit level titles or years of experience (e.g., *"Forward-Deployed AI Engineer"*), the LLM defaulted to guessing `"Mid-Level"` instead of `"Unknown"`.
* **Applied Solution (`analyzer.py`):** Added an explicit negative-constraint rule in `SYSTEM_PROMPT` requiring `seniority = "Unknown"` unless level keywords or experience years are explicitly stated in `<job_description>`.

### Issue 9: Upstream Free-Tier `503` Service Overloads & Single-Provider Fragility
* **Stage Identified:** Stage 5.1 (Pre-Deployment Eval Run)
* **Severity:** Medium-High (Availability & Resilience)
* **Root Cause:** During peak demand, Gemini's free tier returned `openai.InternalServerError: Error code: 503` even after SDK retries, causing unhandled exceptions when relying on a single inference provider.
* **Applied Solution (`analyzer.py` & `app.py`):**
  1. Added `APIStatusError` handling for HTTP `429` and `503` errors.
  2. Implemented automatic multi-provider failover to **Groq (`openai/gpt-oss-120b`)** whenever `GROQ_API_KEY` is configured in `.env` or `st.secrets`, surfacing failover telemetry in the UI.

---

## Stage 4: Prompt Injection Sandboxing, Rubric Scoring & API Resilience

### Issue 1: Indirect Prompt Injection & Unbounded Context Overflow
* **Severity:** High (Security & Cost/Quota Reliability)
* **Root Cause:** Raw `my_resume` and `job_description` strings were interpolated directly into the prompt without delimiters or length limits.
* **Applied Solution (`analyzer.py`):** Wrapped inputs in `<resume>` and `<job_description>` XML tags, added explicit passive-data security instructions in `SYSTEM_PROMPT`, and enforced `MAX_INPUT_CHARS = 15000`.

### Issue 2: Uncalibrated "Vibes-Based" `match_score` Variance
* **Severity:** Medium-High (Output Consistency)
* **Root Cause:** `match_score` was generated before `required_skills` and `missing_skills`, causing 15–25 point variance across runs.
* **Applied Solution (`schema.py` & `analyzer.py`):** Reordered schema fields so skill extraction and `score_reasoning` precede `match_score`, anchored to explicit scoring bands.

### Issue 3: Fragile API Calls & Lack of Observability
* **Severity:** Medium (Resilience & Debugging)
* **Root Cause:** Missing client timeouts/retries and zero latency or token logging.
* **Applied Solution (`analyzer.py` & `app.py`):** Added `timeout=30.0`, `max_retries=2`, and wall-clock latency + token usage tracking.

---

## Historical Fixes (Stages 1–3)
* **API Endpoint Truncation & Double-Prefix (`404` / `Errno 11001`):** Fixed `base_url` configuration in `analyzer.py` to target `/v1beta/openai/`.
* **Local `st.secrets` Crash (`StreamlitSecretNotFoundError`):** Wrapped `dict(st.secrets)` in a `try...except` fallback inside `app.py`.

---

## Future Backlog (Known Limitations)
* **Scanned / Image-Only PDFs:** `pypdf` only extracts selectable text; scanned PDFs currently return a clear error and will require OCR or multimodal vision parsing in a future stage.
* **Strict Schema Fallback for Legacy Open-Weight Models:** Adding a fallback parser (`json_object` + `JobAnalysis.model_validate_json()`) will expand compatibility to models lacking native `json_schema` support.