from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from ..utils import normalize_whitespace, slugify
from .ocr import maybe_ocr_page
from .structure_detector import detect_hierarchy, is_heading
from .table_parser import parse_tables_from_page


@dataclass
class DocumentObject:
    document_id: str
    page: int
    section: str
    subsection: str
    content_type: str
    text: str
    source_method: str = "native_text"
    title: str | None = None


class PDFIngestion:
    def __init__(self, pdf_path: str | Path) -> None:
        self.pdf_path = Path(pdf_path)
        self.document_id = slugify(self.pdf_path.stem)

    def _coerce_lines(self, page_text: str) -> list[str]:
        return [line.strip() for line in page_text.splitlines() if line.strip()]

    def extract_page_objects(self, page_number: int, page_text: str) -> list[DocumentObject]:
        objects: list[DocumentObject] = []
        section, subsection = detect_hierarchy(page_text)
        lines = self._coerce_lines(page_text)
        buffer: list[str] = []

        for line in lines:
            if is_heading(line):
                if buffer:
                    text = " ".join(part for part in buffer if part)
                    if text:
                        objects.append(
                            DocumentObject(
                                document_id=self.document_id,
                                page=page_number,
                                section=section,
                                subsection=subsection,
                                content_type="paragraph",
                                text=normalize_whitespace(text),
                                source_method="native_text",
                            )
                        )
                    buffer = []
                section = line
                objects.append(
                    DocumentObject(
                        document_id=self.document_id,
                        page=page_number,
                        section=section,
                        subsection=subsection,
                        content_type="heading",
                        text=line,
                        source_method="native_text",
                    )
                )
                continue
            if not line:
                continue
            buffer.append(line)

        if buffer:
            text = " ".join(buffer)
            objects.append(
                DocumentObject(
                    document_id=self.document_id,
                    page=page_number,
                    section=section,
                    subsection=subsection,
                    content_type="paragraph",
                    text=normalize_whitespace(text),
                    source_method="native_text",
                )
            )
        return objects

    def extract(self) -> tuple[list[DocumentObject], list[dict[str, Any]]]:
        reader = PdfReader(str(self.pdf_path))
        objects: list[DocumentObject] = []
        tables: list[dict[str, Any]] = []

        for page_number, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text() or ""
            if not page_text.strip():
                page_text = maybe_ocr_page(page, page_number)
                source_method = "ocr"
            else:
                source_method = "native_text"

            page_objects = self.extract_page_objects(page_number, page_text)
            if page_objects:
                for obj in page_objects:
                    obj.source_method = source_method
                objects.extend(page_objects)

            section, subsection = detect_hierarchy(page_text)
            page_tables = parse_tables_from_page(page_text, page_number, section, subsection)
            tables.extend(page_tables)

        return objects, tables


def extract_document_objects(pdf_path: str | Path) -> list[DocumentObject]:
    return PDFIngestion(pdf_path).extract()[0]


def extract_tables(pdf_path: str | Path) -> list[dict[str, Any]]:
    return PDFIngestion(pdf_path).extract()[1]
