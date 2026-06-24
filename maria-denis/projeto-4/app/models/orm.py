"""
CATÁLOGO DE DADOS E LINHAGEM
=============================
Modelagem ORM que persiste o resultado da extração (ver `schema.py`) e
preserva a linhagem de cada métrica até o documento de origem.

Por que duas tabelas (Documento e Metrica) e não uma só:

1. Um único documento de origem (ex: uma apresentação trimestral) pode
   gerar VÁRIAS linhas de métrica (ver `ExtracaoLLMResponse.metricas`
   em `schema.py`) — empresas comparam trimestres anteriores no mesmo
   PDF. Achatar isso em uma tabela duplicaria a linhagem (url_origem,
   hash_sha256) em cada linha, violando normalização.

2. `hash_sha256` em Documento é a chave de idempotência: o pipeline
   confere esse hash ANTES de reprocessar um PDF já visto (ver Fase 1
   do plan.md), nunca reprocessa com base na URL (que pode mudar de
   conteúdo sem o nome do arquivo mudar).

3. `Metrica` espelha os campos de `MetricasTrimestrais` (schema.py)
   quase 1:1 — a duplicação é intencional: o contrato Pydantic valida
   ENTRADA (resposta do LLM), o modelo ORM persiste SAÍDA (estado
   confiável já gravado no banco). Mudar um não deve forçar mudar o
   outro.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import Enum as SAEnum
from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.models.schema import ConfiancaExtracao, TipoDocumento


class Base(DeclarativeBase):
    pass


class Documento(Base):
    """Um PDF de origem já visitado pelo pipeline, identificado por hash.

    O hash (não a URL) é a chave de deduplicação porque o conteúdo de
    uma mesma URL de RI pode ser substituído silenciosamente pela
    incorporadora; o hash detecta isso, a URL sozinha não.
    """

    __tablename__ = "documentos"

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa: Mapped[str] = mapped_column(String(120), index=True)
    url_origem: Mapped[str] = mapped_column(String(2048))
    hash_sha256: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    tipo_documento: Mapped[TipoDocumento] = mapped_column(SAEnum(TipoDocumento))
    data_publicacao: Mapped[dt.date | None] = mapped_column(default=None)
    data_processamento: Mapped[dt.datetime] = mapped_column(
        default=lambda: dt.datetime.now(dt.timezone.utc)
    )

    metricas: Mapped[list["Metrica"]] = relationship(
        back_populates="documento", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return (
            f"Documento(id={self.id!r}, empresa={self.empresa!r}, "
            f"hash={self.hash_sha256[:8]!r})"
        )


class Metrica(Base):
    """Uma combinação (empresa, ano, trimestre) extraída de um Documento.

    Mantém `confianca_extracao` e `pagina_fonte` para sustentar o
    "filtro de revisão" descrito em `schema.py`: uma consulta no banco
    consegue isolar linhas de baixa confiança sem precisar reabrir o
    PDF original.
    """

    __tablename__ = "metricas"

    id: Mapped[int] = mapped_column(primary_key=True)
    documento_id: Mapped[int] = mapped_column(ForeignKey("documentos.id"), index=True)

    empresa: Mapped[str] = mapped_column(String(120))
    ticker: Mapped[str | None] = mapped_column(String(10), default=None)
    ano: Mapped[int]
    trimestre: Mapped[int]

    lancamentos_rs_milhoes: Mapped[float | None] = mapped_column(default=None)
    vendas_liquidas_rs_milhoes: Mapped[float | None] = mapped_column(default=None)
    unidades_lancadas: Mapped[int | None] = mapped_column(default=None)
    unidades_vendidas: Mapped[int | None] = mapped_column(default=None)
    vso_percentual: Mapped[float | None] = mapped_column(default=None)
    geracao_caixa_rs_milhoes: Mapped[float | None] = mapped_column(default=None)
    divida_liquida_rs_milhoes: Mapped[float | None] = mapped_column(default=None)
    margem_bruta_percentual: Mapped[float | None] = mapped_column(default=None)
    lucro_liquido_rs_milhoes: Mapped[float | None] = mapped_column(default=None)

    pagina_fonte: Mapped[int | None] = mapped_column(default=None)
    confianca_extracao: Mapped[ConfiancaExtracao] = mapped_column(
        SAEnum(ConfiancaExtracao)
    )
    observacoes: Mapped[str | None] = mapped_column(default=None)

    documento: Mapped["Documento"] = relationship(back_populates="metricas")

    def __repr__(self) -> str:
        return f"Metrica(empresa={self.empresa!r}, {self.ano}T{self.trimestre})"
