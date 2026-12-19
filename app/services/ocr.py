"""
OCR service for scanned documents (no text layer).

Renders PDF pages to images at a reasonable DPI and transcribes them with a
local vision-language model (default ``lfm3-vl-2b``) over an
OpenAI-compatible chat endpoint. The OCR model is independent of the
translation model; OCR provider base URL / API key default to the translation
provider.

Flow for a scanned PDF:
    scanned PDF --render page->PNG--> VLM (OCR) --> plain text
                                                     --> translation model
"""

import base64
import logging
from typing import Iterator, List, Optional, Tuple

from openai import OpenAI

from .llm_client import normalize_base_url, _extract_message_text

logger = logging.getLogger(__name__)


class OCRError(RuntimeError):
    """Raised when OCR cannot be performed."""


# Vision-model transcription prompt: exact, no commentary, reading order.
OCR_PROMPT = (
    "You are an OCR engine. Transcribe ALL text in this image exactly as it "
    "appears, in natural reading order (and across columns if any). Preserve "
    "numbers, names, dates, punctuation, spelling (including errors), "
    "accents and line breaks. Do NOT translate, summarize, correct, or add "
    "anything. Output ONLY the transcribed text. If there is no text, output "
    "an empty string."
)

DEFAULT_OCR_MODEL = 'lfm3-vl-2b'
DEFAULT_OCR_DPI = 200          # reasonable image quality for OCR
MIN_RENDER_DPI = 100
MAX_RENDER_DPI = 400


def render_pdf_pages_png(raw: bytes, dpi: int = DEFAULT_OCR_DPI,
                         max_pages: Optional[int] = None) -> Iterator[Tuple[int, bytes]]:
    """Yield (page_number, PNG bytes) for each PDF page, rendered at `dpi`.

    Uses PyMuPDF; pages rendered without alpha at a quality suitable for OCR.
    """
    try:
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz  # type: ignore
    except ImportError as e:
        raise OCRError("PyMuPDF (pymupdf) is required for OCR") from e

    dpi = max(MIN_RENDER_DPI, min(int(dpi or DEFAULT_OCR_DPI), MAX_RENDER_DPI))
    try:
        doc = fitz.open(stream=raw, filetype='pdf')
    except Exception as e:
        raise OCRError(f"Could not open PDF for OCR: {e}") from e

    try:
        n = len(doc)
        limit = n if max_pages is None else min(n, int(max_pages))
        for i in range(limit):
            page = doc[i]
            pix = page.get_pixmap(dpi=dpi, alpha=False)
            png = pix.tobytes('png')
            logger.debug("Rendered page %d/%d at %d DPI (%d bytes PNG)",
                         i + 1, n, dpi, len(png))
            yield i + 1, png
    finally:
        doc.close()


class OCRService:
    """Transcribe images / scanned pages with a local OpenAI-compatible VLM."""

    def __init__(
        self,
        base_url: str = None,
        api_key: str = None,
        model: str = None,
        timeout: float = None,
        dpi: int = DEFAULT_OCR_DPI,
        max_tokens: int = None,
        max_pages: Optional[int] = None,
    ):
        self.base_url = normalize_base_url(base_url) if base_url else base_url
        self.api_key = api_key or 'not-needed'
        self.model = model or DEFAULT_OCR_MODEL
        self.timeout = timeout or 1000
        self.dpi = dpi or DEFAULT_OCR_DPI
        self.max_tokens = max_tokens or 32768
        self.max_pages = max_pages

    def _client(self) -> OpenAI:
        return OpenAI(
            base_url=self.base_url,
            api_key=self.api_key,
            timeout=self.timeout,
            max_retries=1,
        )

    def ocr_image_png(self, png_bytes: bytes) -> str:
        """Transcribe a single PNG image to text via the vision model."""
        b64 = base64.b64encode(png_bytes).decode('ascii')
        data_url = f"data:image/png;base64,{b64}"
        try:
            resp = self._client().chat.completions.create(
                model=self.model,
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": OCR_PROMPT},
                        {"type": "image_url", "image_url": {"url": data_url}},
                    ],
                }],
                temperature=0,
                max_tokens=self.max_tokens,
            )
            msg = resp.choices[0].message if resp.choices else None
            return _extract_message_text(msg).strip()
        except Exception as e:
            logger.error("OCR vision call failed (model=%s base_url=%s): %s",
                         self.model, self.base_url, e)
            raise OCRError(f"OCR failed: {e}") from e

    def ocr_pdf(self, raw_pdf: bytes) -> str:
        """Render every page and OCR it; return concatenated text."""
        parts: List[str] = []
        total_pages = 0
        for page_no, png in render_pdf_pages_png(raw_pdf, dpi=self.dpi,
                                                 max_pages=self.max_pages):
            total_pages += 1
            text = self.ocr_image_png(png)
            parts.append(text)
            logger.info("OCR page %d done (%d chars)", page_no, len(text))
        logger.info("OCR complete: %d pages", total_pages)
        return "\n\n".join(p for p in parts if p).strip()
