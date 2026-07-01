"""
ORQUESTRAÇÃO DO PIPELINE DE EXTRAÇÃO
======================================
Responsabilidade deste módulo: conectar as peças — scraper, hasher,
extrator LLM e ORM — em um fluxo linear e idempotente.

Fluxo de um ciclo:
  1. Para cada empresa monitorada:
     a. Descobrir links de PDF na página de RI.
     b. Baixar o PDF e calcular o hash SHA-256.
     c. Se o hash já está no banco, pular (idempotência).
     d. Extrair texto via pdf_parser, montar chunks.
     e. Chamar o LLM extrator (llm_extractor).
     f. Persistir Documento + Metricas no banco.

A função `processar_documento` é exposta separada para facilitar
testes de integração (Fase 2/3 do plan.md) e para uso manual com
PDFs locais, sem depender do scraper.
"""

from __future__ import annotations

import logging
import os

from sqlalchemy.orm import Session

from app import config
from app.database import SessionLocal, init_db
from app.extraction.hasher import calcular_hash, documento_ja_processado
from app.extraction.llm_extractor import extrair_metricas
from app.extraction.pdf_parser import extrair_paginas, montar_chunks
from app.ingestion.companies import EMPRESAS
from app.ingestion.scraper import baixar_pdf, descobrir_novos_documentos
from app.models.orm import Documento, Metrica
from app.models.schema import TipoDocumento

logger = logging.getLogger(__name__)


def _hashes_no_banco(db: Session) -> set[str]:
    return {h for (h,) in db.query(Documento.hash_sha256).all()}


def processar_documento(
    url: str,
    nome: str,
    empresa: str,
    *,
    conteudo_pdf: bytes | None = None,
    db: Session | None = None,
) -> Documento | None:
    """Processa um único PDF e persiste o resultado. Retorna None se já existia.

    Args:
        url: URL de origem do PDF (para linhagem).
        nome: Nome legível do documento (texto do link ou nome do arquivo).
        empresa: Nome da incorporadora (deve bater com `Documento.empresa`).
        conteudo_pdf: Bytes do PDF; se None, baixa da URL.
        db: Sessão SQLAlchemy; cria uma nova se omitida.
    """
    fechar_db = False
    if db is None:
        init_db()
        db = SessionLocal()
        fechar_db = True

    try:
        if conteudo_pdf is None:
            conteudo_pdf = baixar_pdf(url)

        hash_pdf = calcular_hash(conteudo_pdf)
        if documento_ja_processado(hash_pdf, _hashes_no_banco(db)):
            logger.info("Documento já processado, ignorando: %s", url)
            return None

        caminho_temp = _salvar_temp(conteudo_pdf, hash_pdf)
        try:
            paginas = extrair_paginas(caminho_temp)
            chunks = montar_chunks(paginas)
        finally:
            os.unlink(caminho_temp)

        extracao = extrair_metricas(chunks)

        tipo = extracao.metricas[0].tipo_documento if extracao.metricas else TipoDocumento.OUTRO
        data_pub = extracao.metricas[0].data_publicacao if extracao.metricas else None

        doc = Documento(
            empresa=empresa,
            url_origem=url,
            hash_sha256=hash_pdf,
            tipo_documento=tipo,
            data_publicacao=data_pub,
        )
        db.add(doc)
        db.flush()

        for m in extracao.metricas:
            metrica = Metrica(
                documento_id=doc.id,
                empresa=m.empresa,
                ticker=m.ticker,
                ano=m.ano,
                trimestre=m.trimestre,
                lancamentos_rs_milhoes=m.lancamentos_rs_milhoes,
                vendas_liquidas_rs_milhoes=m.vendas_liquidas_rs_milhoes,
                unidades_lancadas=m.unidades_lancadas,
                unidades_vendidas=m.unidades_vendidas,
                vso_percentual=m.vso_percentual,
                geracao_caixa_rs_milhoes=m.geracao_caixa_rs_milhoes,
                divida_liquida_rs_milhoes=m.divida_liquida_rs_milhoes,
                margem_bruta_percentual=m.margem_bruta_percentual,
                lucro_liquido_rs_milhoes=m.lucro_liquido_rs_milhoes,
                pagina_fonte=m.pagina_fonte,
                confianca_extracao=m.confianca_extracao,
                observacoes=m.observacoes,
            )
            db.add(metrica)

        db.commit()
        logger.info("Documento processado e salvo: %s (hash: %s...)", nome, hash_pdf[:8])
        return doc

    except Exception:
        db.rollback()
        raise
    finally:
        if fechar_db:
            db.close()


def executar_ciclo() -> None:
    """Executa um ciclo completo de polling para todas as empresas monitoradas."""
    init_db()
    db = SessionLocal()
    try:
        hashes = _hashes_no_banco(db)
        for empresa in EMPRESAS:
            try:
                novos = descobrir_novos_documentos(empresa, hashes)
                logger.info("%d PDF(s) candidatos encontrados para %s.", len(novos), empresa["nome"])
                for doc_info in novos:
                    try:
                        processar_documento(
                            url=doc_info["url"],
                            nome=doc_info["nome"],
                            empresa=doc_info["empresa"],
                            db=db,
                        )
                    except Exception:
                        logger.exception("Erro ao processar %s", doc_info["url"])
            except Exception:
                logger.exception("Erro ao varrer RI de %s", empresa["nome"])
    finally:
        db.close()


def _salvar_temp(conteudo: bytes, hash_pdf: str) -> str:
    """Salva bytes em arquivo temporário e retorna o caminho."""
    import tempfile
    fd, caminho = tempfile.mkstemp(prefix=f"uda_{hash_pdf[:8]}_", suffix=".pdf")
    with os.fdopen(fd, "wb") as f:
        f.write(conteudo)
    return caminho
