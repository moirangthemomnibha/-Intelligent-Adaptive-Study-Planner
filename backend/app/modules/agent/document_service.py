"""Extract readable text from uploaded study material."""

import io
from zipfile import BadZipFile, ZipFile
from pathlib import Path

from pypdf import PdfReader
from docx import Document
from pptx import Presentation


MAX_FILE_SIZE = 15 * 1024 * 1024

MAX_CHARACTERS = 50000

IMAGE_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".bmp",
    ".tif",
    ".tiff",
    ".heic",
}

STRUCTURED_EXTENSIONS = {".pdf", ".docx", ".pptx"}


def _decode_text(file_bytes: bytes) -> str:
    """Decode a text-like file, whatever its extension."""

    for encoding in ("utf-8-sig", "utf-16", "latin-1"):

        try:
            text = file_bytes.decode(encoding)
        except (UnicodeDecodeError, UnicodeError):
            continue

        return text.replace("\x00", "")

    return ""


def _looks_binary(text: str) -> bool:
    """Reject files that decode into unreadable symbols."""

    sample = text[:4000]

    if not sample.strip():
        return True

    printable = sum(
        1
        for character in sample
        if character.isprintable() or character in "\n\r\t"
    )

    return printable / len(sample) < 0.85


def _normalise(text: str) -> str:
    lines = [line.rstrip() for line in text.splitlines()]

    cleaned = "\n".join(lines)

    while "\n\n\n" in cleaned:
        cleaned = cleaned.replace("\n\n\n", "\n\n")

    return cleaned.strip()


def extract_document_text(
    filename: str,
    file_bytes: bytes,
) -> dict:
    """Return the readable text of a file of any extension."""

    extension = Path(filename).suffix.lower()

    if not file_bytes:
        raise ValueError("The uploaded file is empty.")

    if len(file_bytes) > MAX_FILE_SIZE:
        raise ValueError("Files must be 15 MB or smaller.")

    if extension in IMAGE_EXTENSIONS:
        raise ValueError(
            "Pictures need the AI vision model to be read. "
            "Upload notes, slides, PDFs or text files instead."
        )

    if extension in {".docx", ".pptx"}:
        try:
            with ZipFile(io.BytesIO(file_bytes)) as archive:
                entries = archive.infolist()
                if len(entries) > 1500 or sum(item.file_size for item in entries) > 60 * 1024 * 1024:
                    raise ValueError("The document expands beyond the supported size.")
        except BadZipFile:
            raise ValueError("The file is not a valid Office document.") from None

    if extension == ".pdf":

        reader = PdfReader(io.BytesIO(file_bytes))

        text = "\n".join(
            page.extract_text() or ""
            for page in reader.pages
        )

    elif extension == ".docx":

        document = Document(io.BytesIO(file_bytes))

        text = "\n".join(
            paragraph.text
            for paragraph in document.paragraphs
        )

    elif extension == ".pptx":

        presentation = Presentation(io.BytesIO(file_bytes))

        slides = []

        for slide in presentation.slides:
            for shape in slide.shapes:
                if hasattr(shape, "text"):
                    slides.append(shape.text)

        text = "\n".join(slides)

    else:

        text = _decode_text(file_bytes)

        if _looks_binary(text):
            raise ValueError(
                "No readable text found in this file. "
                "PDF, DOCX, PPTX, TXT, MD, CSV, JSON and "
                "most code or markup files work."
            )

    text = _normalise(text)

    if not text:
        raise ValueError("No readable text found in this file.")

    truncated = len(text) > MAX_CHARACTERS

    if truncated:
        text = text[:MAX_CHARACTERS]

    return {
        "filename": filename or "attached file",
        "extension": extension,
        "text": text,
        "characters": len(text),
        "truncated": truncated,
    }
