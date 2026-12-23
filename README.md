# AI Job-Fit & Schema Extraction Pipeline

[![Eval & Security CI](https://github.com)](https://github.com)
[![Live App](https://shields.io)](https://streamlit.app)

**Live App:** [https://streamlit.app](https://jb-fit-ai.streamlit.app/)

A production-ready LLM structured extraction and job-fit evaluation pipeline built with **Python**, **Pydantic v2**, **Streamlit**, and OpenAI-compatible multi-provider routing (**Google Gemini** with automatic **Groq** failover).

Instead of unstructured chatbot prose, this application enforces strict typed JSON schemas, dynamically calibrates scoring rubrics across engineering archetypes (`SDE`, `AI/ML`, `Data Engineering`, `Cloud/SRE`, `Forward-Deployed Engineering`), masks personal identifiable information (PII), caches identical requests via SHA-256, and exports sanitized CSVs for job tracking.

---

## Key Features

* **Strict Pydantic v2 Structured Outputs:** Extracts `role_title`, `job_family`, `seniority`, `salary_range`, `required_skills`, `nice_to_have_skills`, `missing_skills`, `score_reasoning`, `match_score`, and a 2-sentence `tailored_pitch`.
* **Dynamic Role & Domain Calibration:** Routes scoring criteria automatically based on the detected `job_family` while normalizing equivalent technical terms (e.g., `Postgres` == `PostgreSQL`, `K8s` == `Kubernetes`).
* **Multi-Provider Resilience & Automatic Failover:** Supports **Gemini (AI Studio)**, **Groq**, and **OpenRouter**, automatically failing over to Groq when primary free-tier endpoints return HTTP `429` or `503` spikes.
* **Privacy & Security Hardening:**
  * **Auto PII Redaction:** Regex-masks emails, phone numbers, and street addresses before external API transmission.
  * **Prompt-Injection Sandboxing:** Wraps untrusted resume and job posting inputs in `<resume>` and `<job_description>` XML boundaries with input length truncation (`15,000` chars).
  * **CSV Formula-Injection Sanitization:** Neutralizes spreadsheet payload prefixes (`=`, `+`, `-`, `@`) prior to `.csv` export.
* **SHA-256 Request Caching:** Deduplicates identical `(provider, model, resume, job)` submissions in `0.00s` with `0` tokens consumed.
* **Automated CI & Golden-Dataset Evals:** GitHub Actions CI runs deterministic security unit checks on push and live LLM regression evals (`tests/eval.py`) on pull requests.

---

## Project Structure

```text
job-fit/
├── .github/
│   └── workflows/
│       └── eval.yml         # GitHub Actions CI (security unit tests + golden LLM evals)
├── tests/
│   └── eval.py              # Security unit checks & golden-dataset regression test suite
├── analyzer.py              # Multi-provider LLM client, dynamic prompt, SHA-256 hash & Groq failover
├── app.py                   # Streamlit web UI, PDF/text ingestion, session caching & CSV export
├── parsers.py               # PDF text extraction (pypdf), regex PII redaction & CSV cell sanitization
├── schema.py                # Pydantic v2 JobAnalysis schema with rubric-anchored field ordering
├── Challenges.md            # Engineering audit log of issues, vulnerabilities & applied fixes
├── requirements.txt         # Pinned Python dependencies
├── .env.example             # Environment variable template
├── .gitignore               # Excludes .env, venv, __pycache__, and local artifacts
└── README.md                # Project documentation & development log
```

---

## Local Setup & Usage

1. **Clone the repository and create a virtual environment:**
   ```bash
   git clone https://github.com<your-username>/job-fit.git
   cd job-fit
   python -m venv venv
   source venv/bin/activate        # On Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. **Configure API keys:**
   ```bash
   cp .env.example .env
   ```
   Add at least one API key in `.env`:
   ```env
   GEMINI_API_KEY="your_google_ai_studio_key"
   GROQ_API_KEY="your_groq_key_for_automatic_failover"
   ```

3. **Run the Streamlit application:**
   ```bash
   streamlit run app.py
   ```

4. **Run the evaluation & security test suite:**
   ```bash
   python tests/eval.py
   ```

---

## Development Log

* **Stage 1 – Core Schema & OpenAI-Compatible Extraction:** Built initial `JobAnalysis` Pydantic model and single-file extraction script targeting OpenAI-compatible endpoints.
* **Stage 2 – Interactive Streamlit UI & Batch CSV Export:** Added side-by-side resume/job inputs, session history tracking, and CSV export functionality.
* **Stage 3 – Modular Architecture, PDF Ingestion & Evals:** Refactored into `schema.py`, `parsers.py`, `analyzer.py`, and `app.py`; added `pypdf` resume extraction, multi-provider dropdown support, and `tests/eval.py`.
* **Stage 4 – Security Sandboxing, Rubric Calibration & Observability:** Added `<resume>` / `<job_description>` XML injection boundaries, `15,000`-char truncation, Chain-of-Thought `score_reasoning` before `match_score`, SDK timeouts/retries, and latency/token telemetry; initialized `Challenges.md`.
* **Stage 5 – Privacy, CSV Hardening, Caching & Multi-Provider Failover:** Implemented automatic regex PII redaction (`parsers.py`), CSV formula-injection sanitization, SHA-256 request caching, dynamic `job_family` role routing with canonical skill normalization, `Unknown` seniority grounding, and automatic Groq failover on HTTP `429`/`503` overloads.
* **Stage 6 – Production Cloud Deployment:** Deployed live to Streamlit Community Cloud (`https://streamlit.app`) with managed secrets and end-to-end verification.
* **Stage 7 – Automated GitHub Actions CI/CD Eval Gate (Current):** Added `.github/workflows/eval.yml` to enforce deterministic PII/CSV unit checks on every commit and live golden-dataset LLM evals on pull requests.
* **Stage 8 – Single-Pass ATS Resume Bullet Rewrites (Current):** Extended `JobAnalysis` with grounded `resume_bullet_rewrites` inside the existing single-pass LLM schema call ($0 extra token round-trips) and updated `tests/eval.py` + `app.py`.
* **Stage 9 – Tiered Inference & Pre-LLM Lexical Gate (Current):** Added `<2ms` deterministic keyword overlap gating (`parsers.py`) to short-circuit off-domain postings at `0` token cost before invoking external LLM providers.
* **Stage 10 – Stateless Session Snapshots:** Added Pydantic-validated `.json` export and restore (`parsers.py`, `app.py`) to retain batch history and SHA-256 cache entries across container restarts.
* **Stage 11 – Layout PDF Parsing, Prompt-Versioned Cache & URL Ingestion (Current):** Fixed `PHONE_PATTERN` date corruption, enabled `pypdf` layout mode, added `PROMPT_VERSION_HASH` to cache keys, and built `extract_text_from_url()` for clean job-page scraping.
* **Stage 12 – Batch Multi-Job Triage Leaderboard (Current):** Added `split_batch_jobs()` (`parsers.py`) and a multi-posting triage mode (`app.py`) with `1.5s` rate-limit pacing, lexical pre-filtering, SHA-256 deduplication, and descending `match_score` leaderboard ranking.
* **Stage 13 – Multi-Resume A/B Variant Testing:** Added `parse_resume_variants()` (`parsers.py`), multi-PDF / `---`-delimited variant ingestion (`app.py`), and a **Winning Variant Comparison Leaderboard** to benchmark 2–5 tailored resumes against a single job posting.
* **Stage 14 – Live Production QA & Gemini Compatibility Hardening:** Flattened `resume_bullet_rewrites` to `list[str]` to eliminate Gemini `/v1beta/openai/` `HTTP 400` schema rejections, added Python `0–100` score clamping, and stripped `<form>` controls and application footers from Greenhouse/Lever URL fetches (`parsers.py`).
* **Stage 15 – Strict BYOK & Encrypted Workspace Vault (Current):** Enforced strict Bring-Your-Own-Key (`BYOK`) mode (`app.py`) and built a zero-dependency `PBKDF2-HMAC-SHA256` + `HMAC-SHA256` encrypted `.vault` workspace (`parsers.py`) to persist user API keys, baseline resumes, job history, and SHA-256 cache entries across sessions.

