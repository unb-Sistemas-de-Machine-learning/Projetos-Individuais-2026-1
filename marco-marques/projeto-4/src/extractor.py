"""Extração de dados de PDFs usando chunking semântico + Claude."""

import json
import hashlib
import logging
from pathlib import Path
from typing import Optional

import fitz  # PyMuPDF
import anthropic

from models import ResultadoExtracao

logger = logging.getLogger(__name__)

# Palavras-chave para filtrar páginas operacionalmente relevantes
KEYWORDS_RELEVANTES = [
    "lançamentos", "lancamentos", "vendas contratadas", "vgv",
    "unidades", "estoque", "vso", "velocidade de vendas",
    "landbank", "banco de terrenos", "entregues", "entregas",
    "receita líquida", "receita liquida", "margem bruta",
    "prévia operacional", "previa operacional", "resultado operacional",
    "tabela", "quadro resumo",
]

PROMPT_SISTEMA = """Você é um especialista em análise de dados financeiros de incorporadoras imobiliárias brasileiras.
Sua tarefa é extrair dados operacionais ABSOLUTOS de relatórios trimestrais (prévias operacionais).

REGRAS CRÍTICAS:
1. Extraia APENAS valores absolutos (R$ milhões, número de unidades).
2. IGNORE completamente variações percentuais (ex: "+14%", "-32%") — elas NÃO devem ser usadas como valores de VGV ou unidades.
3. Para campos não encontrados no documento, retorne exatamente null (não zero, não string vazia).
4. Valores monetários devem estar em R$ MILHÕES (converta se necessário: R$1 bilhão = R$1.000 milhões).
5. VGV = Valor Geral de Vendas (preço total dos imóveis, não a receita contábil reconhecida).
6. O JSON deve seguir EXATAMENTE o schema fornecido. Não invente campos extras nem omita campos.
7. Se o documento cobrir múltiplos trimestres, extraia APENAS o trimestre mais recente (o período de referência do relatório).

Responda APENAS com o JSON, sem texto adicional, sem markdown."""

PROMPT_USUARIO = """\
Extraia os dados operacionais do seguinte relatório trimestral de incorporadora.

EMPRESA: {empresa}
PERÍODO ESPERADO: {trimestre}/{ano}

TEXTO DO RELATÓRIO:
{texto}

Retorne um JSON com EXATAMENTE esta estrutura (use null para campos ausentes):
{{
    "empresa": "nome da empresa",
    "ano": 2025,
    "trimestre": "3T",
    "lancamentos_vgv_milhoes": null,
    "lancamentos_unidades": null,
    "vendas_vgv_milhoes": null,
    "vendas_unidades": null,
    "vso_percentual": null,
    "estoque_vgv_milhoes": null,
    "estoque_unidades": null,
    "landbank_vgv_milhoes": null,
    "entregas_unidades": null,
    "receita_liquida_milhoes": null,
    "margem_bruta_percentual": null,
    "divida_liquida_milhoes": null
}}"""


def calcular_hash_arquivo(caminho: Path) -> str:
    sha256 = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(65536), b""):
            sha256.update(bloco)
    return sha256.hexdigest()


def calcular_hash_bytes(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()


def _eh_pagina_relevante(texto: str) -> bool:
    """Retorna True se a página provavelmente contém dados operacionais."""
    texto_lower = texto.lower()
    return any(kw in texto_lower for kw in KEYWORDS_RELEVANTES)


def extrair_texto_pdf(caminho: Path, max_chars: int = 15000) -> str:
    """
    Estratégia híbrida de extração:
    - ≤5 páginas: full-scan (todo o texto)
    - >5 páginas: chunking semântico (só páginas com dados operacionais)
    """
    doc = fitz.open(str(caminho))
    n_paginas = len(doc)

    if n_paginas <= 5:
        textos = [page.get_text() for page in doc]
        return "\n\n---PÁGINA---\n\n".join(textos)

    # Chunking semântico
    paginas_relevantes = []
    for i, page in enumerate(doc):
        texto = page.get_text()
        if _eh_pagina_relevante(texto):
            paginas_relevantes.append(f"[Página {i + 1}]\n{texto}")

    if not paginas_relevantes:
        logger.warning("Chunking não encontrou páginas relevantes — usando 5 primeiras páginas.")
        textos = [doc[i].get_text() for i in range(min(5, n_paginas))]
        return "\n\n---PÁGINA---\n\n".join(textos)

    resultado = "\n\n---PÁGINA---\n\n".join(paginas_relevantes)
    if len(resultado) > max_chars:
        resultado = resultado[:max_chars] + "\n...[TRUNCADO]"

    return resultado


def extrair_dados_com_llm(
    texto: str,
    empresa: str,
    ano: int,
    trimestre: str,
    cliente: anthropic.Anthropic,
) -> ResultadoExtracao:
    """Envia o texto para Claude e valida a resposta com Pydantic."""
    prompt = PROMPT_USUARIO.format(
        empresa=empresa,
        trimestre=trimestre,
        ano=ano,
        texto=texto[:12000],
    )

    resposta = cliente.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1024,
        system=PROMPT_SISTEMA,
        messages=[{"role": "user", "content": prompt}],
    )

    conteudo = resposta.content[0].text.strip()

    # Remove possíveis blocos markdown da resposta
    if "```" in conteudo:
        linhas = conteudo.split("\n")
        conteudo = "\n".join(l for l in linhas if not l.startswith("```"))

    dados = json.loads(conteudo)
    return ResultadoExtracao(**dados)


def processar_pdf(
    caminho: Path,
    empresa: str,
    ano: int,
    trimestre: str,
    url_fonte: str,
    cliente: anthropic.Anthropic,
) -> ResultadoExtracao:
    """Fluxo completo: lê PDF → chunking → LLM → validação Pydantic → linhagem."""
    from datetime import datetime, timezone

    logger.info(f"Processando {caminho.name} — {empresa} {trimestre}/{ano}")

    texto = extrair_texto_pdf(caminho)
    resultado = extrair_dados_com_llm(texto, empresa, ano, trimestre, cliente)

    # Injeta linhagem (nunca vem do LLM)
    resultado.fonte_url = url_fonte
    resultado.fonte_hash_sha256 = calcular_hash_arquivo(caminho)
    resultado.data_processamento = datetime.now(timezone.utc)
    resultado.nome_arquivo = caminho.name

    return resultado
