"""
extractor.py — Motor de Extração UDA (Unstructured Data Analysis)
=================================================================
Estratégia: Full-Scan
---------------------
O texto integral de cada página do PDF é extraído via PyMuPDF e enviado
ao GPT-4 em um único prompt. Esta estratégia foi escolhida porque:

1. Os relatórios/prévias operacionais das incorporadoras são documentos
   curtos (tipicamente 1-15 páginas), tornando o custo de tokens aceitável.
2. O Full-Scan maximiza o contexto disponível para o LLM, reduzindo o risco
   de ele perder dados em tabelas que cruzam páginas.
3. Elimina a complexidade de um pipeline RAG/chunking sem perda significativa
   de qualidade para o volume de documentos do setor habitacional.

Resiliência a variações de layout:
-----------------------------------
O prompt instrui o LLM a encontrar os dados semanticamente (pelo significado
dos campos, não por posição ou formato). O mesmo código funciona tanto para
o formato de tabela do Boletim de Conjuntura quanto para o formato de
apresentação em slides das prévias operacionais individuais (ex: MRV 1T26).

Saída estruturada via Instructor:
----------------------------------
O Instructor faz o GPT-4 retornar JSON validado pelo schema Pydantic,
eliminando parsing manual e alucinações de formato.
"""

import os
from pathlib import Path
from typing import Optional

import fitz  # PyMuPDF
import instructor
from loguru import logger
from openai import OpenAI

from .models import DadosOperacionais, ExtractionResult

# ---------------------------------------------------------------------------
# System prompt — Contrato Semântico
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """Você é um analista de dados especializado no setor habitacional brasileiro.
Sua tarefa é extrair dados operacionais BRUTOS de relatórios e prévias operacionais
de incorporadoras, conforme o esquema fornecido.

REGRAS ABSOLUTAS — violá-las invalida a extração:

1. VALORES ABSOLUTOS APENAS
   - Extraia APENAS valores absolutos: unidades (inteiros) e VGV em R$ milhões (float).
   - NUNCA insira percentuais de variação (ex: "+32%", "-10%") nos campos numéricos.
   - O banco de dados calculará variações a partir dos valores absolutos históricos.

2. NULL PARA DADOS AUSENTES
   - Se um campo não estiver claramente informado no documento, retorne null.
   - NÃO invente ou estime valores. NÃO use valores de outros períodos.
   - É preferível null a um valor incorreto.

3. UNIDADES MONETÁRIAS
   - Todos os valores de VGV devem estar em R$ MILHÕES.
   - Se o documento usar R$ mil, divida por 1.000.
   - Se usar R$ bilhões, multiplique por 1.000.
   - Registre a conversão em "observacoes".

4. IDENTIFICAÇÃO DO PERÍODO
   - Identifique ano e trimestre a partir do contexto (ex: "3T25" → ano=2025, trimestre=3).
   - Se o documento cobrir múltiplos trimestres, crie um registro por período.

5. IDENTIFICAÇÃO DA EMPRESA
   - Use o nome exato como aparece no documento (ex: "MRV", "Direcional", "Tenda").
   - Não padronize ou abrevie além do que o documento faz.

6. RESISTÊNCIA A LAYOUTS VARIADOS
   - Os dados podem estar em tabelas, slides, parágrafos ou bullets.
   - Encontre os dados pelo SIGNIFICADO dos campos, não pela posição no layout.
   - Lançamentos = produtos colocados à venda pela primeira vez no período.
   - Vendas = unidades contratadas/vendidas no período.
   - Entregas = unidades entregues aos compradores no período.

7. OBSERVAÇÕES
   - Use o campo "observacoes" para registrar ambiguidades, dados faltantes
     ou qualquer nota relevante sobre a qualidade da extração.
"""

# ---------------------------------------------------------------------------
# Extrator
# ---------------------------------------------------------------------------

class PDFExtractor:
    """Extrai dados operacionais de PDFs via GPT-4 com saída estruturada."""

    def __init__(self, model: Optional[str] = None):
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise EnvironmentError("OPENAI_API_KEY não definida. Configure o .env")
        self.model = model or os.getenv("OPENAI_MODEL", "gpt-4o")
        # Instructor faz patch no cliente OpenAI para retorno estruturado
        self.client = instructor.from_openai(OpenAI(api_key=api_key))
        logger.info(f"Extrator inicializado com modelo: {self.model}")

    # ------------------------------------------------------------------
    # Parsing de PDF
    # ------------------------------------------------------------------

    @staticmethod
    def extrair_texto_pdf(pdf_bytes: bytes) -> str:
        """
        Extrai texto de todas as páginas via PyMuPDF (Full-Scan).
        Preserva a estrutura de tabelas usando getText("blocks").
        """
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        paginas = []
        for i, page in enumerate(doc, start=1):
            # "text" preserva layout de colunas melhor que o padrão
            texto = page.get_text("text")
            paginas.append(f"=== PÁGINA {i} ===\n{texto}")
        doc.close()
        return "\n\n".join(paginas)

    # ------------------------------------------------------------------
    # Extração via LLM
    # ------------------------------------------------------------------

    def extrair(
        self,
        pdf_bytes: bytes,
        source_url: str,
        source_hash: str,
    ) -> ExtractionResult:
        """
        Pipeline completo: PDF bytes → texto → LLM → ExtractionResult validado.

        Args:
            pdf_bytes: Conteúdo binário do PDF.
            source_url: URL de origem (para linhagem).
            source_hash: SHA-256 do PDF (para linhagem e idempotência).

        Returns:
            ExtractionResult com lista de DadosOperacionais validados.
        """
        logger.info(f"Iniciando extração: {source_url[:80]}... [{source_hash[:8]}]")

        # 1. Parsing do PDF → texto bruto
        texto = self.extrair_texto_pdf(pdf_bytes)
        logger.debug(f"Texto extraído: {len(texto)} caracteres, {texto.count('=== PÁGINA')} página(s)")

        # 2. Prompt de usuário com contexto do documento
        user_prompt = f"""Analise o seguinte relatório/prévia operacional de incorporadora e extraia
os dados operacionais conforme o schema fornecido.

URL de origem: {source_url}

CONTEÚDO DO DOCUMENTO:
{texto}

Lembre-se:
- Extraia APENAS valores absolutos (unidades inteiras, VGV em R$ milhões).
- Campos não encontrados devem ser null, nunca estimados.
- Crie um registro separado para cada empresa/trimestre identificado.
"""

        # 3. Chamada ao LLM com saída estruturada (Instructor + Pydantic)
        try:
            result: ExtractionResult = self.client.chat.completions.create(
                model=self.model,
                response_model=ExtractionResult,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                max_retries=2,  # Instructor retenta se o JSON for inválido
                temperature=0,  # Determinístico para reprodutibilidade
            )
        except Exception as e:
            logger.error(f"Erro na chamada ao LLM: {e}")
            raise

        # 4. Injetar linhagem nos registros (campos preenchidos pelo pipeline)
        from datetime import datetime
        for registro in result.registros:
            registro.source_pdf_url = source_url
            registro.source_pdf_hash = source_hash
            registro.extracted_at = datetime.utcnow()

        logger.info(
            f"Extração concluída: {len(result.registros)} registro(s) extraído(s)"
        )
        if result.observacoes:
            logger.warning(f"Observações do LLM: {result.observacoes}")

        return result

    # ------------------------------------------------------------------
    # Método conveniente para arquivos locais (testes)
    # ------------------------------------------------------------------

    def extrair_arquivo_local(self, caminho: str, url_simulada: str = "") -> ExtractionResult:
        """Extrai de um arquivo PDF local. Útil para testes sem scraping."""
        from .catalog import DataCatalog
        path = Path(caminho)
        content = path.read_bytes()
        sha256 = DataCatalog.hash_bytes(content)
        url = url_simulada or f"file://{path.resolve()}"
        return self.extrair(content, url, sha256)
