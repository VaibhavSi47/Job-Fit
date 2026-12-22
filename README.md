# Job-Fit: AI Job-Fit & Schema Extraction Pipeline

An automated Streamlit web application that ingests unstructured job descriptions and candidate resumes (via PDF upload or raw text), enforces strict schema validation using Large Language Models (LLMs), and outputs structured JSON and downloadable CSV reports.

## Key Features
* **PDF Resume Parsing:** Extracts text from multi-page PDF resumes (`parsers.py` via `pypdf`) with an editable preview so users can redact personal details before inference.
* **Deterministic Structured Outputs:** Enforces strict JSON schemas using Pydantic v2 (`JobAnalysis`) and low-temperature (`0.1`) inference.
* **Multi-Provider Portability:** Uses the OpenAI-compatible SDK to switch seamlessly between Google AI Studio (Gemini / Gemma), Groq, and OpenRouter.
* **Skill-Gap Analysis:** Extracts required skills, nice-to-have skills, missing skills, seniority, salary range, a 1–100 match score, and a tailored 2-sentence pitch.
* **Automated Prompt Evals:** Includes a golden-dataset evaluation suite (`tests/eval.py`) to verify schema integrity and score calibration across models.
* **Batch History & CSV Export:** Stores analyzed roles in session state and exports clean, pipe-delimited CSV reports via Pandas.

## Project Structure
```text
job-fit/
├── .env                  # Local API keys (ignored by Git)
├── .env.example          # Template for required environment variables
├── .gitignore            # Excludes secrets, virtual envs, and cache files
├── requirements.txt      # Python dependencies
├── README.md             # Project documentation & development log
├── schema.py             # Pydantic data models for strict JSON enforcement
├── analyzer.py           # Decoupled LLM client, system prompt, and provider config
├── parsers.py            # PDF resume text extraction helper
├── app.py                # Streamlit UI and CSV export handler
└── tests/
    └── eval.py           # Automated golden-dataset evaluation script
```

## Quickstart (Local Setup)

1. **Clone the repository**
   ```bash
   git clone https://github.com<your-username>/job-fit.git
   cd job-fit
   ```

2. **Create and activate a virtual environment**
   ```bash
   python -m venv venv
   # Windows:
   venv\Scripts\activate
   # macOS/Linux:
   source venv/bin/activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables**
   ```bash
   cp .env.example .env
   ```
   Open `.env` and add your free API key from Google AI Studio, Groq, or OpenRouter.

5. **Run automated prompt evaluations**
   ```bash
   python tests/eval.py
   ```

6. **Run the app**
   ```bash
   streamlit run app.py
   ```

## Deployment (Streamlit Community Cloud)
1. Push your code to GitHub (verify `.env` is not tracked).
2. Sign in at [share.streamlit.io](https://streamlit.io) and select the `job-fit` repository (`app.py`).
3. Open **Advanced settings -> Secrets** and add your key in TOML format:
   ```toml
   GEMINI_API_KEY = "your_api_key_here"
   ```
4. Click **Deploy**.

---

## Development Log
* **Stage 1 – Repo & Core Pipeline:** Initialized `job-fit` repository, defined `JobAnalysis` Pydantic schema, built Streamlit UI with multi-provider support and CSV export.
* **Stage 2 – Refactor & Automated Evals:** Decoupled LLM extraction logic into `analyzer.py` and added golden-dataset evaluation tests in `tests/eval.py`.
* **Stage 3 – PDF Resume Upload (Current):** Added `parsers.py` (`pypdf`) for PDF resume extraction, fixed local `st.secrets` fallback, and added editable text preview before analysis.
* **Stage 4 – Hardening, Guardrails & Observability (Current):** Created `Challenges.md` to track security/reliability fixes; added XML prompt-injection sandboxing, Chain-of-Thought `score_reasoning` rubric anchoring, client retries/timeouts, and latency/token telemetry.
* **Stage 5 – Privacy, CSV Hardening, Caching & Dynamic Role Calibration (Current):** Added automatic regex PII redaction (`parsers.py`), CSV formula-injection sanitization, SHA-256 request caching, and dynamic `job_family` classification + skill synonym normalization across SDE, AI, DE, Cloud, and FDE roles; documented all findings in `Challenges.md`.

**Stage 6 – Production Cloud Deployment & Multi-Provider Failover (Current):** Deployed live to Streamlit Community Cloud (`https://jb-fit-ai.streamlit.app/`) with managed secrets, automatic Groq failover on HTTP `429`/`503` spikes, regex PII redaction, SHA-256 caching, and sanitized CSV batch exports.

