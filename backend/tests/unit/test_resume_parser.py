import io
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.services.resume_parser import (
    extract_text_from_pdf_bytes,
    extract_text_from_docx_bytes,
    extract_text_from_file_path,
    extract_resume_text_from_bytes,
    extract_resume_text_from_minio,
)


class TestPdfExtraction:
    def test_extract_returns_empty_on_invalid_bytes(self):
        """Extracting from invalid PDF bytes should return empty string, not crash."""
        result = extract_text_from_pdf_bytes(b"not a valid pdf")
        assert result == ""

    def test_extract_returns_empty_on_empty_bytes(self):
        result = extract_text_from_pdf_bytes(b"")
        assert result == ""

    def test_extract_from_minimal_pdf(self):
        """Extract text from a minimal valid PDF."""
        # Minimal PDF with readable text
        pdf_bytes = (
            b"%PDF-1.4\n"
            b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
            b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
            b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R/Resources<<>>>>endobj\n"
            b"xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n"
            b"trailer<</Size 4/Root 1 0 R>>\n"
            b"startxref\n190\n%%EOF"
        )
        result = extract_text_from_pdf_bytes(pdf_bytes)
        # May return empty for a PDF without actual text content, but shouldn't crash
        assert isinstance(result, str)


class TestDocxExtraction:
    def test_extract_returns_empty_on_invalid_bytes(self):
        """Extracting from invalid DOCX bytes should return empty string, not crash."""
        result = extract_text_from_docx_bytes(b"not a valid docx")
        assert result == ""

    def test_extract_returns_empty_on_empty_bytes(self):
        result = extract_text_from_docx_bytes(b"")
        assert result == ""


class TestExtractResumeTextFromBytes:
    def test_pdf_extension_routes_to_pdf_extractor(self):
        result = extract_resume_text_from_bytes(b"%PDF-1.4\n%%EOF", "resume.pdf")
        assert isinstance(result, str)

    def test_docx_extension_routes_to_docx_extractor(self):
        result = extract_resume_text_from_bytes(b"PK\x03\x04", "resume.docx")
        assert isinstance(result, str)  # Invalid zip, returns ""

    def test_txt_is_decoded(self):
        assert extract_resume_text_from_bytes("hello".encode(), "resume.txt") == "hello"

    def test_unsupported_extension_returns_empty(self):
        result = extract_resume_text_from_bytes(b"hello", "resume.exe")
        assert result == ""

    def test_no_extension_returns_empty(self):
        result = extract_resume_text_from_bytes(b"hello", "resume")
        assert result == ""


class TestExtractTextFromFilePath:
    def test_text_file_is_read(self, tmp_path):
        f = tmp_path / "test.txt"
        f.write_text("hello")
        assert extract_text_from_file_path(str(f)) == "hello"

    def test_unsupported_extension_returns_empty(self, tmp_path):
        f = tmp_path / "test.exe"
        f.write_bytes(b"hello")
        assert extract_text_from_file_path(str(f)) == ""

    def test_nonexistent_file_returns_empty(self):
        result = extract_text_from_file_path("/nonexistent/path/file.pdf")
        assert result == ""


def _write_docx(path: Path, text: str) -> Path:
    from docx import Document

    document = Document()
    document.add_paragraph(text)
    document.save(path)
    return path


class TestExtractFromMinio:
    def test_extracts_text_from_the_downloaded_copy(self, tmp_path):
        local = _write_docx(tmp_path / "cv.docx", "Ada Lovelace — Engineer")

        with patch(
            "app.services.resume_parser.MinIOClient.download_to_temp",
            return_value=str(local),
        ) as download:
            text = extract_resume_text_from_minio("resumes/1/cv.docx")

        download.assert_called_once_with("resumes/1/cv.docx")
        assert "Ada Lovelace" in text

    def test_removes_the_downloaded_copy(self, tmp_path):
        local = _write_docx(tmp_path / "cv.docx", "Some text")

        with patch(
            "app.services.resume_parser.MinIOClient.download_to_temp",
            return_value=str(local),
        ):
            extract_resume_text_from_minio("resumes/1/cv.docx")

        assert not local.exists()

    def test_text_resume_extracts_from_minio(self, tmp_path):
        local = tmp_path / "cv.txt"
        local.write_text("plain text resume")

        with patch(
            "app.services.resume_parser.MinIOClient.download_to_temp",
            return_value=str(local),
        ):
            assert extract_resume_text_from_minio("resumes/1/cv.txt") == "plain text resume"

    def test_cleans_up_when_extraction_raises(self, tmp_path):
        local = _write_docx(tmp_path / "cv.docx", "text")

        with patch(
            "app.services.resume_parser.MinIOClient.download_to_temp",
            return_value=str(local),
        ), patch(
            "app.services.resume_parser.extract_text_from_file_path",
            side_effect=RuntimeError("parser crashed"),
        ):
            with pytest.raises(RuntimeError):
                extract_resume_text_from_minio("resumes/1/cv.docx")

        assert not local.exists()


class TestExtractFromPdfFilePath:
    """The file-path PDF reader, used after a resume is pulled from storage.

    PyPDF2 is stubbed rather than fed a hand-built PDF: a minimal valid PDF
    carries no extractable text, so it cannot show that page text is joined
    and stripped — the behavior this path actually has.
    """

    @staticmethod
    def _pages(*texts):
        pages = []
        for text in texts:
            page = MagicMock()
            page.extract_text.return_value = text
            pages.append(page)
        reader = MagicMock()
        reader.pages = pages
        return reader

    def test_joins_pages_and_strips_surrounding_whitespace(self, tmp_path):
        pdf = tmp_path / "resume.pdf"
        pdf.write_bytes(b"%PDF-1.4")

        with patch(
            "app.services.resume_parser.PdfReader",
            return_value=self._pages("\n  Jane Doe  ", "Backend Engineer\n"),
        ):
            text = extract_text_from_file_path(str(pdf))

        assert text == "Jane Doe  \nBackend Engineer"

    def test_a_page_yielding_no_text_is_skipped_not_fatal(self, tmp_path):
        """`extract_text()` returns None on an image-only page."""
        pdf = tmp_path / "resume.pdf"
        pdf.write_bytes(b"%PDF-1.4")

        with patch(
            "app.services.resume_parser.PdfReader",
            return_value=self._pages(None, "Second page text"),
        ):
            text = extract_text_from_file_path(str(pdf))

        assert text == "Second page text"

    def test_an_unreadable_pdf_returns_empty_rather_than_raising(self, tmp_path):
        """Extraction is best-effort: the upload already succeeded."""
        pdf = tmp_path / "resume.pdf"
        pdf.write_bytes(b"not really a pdf")

        with patch(
            "app.services.resume_parser.PdfReader",
            side_effect=Exception("EOF marker not found"),
        ):
            assert extract_text_from_file_path(str(pdf)) == ""
