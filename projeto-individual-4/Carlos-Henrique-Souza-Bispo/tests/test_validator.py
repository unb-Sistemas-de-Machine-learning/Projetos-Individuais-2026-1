from __future__ import annotations

import unittest

from processing.validator import DadosOperacionais, normalize_company_name, validate_llm_output


class ValidatorTest(unittest.TestCase):
    def test_normalizes_company(self) -> None:
        self.assertEqual(normalize_company_name("mrv engenharia"), "MRV")
        self.assertEqual(normalize_company_name("Plano & Plano"), "Plano&Plano")

    def test_validates_llm_output(self) -> None:
        dados = validate_llm_output(
            {
                "empresa": "cury",
                "ano": 2025,
                "trimestre": 3,
                "lancamentos_unidades": 1850,
                "lancamentos_vgv_milhoes": 520.3,
                "vendas_unidades": 2100,
                "vendas_vgv_milhoes": 590.1,
                "vso_percentual": 22.4,
                "estoque_unidades": None,
                "confianca": "alta",
            },
            pdf_url="https://ri.cury.com.br/previa_3t25.pdf",
            pdf_hash="a" * 64,
        )
        self.assertIsInstance(dados, DadosOperacionais)
        self.assertEqual(dados.empresa, "Cury")


if __name__ == "__main__":
    unittest.main()

