"""Modelos ORM SQLAlchemy."""
from datetime import datetime, timezone
from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _agora() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Documento(Base):
    __tablename__ = "documentos"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    empresa: Mapped[str] = mapped_column(String(100), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    caminho_local: Mapped[str] = mapped_column(Text, nullable=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora, nullable=False)

    metricas: Mapped[list["MetricaOperacional"]] = relationship(
        back_populates="documento", cascade="all, delete-orphan"
    )
    registros_linhagem: Mapped[list["Linhagem"]] = relationship(
        back_populates="documento", cascade="all, delete-orphan"
    )


class MetricaOperacional(Base):
    __tablename__ = "metricas_operacionais"
    __table_args__ = (
        UniqueConstraint("empresa", "ano", "trimestre", name="uq_metrica_periodo"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    documento_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("documentos.id"), nullable=False)
    empresa: Mapped[str] = mapped_column(String(100), nullable=False)
    ano: Mapped[int] = mapped_column(Integer, nullable=False)
    trimestre: Mapped[int] = mapped_column(Integer, nullable=False)
    lancamentos_unidades: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lancamentos_vgv_mi: Mapped[float | None] = mapped_column(Float, nullable=True)
    vendas_unidades: Mapped[int | None] = mapped_column(Integer, nullable=True)
    vendas_vgv_mi: Mapped[float | None] = mapped_column(Float, nullable=True)
    entregas_unidades: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estoque_unidades: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estoque_vgv_mi: Mapped[float | None] = mapped_column(Float, nullable=True)
    vso: Mapped[float | None] = mapped_column(Float, nullable=True)

    documento: Mapped["Documento"] = relationship(back_populates="metricas")


class Linhagem(Base):
    __tablename__ = "linhagem"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    documento_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("documentos.id"), nullable=False)
    source_pdf_url: Mapped[str] = mapped_column(Text, nullable=False)
    source_pdf_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    pagina_origem: Mapped[int | None] = mapped_column(Integer, nullable=True)
    extraido_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora, nullable=False)

    documento: Mapped["Documento"] = relationship(back_populates="registros_linhagem")