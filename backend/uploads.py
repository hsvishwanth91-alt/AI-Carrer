"""Validation shared by the in-memory PDF upload endpoints."""
from __future__ import annotations

from fastapi import HTTPException, UploadFile

PDF_CONTENT_TYPES = {"application/pdf", "application/x-pdf"}


async def read_pdf_upload(file: UploadFile, max_upload_mb: int) -> bytes:
    """Read one bounded PDF upload without writing it to disk."""
    content_type = (file.content_type or "").lower().split(";", 1)[0].strip()
    if content_type not in PDF_CONTENT_TYPES:
        raise HTTPException(415, "Upload a PDF file (application/pdf).")
    limit = max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File is larger than {max_upload_mb} MB.")
    if not data.startswith(b"%PDF-"):
        raise HTTPException(422, "That file is not a PDF.")
    return data
