from __future__ import annotations

import unittest

from processing.chunker import create_chunks
from processing.pdf_reader import PageContent


class ChunkerTest(unittest.TestCase):
    def test_selects_operational_page(self) -> None:
        pages = [
            PageContent(1, "Capa institucional sem numeros relevantes", False, False),
            PageContent(
                2,
                "Previa operacional 3T25: lancamentos 1432 unidades, vendas contratadas 1290 unidades, VGV R$ 450 milhoes.",
                True,
                True,
            ),
        ]
        chunks = create_chunks(pages)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].source_pages, [2])


if __name__ == "__main__":
    unittest.main()

