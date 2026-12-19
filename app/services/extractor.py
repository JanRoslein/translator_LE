"""
File Extractor - extract text from various file formats.

Consolidated from the previous `app_services/file_extractor.py` and
`app/services/extractor.py`. Supports TXT, PDF, DOC, DOCX, MD and accepts
raw bytes, file-like objects, or file paths.
"""

import os
import logging
from io import BytesIO
from pathlib import Path
from typing import Union

logger = logging.getLogger(__name__)

FileLike = Union[bytes, bytearray, BytesIO, Path, object]


class FileExtractor:
    """Extract text content from various file formats."""

    ALLOWED_EXTENSIONS = {'.txt', '.pdf', '.doc', '.docx', '.md', '.markdown'}

    def __init__(self):
        self.supported_extensions = {
            '.txt': self._extract_text,
            '.pdf': self._extract_pdf,
            '.doc': self._extract_doc,
            '.docx': self._extract_docx,
            '.md': self._extract_markdown,
            '.markdown': self._extract_markdown,
        }

    @staticmethod
    def _read_bytes(file_content: FileLike) -> bytes:
        """Normalize raw bytes / str / BytesIO / path into bytes."""
        if isinstance(file_content, (bytes, bytearray)):
            return bytes(file_content)
        if isinstance(file_content, str):
            return file_content.encode('utf-8')
        if isinstance(file_content, BytesIO):
            return file_content.read()
        if isinstance(file_content, Path):
            return file_content.read_bytes()
        if hasattr(file_content, 'read'):
            return file_content.read()
        return bytes(file_content)

    def extract(self, filename: str, file_content: FileLike, *,
                ocr: bool = False,
                ocr_model: str = None,
                ocr_base_url: str = None,
                ocr_api_key: str = None,
                ocr_dpi: int = None,
                llm_base_url: str = None,
                llm_api_key: str = None) -> str:
        """
        Extract text content from a file.

        Args:
            filename: Name of the file (used to determine type).
            file_content: Raw file content (bytes), BytesIO, Path or file-like.
            ocr: If True and the file is a PDF, transcribe scanned pages
                with a vision model (OCR) instead of reading a text layer.
            ocr_model: Vision model for OCR (default Config.OCR_MODEL /
                lfm3-vl-2b).
            ocr_base_url / ocr_api_key: OCR provider; falls back to
                Config.OCR_* then to llm_base_url / llm_api_key.
            ocr_dpi: Render DPI for OCR (default Config.OCR_DPI / 200).
            llm_base_url / llm_api_key: provider to fall back to for OCR.

        Returns:
            Extracted text content.

        Raises:
            ValueError: If file type is not supported.
        """
        file_ext = os.path.splitext(filename)[1].lower()
        if file_ext not in self.supported_extensions:
            raise ValueError(f"Unsupported file type: {file_ext}")

        raw = self._read_bytes(file_content)

        if ocr and file_ext == '.pdf':
            return self._extract_pdf_ocr(
                raw,
                model=ocr_model,
                base_url=ocr_base_url or llm_base_url,
                api_key=ocr_api_key or llm_api_key,
                dpi=ocr_dpi,
            )

        extractor = self.supported_extensions[file_ext]
        return extractor(raw)

    def _extract_pdf_ocr(self, raw: bytes, *, model=None, base_url=None,
                         api_key=None, dpi=None) -> str:
        """OCR a scanned PDF via a local vision-language model."""
        from config import Config
        from .ocr import OCRService

        service = OCRService(
            base_url=base_url or Config.OCR_BASE_URL or Config.LLM_BASE_URL,
            api_key=api_key or Config.OCR_API_KEY or Config.LLM_API_KEY,
            model=model or Config.OCR_MODEL,
            dpi=dpi or Config.OCR_DPI,
            max_pages=Config.OCR_MAX_PAGES,
        )
        return service.ocr_pdf(raw)

    # ------------------------------------------------------------------
    # Per-format extractors
    # ------------------------------------------------------------------
    def _extract_text(self, raw: bytes) -> str:
        try:
            return raw.decode('utf-8')
        except UnicodeDecodeError:
            return raw.decode('latin-1', errors='replace')

    def _extract_pdf(self, raw: bytes) -> str:
        try:
            import pymupdf  # PyMuPDF

            with pymupdf.open(stream=raw, filetype='pdf') as doc:
                parts = []
                for i, page in enumerate(doc, 1):
                    page_text = page.get_text().strip()
                    if page_text:
                        parts.append(f"--- Page {i} ---\n{page_text}")
                return "\n\n".join(parts)
        except ImportError:
            return self._simple_pdf_extract(raw)
        except Exception as e:
            logger.warning("PDF extraction failed, using fallback: %s", e)
            return f"[Error extracting PDF: {e}]\n\n[Raw bytes: {len(raw)} bytes]"

    @staticmethod
    def _simple_pdf_extract(raw: bytes) -> str:
        """Fallback for simple PDFs with an uncompressed text layer."""
        import re
        try:
            text = raw.decode('utf-8', errors='replace')
            text = re.sub(r'(\d+\s+\d+\s+Tj|BT|ET|TD|TJ)', '', text)
            text = re.sub(r'\d+\s+0\s+obj', '', text)
            return text
        except Exception:
            return "[Could not extract text from PDF. The PDF may be image-based or encrypted.]"

    def _extract_doc(self, raw: bytes) -> str:
        """Legacy binary DOC extraction via readable-text heuristic."""
        import re
        try:
            text = raw.decode('utf-8', errors='replace')
            segments = re.findall(r'[\x20-\x7e]{10,}', text)
            if segments:
                return "\n\n".join(segments[:100])
            return "[Could not extract text from legacy DOC file. Consider converting to DOCX.]"
        except Exception as e:
            return f"[Error extracting DOC file: {e}]"

    def _extract_docx(self, raw: bytes) -> str:
        try:
            from docx import Document

            doc = Document(BytesIO(raw))
            parts = [p.text for p in doc.paragraphs if p.text]
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        if cell.text:
                            parts.append(cell.text)
            return "\n\n".join(parts)
        except ImportError:
            return self._simple_docx_extract(raw)
        except Exception as e:
            logger.warning("DOCX extraction failed, using fallback: %s", e)
            return f"[Error extracting DOCX file: {e}]"

    @staticmethod
    def _simple_docx_extract(raw: bytes) -> str:
        """DOCX is a ZIP of XML; strip tags from word/document.xml."""
        import re
        import zipfile
        try:
            with zipfile.ZipFile(BytesIO(raw), 'r') as zf:
                if 'word/document.xml' not in zf.namelist():
                    return "[Could not extract text from DOCX file]"
                xml_content = zf.read('word/document.xml').decode('utf-8', errors='replace')
            text = re.sub(r'<[^>]+>', ' ', xml_content)
            text = re.sub(r'\s+', ' ', text).strip()
            return text[:100000]
        except Exception as e:
            return f"[Error extracting DOCX: {e}]"

    def _extract_markdown(self, raw: bytes) -> str:
        try:
            return raw.decode('utf-8')
        except UnicodeDecodeError:
            return raw.decode('latin-1', errors='replace')

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    def validate_file(self, filename: str, file_content: bytes) -> dict:
        """Validate file for extraction."""
        file_ext = os.path.splitext(filename)[1].lower()
        return {
            'supported': file_ext in self.supported_extensions,
            'file_type': file_ext,
            'size_bytes': len(file_content),
            'size_mb': len(file_content) / (1024 * 1024),
            'can_extract': file_ext in self.supported_extensions and len(file_content) > 0,
        }
