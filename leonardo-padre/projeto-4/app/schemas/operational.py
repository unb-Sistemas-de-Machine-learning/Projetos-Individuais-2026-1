"""Semantic contract for extracted operational metrics."""
from pydantic import BaseModel, Field


class OperationalMetrics(BaseModel):
    """
    Structured extraction of a Quarterly Operational Preview (Prévia Operacional).

    All monetary values are in R$ millions (BRL).
    All fields are optional — return None when information is absent.
    Never invent or infer values.
    """

    company: str = Field(description="Company name as stated in the document.")
    year: int = Field(description="Reference year (e.g. 2025).")
    quarter: int = Field(description="Reference quarter as an integer 1–4.")

    # VGV figures
    launches_vgv: float | None = Field(
        default=None,
        description=(
            "Total VGV launched in the quarter, in R$ millions. "
            "Extract the absolute value only; ignore YoY comparisons."
        ),
    )
    net_sales_vgv: float | None = Field(
        default=None,
        description=(
            "Net sales VGV (Vendas Líquidas) in the quarter, in R$ millions."
        ),
    )
    inventory_vgv: float | None = Field(
        default=None,
        description=(
            "Total inventory VGV (Estoque) at end of quarter, in R$ millions."
        ),
    )

    # Ratios
    vso: float | None = Field(
        default=None,
        description=(
            "VSO (Vendas sobre Oferta) as a decimal fraction (e.g. 0.18 for 18%). "
            "If the document shows a percentage, convert it."
        ),
    )

    # Unit counts
    launched_units: int | None = Field(
        default=None,
        description="Number of units launched in the quarter.",
    )
    sold_units: int | None = Field(
        default=None,
        description="Number of units sold (net) in the quarter.",
    )

    # Provenance
    source_url: str = Field(description="URL of the source PDF document.")
    source_page: int | None = Field(
        default=None,
        description="Page number (1-indexed) where the primary data table was found.",
    )
