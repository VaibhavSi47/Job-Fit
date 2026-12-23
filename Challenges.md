# Engineering Challenges, Vulnerabilities & Applied Solutions

This document tracks architectural bottlenecks, security risks, and reliability issues identified during development, along with the production fixes applied at each stage.

---

## Stage 15: Strict BYOK Security & PBKDF2+HMAC Encrypted Workspace Vault

### Issue 21: Server Secret Exposure in Browser DOM & Plaintext Snapshot Credential Risk
* **Stage Identified:** Stage 15 (Public Deployment Security & Persistence Audit)
* **Severity:** High (API Quota Protection & Credential Custody)
* **Root Cause:** Prefilling `st.secrets` into `st.text_input(type="password")` exposed hosted API keys in the browser DOM, while saving API keys inside plaintext `.json` snapshots created credential-leak risks if shared.
* **Applied Solution (`parsers.py`, `app.py` & `tests/eval.py`):**
  1. Enforced strict Bring-Your-Own-Key (`BYOK`) mode in `app.py` with zero server-side secret prefilling.
  2. Built `encrypt_workspace_vault()` and `decrypt_workspace_vault()` using 200,000-round `PBKDF2-HMAC-SHA256` key derivation and constant-time `HMAC-SHA256` tamper verification (`0` external dependencies) to store API keys, baseline resume text, history, and SHA-256 cache entries inside user-owned `.vault` files.

### Issue 22: Bracketed Target Keyword False-Positives in Anti-Hallucination Evals
* **Stage Identified:** Stage 15 (CI Eval Verification)
* **Severity:** Low (Test Harness Precision)
* **Root Cause:** After flattening `resume_bullet_rewrites` to `"[Target Keyword] Bullet (Source: ...)"` in Stage 14, `tests/eval.py` scanned the entire string for `forbidden_rewrite_terms`, tripping on legitimate `[React]`/`[GraphQL]` target headers even when the bullet body remained strictly grounded.
* **Applied Solution (`tests/eval.py`):** Updated `run_evals()` to strip the leading `[Target Keyword]` prefix before asserting that `forbidden_rewrite_terms` never appear in the rewritten bullet body.

---

## Stage 14: Live Production QA Fixes (Gemini Schema Compatibility & Form Stripping)

### Issue 19: Gemini OpenAI-Compatibility Layer `HTTP 400` on Nested Sub-Models & Numeric Bounds
* **Stage Identified:** Stage 14 (Live Production Testing on `jb-fit-ai.streamlit.app`)
* **Severity:** High (Runtime Extraction Failure)
* **Root Cause:** Gemini's `/v1beta/openai/` `chat.completions.parse` endpoint rejected nested `list[BulletRewrite]` sub-models and `ge`/`le` JSON schema constraints with `HTTP 400`.
* **Applied Solution (`schema.py` & `analyzer.py`):** Flattened `resume_bullet_rewrites` to `list[str]` with structured inline formatting (`[Target Keyword] Bullet (Source: evidence)`), clamped `match_score` to `0..100` in Python, and surfaced detailed `HTTP 400` messages.

### Issue 20: Application Form Boilerplate Polluting Fetched Greenhouse URLs
* **Stage Identified:** Stage 14 (Live Production Testing on `jb-fit-ai.streamlit.app`)
* **Severity:** Medium (Input Signal Noise)
* **Root Cause:** `_JobPageTextExtractor` stripped `<nav>` and `<footer>` tags but left `<form>`, `<label>`, `<select>`, and `<option>` elements intact, appending file-upload and LinkedIn form fields to the job description.
* **Applied Solution (`parsers.py`):** Added form-control tags to `SKIP_TAGS` and added `CUTOFF_MARKERS` (`"apply for this job"`, `"submit application"`) to truncate application forms cleanly.

---

## Stage 13: Multi-Resume A/B Variant Testing

### Issue 18: Single-Resume Evaluation Blind Spot for Multi-Track Candidates
* **Stage Identified:** Stage 13 (Candidate Workflow & Positioning Audit)
* **Severity:** Low-Medium (Decision Support & Conversion)
* **Root Cause:** Engineers maintaining specialized resume variants (e.g., Backend/Systems vs. Applied AI/LLM) had to evaluate each version separately and manually compare scores across history rows.
* **Applied Solution (`parsers.py` & `app.py`):** Added `parse_resume_variants()` (supporting 2–5 uploaded PDFs or `---`-separated text variants with custom labels) and a side-by-side **A/B Resume Variant Comparison Leaderboard** highlighting the highest-scoring resume version.

---
## Stage 12: Batch Multi-Job Triage & Quota-Aware Pacing

### Issue 17: Sequential Single-Job Friction & Free-Tier RPM Burst Limits
* **Stage Identified:** Stage 12 (Workflow & Rate-Limit Audit)
* **Severity:** Medium (User Throughput & Quota Stability)
* **Root Cause:** Evaluating multiple open roles required manual one-by-one submissions, while firing unthrottled back-to-back requests triggered free-tier requests-per-minute (`429`) throttling.
* **Applied Solution (`parsers.py` & `app.py`):** Added `split_batch_jobs()` (capped at 10 postings per run) with `<2ms` lexical pre-filtering, SHA-256 cache hits, `1.5s` pacing between live API calls, and a sorted Top-Match Leaderboard.

---

## Stage 11: Regex Boundary Precision, Layout PDF Parsing, Cache Versioning & URL Ingestion

### Issue 13: Over-Broad Phone Regex Corrupting Employment Date Ranges
* **Stage Identified:** Stage 11 (Senior Code & Data Integrity Audit)
* **Severity:** High (Silent Data Loss & Seniority Degradation)
* **Root Cause:** The original `PHONE_PATTERN` made all international and area-code groups optional, causing it to match employment date ranges like `2021 - 2024` and replace them with `[REDACTED_PHONE]`. Stripping employment years prevented the LLM from accurately assessing candidate tenure.
* **Applied Solution (`parsers.py` & `tests/eval.py`):** Tightened `PHONE_PATTERN` with negative lookbehind/lookahead boundaries (`(?<!\d)...(?!\d)`) requiring either an explicit `+` prefix, parenthesized area code, or standard 10-digit grouping, and added a regression test asserting `2021 - 2024` survives redaction intact.

### Issue 14: Garbled Reading Order on Multi-Column PDF Resumes
* **Stage Identified:** Stage 11 (Senior Code & Data Integrity Audit)
* **Severity:** Medium (Extraction Accuracy)
* **Root Cause:** Default `pypdf` stream extraction (`page.extract_text()`) interleaved lines horizontally across two-column resume templates, mixing sidebar skills with main work-experience descriptions.
* **Applied Solution (`parsers.py`):** Switched to `page.extract_text(extraction_mode="layout")` with whitespace normalization and a backward-compatible fallback, keeping column blocks coherent.

### Issue 15: Stale Cache Hits Across Prompt & Schema Upgrades
* **Stage Identified:** Stage 11 (Senior Code & Cache Integrity Audit)
* **Severity:** Medium (Data Consistency)
* **Root Cause:** `compute_cache_key()` hashed `(provider, model, resume, job)` without hashing `SYSTEM_PROMPT`. Restoring an older `.json` session snapshot after a prompt or schema upgrade served stale cached outputs instead of re-evaluating.
* **Applied Solution (`analyzer.py`):** Added `PROMPT_VERSION_HASH` (8-char SHA-256 digest of `SYSTEM_PROMPT`) into `compute_cache_key()` so any prompt revision automatically invalidates outdated cache entries.

### Issue 16: Boilerplate Noise When Copy-Pasting Job Postings from Web Pages
* **Stage Identified:** Stage 11 (Real-World Workflow Enhancement)
* **Severity:** Low-Medium (Input Signal Quality)
* **Root Cause:** Copy-pasting full browser pages often included `<nav>`, `<footer>`, cookie banners, and "Similar Jobs" sidebars, polluting `required_skills` with unrelated keywords.
* **Applied Solution (`parsers.py` & `app.py`):** Built a zero-dependency `_JobPageTextExtractor(HTMLParser)` and `extract_text_from_url()` to fetch job URLs, strip non-content HTML tags, and surface clean posting text with graceful fallback guidance for JS-rendered or login-walled boards.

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

## Stage 8: Traceable ATS Bullet Rewrites & Anti-Hallucination Guardrails

### Issue 12: Metric & Skill Fabrication in Unconstrained Bullet Rewrites
* **Stage Identified:** Stage 8 (Single-Pass ATS Rewrite Audit)
* **Severity:** Medium-High (Factual Grounding & Candidate Safety)
* **Root Cause:** Unconstrained resume-rewrite prompts encourage LLMs to invent quantified metrics or claim direct experience with tools listed in `missing_skills` (e.g., claiming Kubernetes experience when the resume only lists Docker).
* **Applied Solution (`schema.py`, `analyzer.py` & `tests/eval.py`):** Replaced plain-string bullets with a typed `BulletRewrite` sub-model (`source_evidence`, `target_keyword`, `rewritten_bullet`), added strict anti-fabrication rules in `STEP 5` of `SYSTEM_PROMPT`, and enforced adversarial CI assertions in `tests/eval.py`.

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