import os
from openai import OpenAI
from schema import JobAnalysis

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/" + "/v1beta/openai/"
GROQ_BASE_URL = "https://groq.com" + "/openai/v1"
OPENROUTER_BASE_URL = "https://openrouter.ai" + "/api/v1"

PROVIDERS = {
    "Gemini (AI Studio)": {
        "base_url": GEMINI_BASE_URL,
        "env_key": "GEMINI_API_KEY",
        "default_model": "gemini-2.5-flash",
    },
    "Groq": {
        "base_url": GROQ_BASE_URL,
        "env_key": "GROQ_API_KEY",
        "default_model": "openai/gpt-oss-120b",
    },
    "OpenRouter": {
        "base_url": OPENROUTER_BASE_URL,
        "env_key": "OPENROUTER_API_KEY",
        "default_model": "google/gemma-3-27b-it:free",
    },
}

SYSTEM_PROMPT = (
    "You are a precise technical recruiter and data extractor. "
    "Analyze the candidate resume against the job description and return strictly valid JSON. "
    "Rules:\n"
    "1. Only list skills explicitly mentioned in the job posting.\n"
    "2. Only mark a skill as missing if it is in required_skills and absent from the resume.\n"
    "3. Keep tailored_pitch to exactly two clear, professional sentences."
)


def get_api_key(provider_name: str, st_secrets: dict | None = None) -> str:
    env_key = PROVIDERS[provider_name]["env_key"]
    if os.environ.get(env_key):
        return os.environ[env_key]
    if st_secrets and st_secrets.get(env_key):
        return st_secrets[env_key]
    return ""


def analyze_job(
    job_description: str,
    my_resume: str,
    api_key: str,
    base_url: str,
    model: str,
) -> JobAnalysis:
    client = OpenAI(base_url=base_url, api_key=api_key)
    completion = client.beta.chat.completions.parse(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"RESUME:\n{my_resume}\n\nJOB DESCRIPTION:\n{job_description}",
            },
        ],
        response_format=JobAnalysis,
        temperature=0.1,
    )
    parsed = completion.choices[0].message.parsed
    if parsed is None:
        raise ValueError("Model returned an empty structured response.")
    return parsed
