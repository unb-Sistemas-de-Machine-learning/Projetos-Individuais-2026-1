"""
Chunker: split page texts into manageable blocks.

Strategy (simple, no embeddings):
  - Each page becomes at least one chunk.
  - Pages longer than MAX_CHARS are split into ~MAX_CHARS blocks,
    breaking at newlines when possible.
"""
from dataclasses import dataclass

from app.processing.pdf_parser import PageText

MAX_CHARS = 2_000


@dataclass
class Chunk:
    page_number: int
    text: str


def chunk_pages(pages: list[PageText]) -> list[Chunk]:
    """Convert a list of PageText into Chunks respecting MAX_CHARS."""
    chunks: list[Chunk] = []

    for page in pages:
        text = page.text.strip()
        if not text:
            continue

        if len(text) <= MAX_CHARS:
            chunks.append(Chunk(page_number=page.page_number, text=text))
        else:
            # Split at newlines to avoid cutting words
            lines = text.splitlines(keepends=True)
            block = ""
            for line in lines:
                if len(block) + len(line) > MAX_CHARS and block:
                    chunks.append(
                        Chunk(page_number=page.page_number, text=block.strip())
                    )
                    block = ""
                block += line
            if block.strip():
                chunks.append(
                    Chunk(page_number=page.page_number, text=block.strip())
                )

    return chunks
