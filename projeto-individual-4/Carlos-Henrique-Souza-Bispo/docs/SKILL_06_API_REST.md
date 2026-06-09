# SKILL 06 â€” API REST com FastAPI
> **Como servir os dados extraÃ­dos via endpoints HTTP para o Boletim de Conjuntura**

---

## Objetivo

Expor os dados operacionais extraÃ­dos via API REST com:
- Filtros por empresa, ano e trimestre
- DocumentaÃ§Ã£o automÃ¡tica (Swagger/OpenAPI)
- Dados de linhagem para auditoria
- Agregados calculados (totais do setor)

---

## AplicaÃ§Ã£o FastAPI (`api/app.py`)

```python
# api/app.py

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from catalog.catalog_db import init_db
from .routes import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Inicializa o banco ao subir a API."""
    init_db()
    yield


app = FastAPI(
    title="Pipeline UDA â€” Setor Habitacional",
    description=(
        "API de dados operacionais de incorporadoras brasileiras. "
        "Dados extraÃ­dos automaticamente de prÃ©vias operacionais publicadas "
        "nos portais RI (RelaÃ§Ãµes com Investidores)."
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",      # Swagger UI: http://localhost:8000/docs
    redoc_url="/redoc",    # ReDoc:      http://localhost:8000/redoc
)

# CORS: permite que o frontend do MinistÃ©rio das Cidades acesse a API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # Em produÃ§Ã£o, restrinja ao domÃ­nio do MinistÃ©rio
    allow_methods=["GET"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api")
```

---

## Rotas da API (`api/routes.py`)

```python
# api/routes.py

from fastapi import APIRouter, Query, HTTPException
from typing import Optional
from datetime import datetime
from catalog.catalog_db import query_conjuntura, get_session
from catalog.models import PdfCatalog
from .schemas import ConjunturaResponse, EmpresaResponse, PdfStatusResponse

router = APIRouter()


@router.get(
    "/conjuntura",
    response_model=ConjunturaResponse,
    summary="Dados operacionais das incorporadoras",
    description=(
        "Retorna dados de lanÃ§amentos e vendas das incorporadoras. "
        "Filtre por empresa, ano e/ou trimestre. "
        "Exemplo: GET /api/conjuntura?empresa=MRV&ano=2025&trimestre=3"
    ),
)
def get_conjuntura(
    empresa: Optional[str] = Query(
        default=None,
        description="Nome da empresa (ex: MRV, Cury, Tenda)",
        example="MRV",
    ),
    ano: Optional[int] = Query(
        default=None,
        description="Ano de referÃªncia (ex: 2025)",
        ge=2020,
        le=2030,
    ),
    trimestre: Optional[int] = Query(
        default=None,
        description="Trimestre (1 a 4)",
        ge=1,
        le=4,
    ),
    incluir_linhagem: bool = Query(
        default=False,
        description="Se True, inclui URL e hash do PDF de origem",
    ),
):
    """
    Endpoint principal do Boletim de Conjuntura.
    
    Retorna dados operacionais filtrados, com totais agregados do setor.
    """
    dados_db = query_conjuntura(empresa=empresa, ano=ano, trimestre=trimestre)
    
    if not dados_db:
        # Retorna 200 com lista vazia (nÃ£o 404) â€” dado pode nÃ£o existir ainda
        return ConjunturaResponse(
            total=0,
            filtros_aplicados={
                "empresa": empresa,
                "ano": ano,
                "trimestre": trimestre,
            },
            dados=[],
            total_lancamentos_unidades=None,
            total_vendas_unidades=None,
            total_lancamentos_vgv_milhoes=None,
            total_vendas_vgv_milhoes=None,
        )
    
    # Formata perÃ­odo como string legÃ­vel (ex: "3T2025")
    dados_formatados = []
    for d in dados_db:
        item = EmpresaResponse(
            empresa=d.empresa,
            ano=d.ano,
            trimestre=f"{d.trimestre}T{d.ano}",
            lancamentos_unidades=d.lancamentos_unidades,
            lancamentos_vgv_milhoes=d.lancamentos_vgv_milhoes,
            vendas_unidades=d.vendas_unidades,
            vendas_vgv_milhoes=d.vendas_vgv_milhoes,
            vso_percentual=d.vso_percentual,
            estoque_unidades=d.estoque_unidades,
            fonte_pdf_url=d.fonte_pdf_url if incluir_linhagem else "oculto",
            data_extracao=d.data_extracao,
        )
        dados_formatados.append(item)
    
    # Calcula totais agregados (soma de todas as empresas no perÃ­odo)
    def safe_sum(values):
        filtered = [v for v in values if v is not None]
        return sum(filtered) if filtered else None
    
    return ConjunturaResponse(
        total=len(dados_formatados),
        filtros_aplicados={
            "empresa": empresa,
            "ano": ano,
            "trimestre": trimestre,
        },
        dados=dados_formatados,
        total_lancamentos_unidades=safe_sum(
            d.lancamentos_unidades for d in dados_db
        ),
        total_vendas_unidades=safe_sum(
            d.vendas_unidades for d in dados_db
        ),
        total_lancamentos_vgv_milhoes=safe_sum(
            d.lancamentos_vgv_milhoes for d in dados_db
        ),
        total_vendas_vgv_milhoes=safe_sum(
            d.vendas_vgv_milhoes for d in dados_db
        ),
    )


@router.get(
    "/conjuntura/empresas",
    summary="Lista todas as empresas disponÃ­veis",
)
def list_empresas():
    """Retorna a lista de empresas com dados no banco."""
    dados = query_conjuntura()
    empresas = sorted(set(d.empresa for d in dados))
    return {"empresas": empresas, "total": len(empresas)}


@router.get(
    "/conjuntura/periodos",
    summary="Lista todos os perÃ­odos disponÃ­veis",
)
def list_periodos():
    """Retorna os perÃ­odos (ano/trimestre) disponÃ­veis no banco."""
    dados = query_conjuntura()
    periodos = sorted(
        set((d.ano, d.trimestre) for d in dados),
        reverse=True
    )
    return {
        "periodos": [
            {"ano": ano, "trimestre": tri, "label": f"{tri}T{ano}"}
            for ano, tri in periodos
        ]
    }


@router.get(
    "/pipeline/status",
    response_model=list[PdfStatusResponse],
    summary="Status do pipeline de ingestÃ£o",
    description="Mostra os Ãºltimos PDFs processados e seu status.",
)
def get_pipeline_status(limit: int = Query(default=20, ge=1, le=100)):
    """Endpoint de monitoramento: mostra o status dos PDFs processados."""
    with get_session() as session:
        pdfs = session.query(PdfCatalog).order_by(
            PdfCatalog.data_deteccao.desc()
        ).limit(limit).all()
        
        return [
            PdfStatusResponse(
                empresa=p.empresa or "desconhecida",
                pdf_url=p.pdf_url,
                pdf_hash=p.pdf_hash[:12] + "...",  # Trunca por seguranÃ§a
                sucesso=p.sucesso,
                erro=p.erro_mensagem,
                data_processamento=p.data_processamento,
            )
            for p in pdfs
        ]


@router.get(
    "/health",
    summary="Health check da API",
)
def health_check():
    """Endpoint de saÃºde para monitoramento."""
    return {
        "status": "ok",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "1.0.0",
    }
```

---

## Schemas de Resposta (`api/schemas.py`)

```python
# api/schemas.py

from pydantic import BaseModel
from typing import Optional, Any
from datetime import datetime


class EmpresaResponse(BaseModel):
    empresa: str
    ano: int
    trimestre: str                        # "3T2025"
    
    lancamentos_unidades: Optional[int]
    lancamentos_vgv_milhoes: Optional[float]
    vendas_unidades: Optional[int]
    vendas_vgv_milhoes: Optional[float]
    vso_percentual: Optional[float]
    estoque_unidades: Optional[int]
    
    fonte_pdf_url: str
    data_extracao: datetime
    
    class Config:
        from_attributes = True


class ConjunturaResponse(BaseModel):
    total: int
    filtros_aplicados: dict[str, Any]
    dados: list[EmpresaResponse]
    
    # Totais agregados do setor
    total_lancamentos_unidades: Optional[int]
    total_vendas_unidades: Optional[int]
    total_lancamentos_vgv_milhoes: Optional[float]
    total_vendas_vgv_milhoes: Optional[float]


class PdfStatusResponse(BaseModel):
    empresa: str
    pdf_url: str
    pdf_hash: str
    sucesso: Optional[bool]
    erro: Optional[str]
    data_processamento: Optional[datetime]
```

---

## Entry Point (`main.py`)

```python
# main.py â€” Ponto de entrada: sobe a API e inicia o scheduler

import logging
import uvicorn
from dotenv import load_dotenv

load_dotenv()  # Carrega variÃ¡veis do .env (GEMINI_API_KEY, etc.)

# Configura logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("data/pipeline.log"),
    ]
)

logger = logging.getLogger(__name__)


def run_pipeline(pdf_data: dict):
    """
    FunÃ§Ã£o chamada pelo scheduler quando um novo PDF Ã© detectado.
    Orquestra todo o fluxo de processamento.
    """
    from processing.pdf_reader import extract_pages
    from processing.chunker import create_chunks
    from processing.llm_extractor import extract_from_document
    from processing.validator import validate_llm_output
    from catalog.catalog_db import (
        register_pdf_detected, save_or_update_dados,
        mark_pdf_processing_success, mark_pdf_processing_failed
    )
    from scraper.ri_scraper import save_pdf_locally
    import re
    
    pdf_hash = pdf_data["hash"]
    pdf_url = pdf_data["url"]
    company_name = pdf_data["company"]
    
    # 1. Registra no catÃ¡logo como "em processamento"
    catalog_id = register_pdf_detected(pdf_hash, pdf_url, company_name)
    
    try:
        # 2. Salva PDF localmente
        pdf_path = save_pdf_locally(pdf_data["bytes"], company_name, pdf_hash)
        
        # 3. Detecta trimestre esperado pela URL/nome do arquivo
        # Ex: "previa_3t25.pdf" â†’ ano=2025, trimestre=3
        year_match = re.search(r"(\d{2})[_\-\.]?$", str(pdf_path.stem).lower())
        quarter_match = re.search(r"(\d)t", str(pdf_path.stem).lower())
        expected_year = 2000 + int(year_match.group(1)) if year_match else 2025
        expected_quarter = int(quarter_match.group(1)) if quarter_match else 3
        
        # 4. Extrai texto e faz chunking
        pages = extract_pages(str(pdf_path))
        chunks = create_chunks(pages)
        
        # 5. Extrai dados com LLM
        raw_data = extract_from_document(
            chunks=chunks,
            company_name=company_name,
            expected_year=expected_year,
            expected_quarter=expected_quarter,
        )
        
        if not raw_data:
            raise ValueError("LLM nÃ£o retornou dados vÃ¡lidos")
        
        # 6. Valida com Pydantic (Contrato SemÃ¢ntico)
        dados_validados = validate_llm_output(raw_data, pdf_url, pdf_hash)
        
        if not dados_validados:
            raise ValueError("Dados nÃ£o passaram na validaÃ§Ã£o Pydantic")
        
        # 7. Salva no banco com linhagem
        from catalog.catalog_db import to_db_dict
        from processing.validator import to_db_dict as validator_to_db
        
        paginas = []
        for chunk in chunks:
            paginas.extend(chunk.source_pages)
        
        save_or_update_dados(
            dados_dict=dados_validados.model_dump(),
            pdf_catalog_id=catalog_id,
            paginas_extraidas=paginas,
        )
        
        # 8. Marca como sucesso
        mark_pdf_processing_success(pdf_hash)
        logger.info(f"âœ… Pipeline completo: {company_name} {pdf_hash[:8]}...")
    
    except Exception as e:
        logger.error(f"âŒ Pipeline falhou: {company_name} â€” {e}")
        mark_pdf_processing_failed(pdf_hash, str(e))


if __name__ == "__main__":
    from scraper.scheduler import create_scheduler
    from api.app import app
    
    # Inicia o scheduler em background
    scheduler = create_scheduler(run_pipeline)
    scheduler.start()
    logger.info("Scheduler iniciado â€” varredura diÃ¡ria Ã s 08:00 (BrasÃ­lia)")
    
    # Sobe a API (bloqueia atÃ© Ctrl+C)
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        log_level="info",
    )
```

---

## Exemplos de Chamadas Ã  API

```bash
# Todos os dados disponÃ­veis
GET http://localhost:8000/api/conjuntura

# Dados de uma empresa especÃ­fica
GET http://localhost:8000/api/conjuntura?empresa=MRV

# Dados do 3T2025 de todas as empresas
GET http://localhost:8000/api/conjuntura?ano=2025&trimestre=3

# Dados da MRV no 3T2025
GET http://localhost:8000/api/conjuntura?empresa=MRV&ano=2025&trimestre=3

# Com URL de linhagem incluÃ­da (para auditoria)
GET http://localhost:8000/api/conjuntura?empresa=Cury&incluir_linhagem=true

# Status do pipeline
GET http://localhost:8000/api/pipeline/status

# Health check
GET http://localhost:8000/api/health
```

---

## Exemplo de Resposta JSON

```json
{
  "total": 6,
  "filtros_aplicados": {
    "empresa": null,
    "ano": 2025,
    "trimestre": 3
  },
  "dados": [
    {
      "empresa": "Cury",
      "ano": 2025,
      "trimestre": "3T2025",
      "lancamentos_unidades": 1850,
      "lancamentos_vgv_milhoes": 520.3,
      "vendas_unidades": 2100,
      "vendas_vgv_milhoes": 590.1,
      "vso_percentual": 22.4,
      "estoque_unidades": null,
      "fonte_pdf_url": "oculto",
      "data_extracao": "2025-10-15T14:22:00"
    },
    {
      "empresa": "MRV",
      "ano": 2025,
      "trimestre": "3T2025",
      "lancamentos_unidades": 7432,
      "lancamentos_vgv_milhoes": 2100.5,
      "vendas_unidades": 6891,
      "vendas_vgv_milhoes": 1950.2,
      "vso_percentual": 18.5,
      "estoque_unidades": 31200,
      "fonte_pdf_url": "oculto",
      "data_extracao": "2025-10-16T09:10:00"
    }
  ],
  "total_lancamentos_unidades": 28500,
  "total_vendas_unidades": 26300,
  "total_lancamentos_vgv_milhoes": 8200.4,
  "total_vendas_vgv_milhoes": 7650.1
}
```

---

## Como Executar

```bash
# Modo desenvolvimento (com reload automÃ¡tico)
uvicorn api.app:app --reload --port 8000

# Modo produÃ§Ã£o
python main.py

# Acesse a documentaÃ§Ã£o interativa em:
# http://localhost:8000/docs
```

---

## Checklist Final do Projeto

- [ ] `SKILL_00` â€” Estrutura de pastas criada
- [ ] `SKILL_04` â€” Contrato SemÃ¢ntico (Pydantic) implementado e testado  
- [ ] `SKILL_05` â€” Banco SQLite inicializado com `init_db()`
- [ ] `SKILL_02` â€” PDF reader e chunker implementados
- [ ] `SKILL_03` â€” LLM extractor com Gemini API funcionando
- [ ] `SKILL_01` â€” Scraper de pelo menos 2 portais RI
- [ ] `SKILL_06` â€” FastAPI rodando com endpoint `/api/conjuntura`
- [ ] Pipeline testado com 2 layouts diferentes de PDF
- [ ] DocumentaÃ§Ã£o Swagger acessÃ­vel em `/docs`

