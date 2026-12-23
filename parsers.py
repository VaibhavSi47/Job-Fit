import base64
import hashlib
import hmac
import json
import re
import secrets
from html.parser import HTMLParser
from io import BytesIO
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from pypdf import PdfReader
from schema import JobAnalysis

MAX_BATCH_JOBS = 10
MAX_RESUME_VARIANTS = 5
VAULT_PBKDF2_ITERATIONS = 200_000

EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

# Requires explicit international '+' prefix, parenthesized area code, or standard 10-digit grouping
# so employment date ranges like "2021 - 2024" are never mistakenly redacted.
PHONE_PATTERN = re.compile(
    r"(?<!\d)(?:\+\d{1,3}[-.\s]?)?(?:\(\d{2,4}\)[-.\s]?|\d{3}[-.\s])\d{3}[-.\s]\d{4}(?!\d)"
)

ADDRESS_PATTERN = re.compile(
    r"\b\d{1,5}\s+[A-Za-z0-9.\s]{2,30}\s+"
    r"(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Drive|Dr|Lane|Ln|Way|Court|Ct)\b\.?",
    re.IGNORECASE,
)

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "have", "will", "your",
    "are", "you", "our", "all", "can", "has", "not", "but", "was", "were", "been",
    "their", "they", "them", "who", "what", "when", "where", "which", "into",
    "about", "more", "other", "such", "than", "then", "also", "only", "over",
    "work", "working", "experience", "years", "year", "role", "team", "skills",
    "ability", "strong", "using", "used", "build", "building", "including",
}


class _JobPageTextExtractor(HTMLParser):
    """Strips navigation, scripts, styles, forms, and footer boilerplate from HTML job pages."""

    SKIP_TAGS = {
        "script", "style", "nav", "footer", "header", "aside",
        "noscript", "svg", "form", "label", "select", "option", "button", "input", "textarea",
    }
    BLOCK_TAGS = {"p", "div", "section", "article", "li", "h1", "h2", "h3", "h4", "br", "tr"}
    CUTOFF_MARKERS = ("apply for this job", "submit application", "create a job alert")

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_lower = tag.lower()
        if tag_lower in self.SKIP_TAGS:
            self._skip_depth += 1
        elif self._skip_depth == 0 and tag_lower in self.BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag_lower = tag.lower()
        if tag_lower in self.SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            cleaned = data.strip()
            if cleaned:
                self._chunks.append(cleaned + " ")

    def get_clean_text(self) -> str:
        raw = "".join(self._chunks)
        cleaned_lines: list[str] = []
        for line in raw.splitlines():
            normalized = re.sub(r"[ \t]+", " ", line).strip()
            if not normalized:
                continue
            if any(marker in normalized.lower() for marker in self.CUTOFF_MARKERS):
                break
            cleaned_lines.append(normalized)
        return "\n".join(cleaned_lines)

def redact_pii(text: str) -> str:
    redacted = EMAIL_PATTERN.sub("[REDACTED_EMAIL]", text)
    redacted = PHONE_PATTERN.sub("[REDACTED_PHONE]", redacted)
    redacted = ADDRESS_PATTERN.sub("[REDACTED_ADDRESS]", redacted)
    return redacted


def extract_text_from_pdf(file_bytes: bytes, auto_redact: bool = True) -> str:
    reader = PdfReader(BytesIO(file_bytes))
    pages = []
    for page in reader.pages:
        try:
            text = page.extract_text(extraction_mode="layout") or ""
        except TypeError:
            text = page.extract_text() or ""

        if text.strip():
            cleaned_lines = [re.sub(r"[ \t]{3,}", "  ", line).rstrip() for line in text.splitlines()]
            pages.append("\n".join(line for line in cleaned_lines if line.strip()))

    extracted = "\n\n".join(pages).strip()
    if not extracted:
        raise ValueError(
            "No selectable text found in this PDF (it may be a scanned image). "
            "Please paste the resume text manually."
        )
    return redact_pii(extracted) if auto_redact else extracted


def extract_text_from_url(url: str, timeout: float = 12.0) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Please enter a valid http:// or https:// job posting URL.")

    req = Request(
        url.strip(),
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml",
        },
    )
    try:
        with urlopen(req, timeout=timeout) as response:
            content_type = response.headers.get("Content-Type", "")
            if "text/html" not in content_type and "application/xhtml" not in content_type:
                raise ValueError(f"URL returned unsupported content type: {content_type}")
            html = response.read(500_000).decode("utf-8", errors="ignore")
    except Exception as exc:
        raise ValueError(
            f"Could not fetch job URL ({exc}). Many job boards block automated requests—"
            "switch to 'Paste Text' and copy-paste the posting directly."
        ) from exc

    parser = _JobPageTextExtractor()
    parser.feed(html)
    clean_text = parser.get_clean_text()

    if len(clean_text) < 120:
        raise ValueError(
            "Page loaded with minimal readable text (likely JavaScript-rendered or login-walled). "
            "Please switch to 'Paste Text' and paste the job description manually."
        )
    return clean_text


def split_batch_jobs(raw_batch_text: str) -> list[str]:
    chunks = re.split(r"\n\s*---+\s*\n", raw_batch_text.strip())
    cleaned = [c.strip() for c in chunks if c.strip()]
    if not cleaned:
        raise ValueError(
            "No valid job postings found. Separate multiple job descriptions with '---' on its own line."
        )
    if len(cleaned) > MAX_BATCH_JOBS:
        raise ValueError(
            f"Batch limit exceeded ({len(cleaned)} jobs). Please submit at most {MAX_BATCH_JOBS} postings per batch."
        )
    return cleaned


def parse_resume_variants(raw_variants_text: str) -> list[tuple[str, str]]:
    """Splits text-based resume variants separated by '---' into (label, text) pairs."""
    chunks = re.split(r"\n\s*---+\s*\n", raw_variants_text.strip())
    cleaned = [c.strip() for c in chunks if c.strip()]
    if len(cleaned) < 2:
        raise ValueError(
            "Provide at least 2 resume variants separated by '---' on its own line (or upload 2+ PDFs)."
        )
    if len(cleaned) > MAX_RESUME_VARIANTS:
        raise ValueError(
            f"Variant limit exceeded ({len(cleaned)} resumes). Compare at most {MAX_RESUME_VARIANTS} variants per run."
        )

    variants: list[tuple[str, str]] = []
    for idx, chunk in enumerate(cleaned, start=1):
        lines = chunk.splitlines()
        first_line = lines[0].strip()
        if first_line.lower().startswith("variant:") and len(lines) > 1:
            label = first_line.split(":", 1)[1].strip() or f"Variant {idx}"
            body = "\n".join(lines[1:]).strip()
        else:
            label = f"Variant {idx}"
            body = chunk
        if body:
            variants.append((label, body))
    return variants


def sanitize_csv_cell(value: object) -> object:
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return f"'{value}"
    return value


def _tokenize_technical(text: str) -> set[str]:
    tokens = re.findall(r"[a-zA-Z0-9+#.-]{2,}", text.lower())
    return {
        t.strip(".-")
        for t in tokens
        if len(t.strip(".-")) >= 2 and t.strip(".-") not in STOPWORDS
    }


def compute_lexical_overlap(resume_text: str, job_text: str) -> tuple[int, list[str]]:
    resume_tokens = _tokenize_technical(resume_text)
    job_tokens = _tokenize_technical(job_text)
    if not job_tokens:
        return 0, []
    shared = sorted(resume_tokens & job_tokens)
    overlap_pct = round((len(shared) / len(job_tokens)) * 100)
    return min(overlap_pct, 100), shared[:15]


def _derive_vault_keys(username: str, passphrase: str, salt: bytes) -> tuple[bytes, bytes]:
    credential = f"{username.strip().lower()}:{passphrase}".encode("utf-8")
    material = hashlib.pbkdf2_hmac("sha256", credential, salt, VAULT_PBKDF2_ITERATIONS, dklen=64)
    return material[:32], material[32:]


def _keystream_xor(data: bytes, enc_key: bytes, nonce: bytes) -> bytes:
    output = bytearray(len(data))
    counter = 0
    offset = 0
    while offset < len(data):
        block = hashlib.sha256(enc_key + nonce + counter.to_bytes(4, "big")).digest()
        chunk_len = min(32, len(data) - offset)
        for i in range(chunk_len):
            output[offset + i] = data[offset + i] ^ block[i]
        offset += chunk_len
        counter += 1
    return bytes(output)


def encrypt_workspace_vault(
    username: str,
    passphrase: str,
    api_keys: dict[str, str],
    default_resume: str,
    history: list[dict],
    cache: dict[str, dict],
) -> str:
    clean_user = username.strip()
    if not clean_user or len(passphrase) < 6:
        raise ValueError("Enter a username and a passphrase of at least 6 characters.")

    payload = {
        "vault_version": "1.0",
        "username": clean_user,
        "api_keys": {k: v for k, v in api_keys.items() if v.strip()},
        "default_resume": default_resume,
        "history": history,
        "cache": cache,
    }
    plaintext = json.dumps(payload).encode("utf-8")
    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(16)
    enc_key, mac_key = _derive_vault_keys(clean_user, passphrase, salt)
    ciphertext = _keystream_xor(plaintext, enc_key, nonce)
    tag = hmac.new(mac_key, salt + nonce + ciphertext, hashlib.sha256).digest()

    envelope = {
        "format": "jobfit-vault-v1",
        "username": clean_user,
        "salt": base64.b64encode(salt).decode("ascii"),
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
        "mac": base64.b64encode(tag).decode("ascii"),
    }
    return json.dumps(envelope, indent=2)


def decrypt_workspace_vault(raw_bytes: bytes, username: str, passphrase: str) -> dict:
    clean_user = username.strip()
    if not clean_user or not passphrase:
        raise ValueError("Enter both your username and passphrase to unlock the vault.")

    try:
        envelope = json.loads(raw_bytes.decode("utf-8"))
        if envelope.get("format") != "jobfit-vault-v1":
            raise ValueError("Unrecognized vault file format.")
        salt = base64.b64decode(envelope["salt"])
        nonce = base64.b64decode(envelope["nonce"])
        ciphertext = base64.b64decode(envelope["ciphertext"])
        expected_mac = base64.b64decode(envelope["mac"])
    except Exception as exc:
        raise ValueError("Corrupted or invalid .vault file.") from exc

    enc_key, mac_key = _derive_vault_keys(clean_user, passphrase, salt)
    actual_mac = hmac.new(mac_key, salt + nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(actual_mac, expected_mac):
        raise ValueError("Invalid username/passphrase or tampered vault file.")

    try:
        plaintext = _keystream_xor(ciphertext, enc_key, nonce)
        data = json.loads(plaintext.decode("utf-8"))
    except Exception as exc:
        raise ValueError("Failed to decode decrypted workspace payload.") from exc

    validated_history: list[dict] = []
    rebuilt_cache: dict[str, dict] = {}
    for row in data.get("history", []):
        if not isinstance(row, dict):
            continue
        JobAnalysis.model_validate(row)
        validated_history.append(row)
        if row.get("cache_key"):
            rebuilt_cache[row["cache_key"]] = row

    return {
        "username": data.get("username", clean_user),
        "api_keys": data.get("api_keys", {}),
        "default_resume": data.get("default_resume", ""),
        "history": validated_history,
        "cache": rebuilt_cache,
    }
