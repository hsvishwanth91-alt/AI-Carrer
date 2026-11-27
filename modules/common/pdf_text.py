"""PDF text extraction (in memory; nothing is written to disk)."""
from __future__ import annotations


def extract_pdf_text(data: bytes, max_pages: int = 15, max_characters: int = 30_000) -> str:
    """Extract a bounded amount of text from an in-memory, non-encrypted PDF.

    The routes enforce an upload-byte limit. This second layer limits pages and
    extracted characters so a small but unusually complex document cannot make
    the analyser process an unbounded amount of content.
    """
    if data[:5] != b"%PDF-":
        raise ValueError("That file is not a PDF.")
    text = ""
    pymupdf_error: Exception | None = None
    try:
        import pymupdf as fitz
        with fitz.open(stream=data, filetype="pdf") as doc:
            if doc.needs_pass:
                raise ValueError("The PDF is password protected.")
            chunks: list[str] = []
            remaining = max_characters
            for page_index in range(min(doc.page_count, max_pages)):
                page_text = doc[page_index].get_text()
                chunks.append(page_text[:remaining])
                remaining -= len(chunks[-1])
                if remaining <= 0:
                    break
            text = "\n".join(chunks)
    except ValueError:
        raise
    except Exception as exc:
        pymupdf_error = exc

    if not text.strip():
        try:
            from io import BytesIO

            from pypdf import PdfReader

            reader = PdfReader(BytesIO(data))
            if reader.is_encrypted:
                raise ValueError("The PDF is password protected.")
            chunks = []
            remaining = max_characters
            for page in reader.pages[:max_pages]:
                page_text = page.extract_text() or ""
                chunks.append(page_text[:remaining])
                remaining -= len(chunks[-1])
                if remaining <= 0:
                    break
            text = "\n".join(chunks)
        except ValueError:
            raise
        except Exception as exc:
            if pymupdf_error is not None:
                raise ValueError("The PDF could not be read. It may be corrupted.") from exc
            raise
    if len(text.strip()) < 30:
        raise ValueError("No text could be extracted. The PDF may be a scanned image; paste the text instead.")
    return text
