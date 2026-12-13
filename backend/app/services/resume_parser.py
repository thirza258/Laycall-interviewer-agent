import logging
from pathlib import Path
from io import BytesIO
from PyPDF2 import PdfReader 
from docx import Document
from docx.text.paragraph import Paragraph
from app.core.minio_client import MinIOClient

logger = logging.getLogger(__name__)


def _docx_text(container):
    """Read paragraphs and table cells in order, including nested tables."""
    for block in container.iter_inner_content():
        if isinstance(block, Paragraph):
            if block.text.strip():
                yield block.text
        else:
            seen_cells = set()
            for row in block.rows:
                for cell in row.cells:
                    if cell._tc not in seen_cells:
                        seen_cells.add(cell._tc)
                        yield from _docx_text(cell)

MAX_PDF_PAGES = 200
MAX_EXTRACTED_CHARS = 300_000


def extract_text_from_pdf_bytes(content: bytes) -> str:
    """Extract text from PDF bytes, bounded against pathological documents."""
    try:
        reader = PdfReader(BytesIO(content))
        if len(reader.pages) > MAX_PDF_PAGES:
            logger.warning("Rejected PDF with %s pages", len(reader.pages))
            return ""
        chunks: list[str] = []
        total = 0
        for page in reader.pages:
            text = page.extract_text() or ""
            chunks.append(text)
            total += len(text)
            if total >= MAX_EXTRACTED_CHARS:
                break
        return "\n".join(chunks)[:MAX_EXTRACTED_CHARS].strip()
    except Exception as e:
        logger.error(f"Failed to extract text from PDF bytes: {e}")
        return ""

def extract_text_from_docx_bytes(content: bytes) -> str:
    """Extract text from DOCX bytes."""
    try:
        doc = Document(BytesIO(content))
        text = "\n".join(_docx_text(doc))[:MAX_EXTRACTED_CHARS]
        return text.strip()
    except Exception as e:
        logger.error(f"Failed to extract text from DOCX bytes: {e}")
        return ""


def extract_text_from_txt_bytes(content: bytes) -> str:
    """Decode a UTF-8 text resume, tolerating a BOM."""
    try:
        return content.decode("utf-8-sig").strip()
    except UnicodeDecodeError as e:
        logger.warning(f"Text resume is not valid UTF-8: {e}")
        return ""

def extract_text_from_file_path(file_path: str) -> str:
    """Extract text from a local file path using PyPDF2."""
    ext = Path(file_path).suffix.lower()
    
    if ext == ".pdf":
        try:
            reader = PdfReader(file_path)  # ← PyPDF2 usage
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
            return text.strip()
        except Exception as e:
            logger.error(f"Failed to extract text from PDF {file_path}: {e}")
            return ""
    elif ext == ".docx":
        try:
            doc = Document(file_path)
            text = "\n".join(_docx_text(doc))
            return text.strip()
        except Exception as e:
            logger.error(f"Failed to extract text from DOCX {file_path}: {e}")
            return ""
    elif ext == ".txt":
        try:
            return Path(file_path).read_text(encoding="utf-8-sig").strip()
        except Exception as e:
            logger.error(f"Failed to read text resume {file_path}: {e}")
            return ""
    return ""

def extract_resume_text_from_minio(object_name: str) -> str:
    """
    Extract text from a file stored in MinIO.
    Downloads to temp file, extracts, then cleans up.
    """
    ext = Path(object_name).suffix.lower()
    temp_path = None
    
    try:
        temp_path = MinIOClient.download_to_temp(object_name)
        
        if ext in [".pdf", ".docx", ".txt"]:
            return extract_text_from_file_path(temp_path)
        else:
            logger.warning(f"Unsupported extension for extraction: {ext}")
            return ""
    finally:
        if temp_path and Path(temp_path).exists():
            Path(temp_path).unlink()

def extract_resume_text_from_bytes(content: bytes, filename: str) -> str:
    """Extract text from file bytes (for in-memory processing)."""
    ext = Path(filename).suffix.lower()
    
    if ext == ".pdf":
        return extract_text_from_pdf_bytes(content)  # ← Uses PyPDF2
    elif ext == ".docx":
        return extract_text_from_docx_bytes(content)
    elif ext == ".txt":
        return extract_text_from_txt_bytes(content)
    else:
        logger.warning(f"Unsupported extension for extraction: {ext}")
        return ""
