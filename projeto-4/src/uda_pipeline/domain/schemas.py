from pydantic import BaseModel, Field


class DocumentIngestionRequest(BaseModel):
    company: str
    source_url: str
    published_year: int | None = None
    published_quarter: int | None = Field(default=None, ge=1, le=4)


class RiSourceConfig(BaseModel):
    company: str
    listing_url: str


class DiscoveredPdf(BaseModel):
    company: str
    listing_url: str
    pdf_url: str
    source_url: str
    link_text: str | None = None
    published_year: int | None = None
    published_quarter: int | None = Field(default=None, ge=1, le=4)


class PdfArtifact(BaseModel):
    company: str
    source_url: str
    document_hash: str
    pdf_path: str
    extracted_text: str | None = None
    extraction_status: str = "pending"


class IngestedDocument(BaseModel):
    company: str
    source_url: str
    document_hash: str
    published_year: int | None = None
    published_quarter: int | None = Field(default=None, ge=1, le=4)


class ExtractedMetric(BaseModel):
    company: str = Field(description="Nome curto da incorporadora/construtora.")
    year: int = Field(description="Ano de referencia da metrica.")
    quarter: int = Field(ge=1, le=4)
    metric_name: str = Field(description="Nome padronizado da metrica operacional ou financeira.")
    value: float | None = Field(default=None, description="Valor absoluto extraido. Use null quando ausente.")
    unit: str | None = Field(default=None, description="Unidade do valor absoluto, por exemplo unidades, VGV R$, m2.")
    source_url: str = Field(description="URL do PDF original.")
    evidence: str | None = Field(default=None, description="Trecho curto do documento que sustenta o valor.")


class SemanticExtractionPayload(BaseModel):
    metrics: list[ExtractedMetric] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ConjunturaQueryResult(BaseModel):
    company: str
    year: int
    quarter: int
    metrics: list[ExtractedMetric]
