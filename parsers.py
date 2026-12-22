import re
from io import BytesIO
from pypdf import PdfReader

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "have", "will", "your",
    "are", "you", "our", "all", "can", "has", "not", "but", "was", "were", "been",
    "their", "they", "them", "who", "what", "when", "where", "which", "into",
    "about", "more", "other", "such", "than", "then", "also", "only", "over",
    "work", "working", "experience", "years", "year", "role", "team", "skills",
    "ability", "strong", "using", "used", "build", "building", "including",
}

EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_PATTERN = re.compile(
    r"(?:(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{2,4}\)?[-.\s]?)?\d{3,4}[-.\s]?\d{4})"
)
ADDRESS_PATTERN = re.compile(
    r"\b\d{1,5}\s+[A-Za-z0-9.\s]{2,30}\s+"
    r"(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Drive|Dr|Lane|Ln|Way|Court|Ct)\b\.?",
    re.IGNORECASE,
)

def redact_pii(text: str) -> str:
    redacted = EMAIL_PATTERN.sub("[REDACTED_EMAIL]", text)
    redacted = PHONE_PATTERN.sub("[REDACTED_PHONE]", redacted)
    redacted = ADDRESS_PATTERN.sub("[REDACTED_ADDRESS]", redacted)
    return redacted

def extract_text_from_pdf(file_bytes: bytes, auto_redact: bool = True) -> str:
    reader = PdfReader(BytesIO(file_bytes))
    pages = []
    for page in reader.pages:
        text = page.extract_text() or ""
        if text.strip():
            pages.append(text.strip())
    extracted = "\n\n".join(pages).strip()
    if not extracted:
        raise ValueError(
            "No selectable text found in this PDF (it may be a scanned image). "
            "Please paste the resume text manually."
        )
    return redact_pii(extracted) if auto_redact else extracted

def sanitize_csv_cell(value: object) -> object:
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return f"'{value}"
    return value

def _tokenize_technical(text: str) -> set[str]:
    tokens = re.findall(r"[a-zA-Z0-9+#.-]{2,}", text.lower())
    return {t.strip(".-") for t in tokens if len(t.strip(".-")) >= 2 and t.strip(".-") not in STOPWORDS}

def compute_lexical_overlap(resume_text: str, job_text: str) -> tuple[int, list[str]]:
    resume_tokens = _tokenize_technical(resume_text)
    job_tokens = _tokenize_technical(job_text)
    if not job_tokens:
        return 0, []
    shared = sorted(resume_tokens & job_tokens)
    overlap_pct = round((len(shared) / len(job_tokens)) * 100)
    return min(overlap_pct, 100), shared[:15]
