from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from docx import Document


@dataclass
class DocumentChunk:
    chunk_id: str
    source: str
    heading: str
    text: str
    metadata: dict[str, str]


class DocumentIngestionService:
    def parse_docx(self, path: Path) -> list[DocumentChunk]:
        document = Document(str(path))
        chunks: list[DocumentChunk] = []
        current_heading = path.stem
        buffer: list[str] = []

        def flush() -> None:
            if not buffer:
                return
            text = "\n".join(buffer).strip()
            if len(text) < 20:
                buffer.clear()
                return
            digest = hashlib.sha1(f"{path.name}:{current_heading}:{text[:200]}".encode()).hexdigest()[:12]
            chunks.append(
                DocumentChunk(
                    chunk_id=digest,
                    source=path.name,
                    heading=current_heading,
                    text=text,
                    metadata={"source_path": str(path), "heading": current_heading},
                )
            )
            buffer.clear()

        for paragraph in document.paragraphs:
            text = paragraph.text.strip()
            if not text:
                continue
            style = paragraph.style.name.lower() if paragraph.style else ""
            looks_like_heading = "heading" in style or re.match(r"^(\d+(\.\d+)*|[A-Z][A-Z\s]{5,})", text)
            if looks_like_heading and buffer:
                flush()
                current_heading = text[:140]
            elif looks_like_heading:
                current_heading = text[:140]
            else:
                buffer.append(text)
        flush()
        return chunks

    def ingest_folder(self, folder: Path, output_path: Path) -> list[DocumentChunk]:
        chunks: list[DocumentChunk] = []
        for path in folder.glob("*.docx"):
            chunks.extend(self.parse_docx(path))
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps([asdict(chunk) for chunk in chunks], indent=2), encoding="utf-8")
        return chunks
