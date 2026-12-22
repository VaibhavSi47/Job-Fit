from io import BytesIO
from pypdf import PdfReader

def extract_text_from_pdf(file_bytes: bytes) -> str:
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
    return extracted
