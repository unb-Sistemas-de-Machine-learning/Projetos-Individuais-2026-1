"""SQLAlchemy ORM models."""
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    company: Mapped[str] = mapped_column(String(100), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    local_path: Mapped[str] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )

    metrics: Mapped[list["OperationalMetric"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    lineage_records: Mapped[list["Lineage"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class OperationalMetric(Base):
    __tablename__ = "operational_metrics"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("documents.id"), nullable=False
    )
    company: Mapped[str] = mapped_column(String(100), nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    quarter: Mapped[int] = mapped_column(Integer, nullable=False)
    launches_vgv: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_sales_vgv: Mapped[float | None] = mapped_column(Float, nullable=True)
    inventory_vgv: Mapped[float | None] = mapped_column(Float, nullable=True)
    vso: Mapped[float | None] = mapped_column(Float, nullable=True)
    launched_units: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sold_units: Mapped[int | None] = mapped_column(Integer, nullable=True)

    document: Mapped["Document"] = relationship(back_populates="metrics")


class Lineage(Base):
    __tablename__ = "lineage"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("documents.id"), nullable=False
    )
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    source_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    extraction_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )

    document: Mapped["Document"] = relationship(back_populates="lineage_records")
