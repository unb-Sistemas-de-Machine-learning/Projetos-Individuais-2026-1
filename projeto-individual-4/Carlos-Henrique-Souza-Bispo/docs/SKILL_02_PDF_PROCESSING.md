# SKILL 02 â€” Processamento de PDF e Chunking SemÃ¢ntico
> **Como extrair texto de PDFs de prÃ©vias operacionais e segmentÃ¡-los para o LLM**

---

## EstratÃ©gia Escolhida: Full-Scan com Filtro SemÃ¢ntico

Para prÃ©vias operacionais de incorporadoras (tipicamente 1â€“20 pÃ¡ginas), a estratÃ©gia recomendada Ã©:

1. **Extrair todo o texto** do PDF com PyMuPDF
2. **Identificar pÃ¡ginas relevantes** que contÃªm tabelas operacionais
3. **Enviar apenas as pÃ¡ginas relevantes** para o LLM (reduz custo de tokens)

> **Por que nÃ£o RAG/embedding?**
> PrÃ©vias operacionais sÃ£o curtas (< 20 pÃ¡ginas) e densas em tabelas.
> Busca semÃ¢ntica por embedding seria desperdÃ­cio de complexidade.
> O filtro por palavras-chave Ã© mais barato, rÃ¡pido e confiÃ¡vel neste caso.

---

## Extrator de PDF (`processing/pdf_reader.py`)

```python
# processing/pdf_reader.py

import fitz  # PyMuPDF
import logging
from pathlib import Path
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class PageContent:
    """ConteÃºdo extraÃ­do de uma pÃ¡gina do PDF."""
    page_number: int       # 1-based
    text: str              # Texto extraÃ­do
    has_table: bool        # Provavelmente tem tabela?
    has_numbers: bool      # Tem nÃºmeros relevantes?
    image_path: Optional[str] = None  # RasterizaÃ§Ã£o se necessÃ¡ria


def extract_pages(pdf_path: str) -> list[PageContent]:
    """
    Extrai texto de todas as pÃ¡ginas de um PDF.
    Usa PyMuPDF (fitz) para preservar melhor o layout de tabelas.
    """
    pages = []
    
    try:
        doc = fitz.open(pdf_path)
        logger.info(f"PDF aberto: {len(doc)} pÃ¡ginas â€” {pdf_path}")
        
        for i, page in enumerate(doc):
            # Extrai texto preservando layout (modo "blocks")
            # Melhor para tabelas do que mode="text" simples
            text = page.get_text("text")
            
            # HeurÃ­sticas para detectar pÃ¡ginas com dados operacionais
            text_lower = text.lower()
            
            has_table = any(kw in text_lower for kw in [
                "lanÃ§amento", "venda", "unidade", "vgv",
                "lancamento", "operacional", "resultado",
                "estoque", "vso", "entrega"
            ])
            
            has_numbers = any(c.isdigit() for c in text) and len(
                [c for c in text if c.isdigit()]
            ) > 20  # Pelo menos 20 dÃ­gitos na pÃ¡gina
            
            pages.append(PageContent(
                page_number=i + 1,
                text=text,
                has_table=has_table,
                has_numbers=has_numbers,
            ))
        
        doc.close()
        
    except Exception as e:
        logger.error(f"Erro ao extrair PDF {pdf_path}: {e}")
        raise
    
    return pages


def rasterize_page(pdf_path: str, page_number: int, dpi: int = 150) -> str:
    """
    Rasteriza uma pÃ¡gina especÃ­fica do PDF como imagem.
    Ãštil para pÃ¡ginas com tabelas complexas que o texto nÃ£o captura bem.
    
    Retorna o caminho da imagem gerada.
    """
    output_path = f"/tmp/page_{page_number}.png"
    
    doc = fitz.open(pdf_path)
    page = doc[page_number - 1]  # 0-based
    
    # Renderiza com zoom proporcional ao DPI desejado
    zoom = dpi / 72  # 72 DPI Ã© o padrÃ£o do PDF
    matrix = fitz.Matrix(zoom, zoom)
    pixmap = page.get_pixmap(matrix=matrix)
    pixmap.save(output_path)
    
    doc.close()
    return output_path
```

---

## Chunker SemÃ¢ntico (`processing/chunker.py`)

```python
# processing/chunker.py

import logging
from dataclasses import dataclass
from .pdf_reader import PageContent

logger = logging.getLogger(__name__)


# Palavras-chave que indicam seÃ§Ãµes com dados operacionais
OPERATIONAL_KEYWORDS = [
    # MÃ©tricas de lanÃ§amentos
    "lanÃ§amentos", "lanÃ§amento", "lancamentos", "lancamento",
    "unidades lanÃ§adas", "vgv lanÃ§ado",
    
    # MÃ©tricas de vendas
    "vendas contratadas", "vendas lÃ­quidas", "venda", "vendido",
    "vgv vendido", "vgv de vendas",
    
    # Outras mÃ©tricas
    "vso", "velocidade de vendas",
    "estoque", "banco de terrenos",
    "entregas", "unidades entregues",
    
    # CabeÃ§alhos de tabela tÃ­picos
    "1t25", "2t25", "3t25", "4t25",
    "1t24", "2t24", "3t24", "4t24",
    "trimestre", "acumulado",
]


@dataclass
class DocumentChunk:
    """Chunk semÃ¢ntico do documento, pronto para enviar ao LLM."""
    source_pages: list[int]
    combined_text: str
    chunk_type: str   # "operational_data", "cover", "narrative", etc.
    token_estimate: int


def estimate_tokens(text: str) -> int:
    """Estimativa simples: ~4 caracteres por token."""
    return len(text) // 4


def identify_operational_pages(pages: list[PageContent]) -> list[PageContent]:
    """
    Filtra as pÃ¡ginas que contÃªm dados operacionais relevantes.
    Retorna apenas as pÃ¡ginas que valem a pena enviar ao LLM.
    """
    relevant = []
    
    for page in pages:
        text_lower = page.text.lower()
        
        # Conta quantas palavras-chave aparecem na pÃ¡gina
        keyword_count = sum(
            1 for kw in OPERATIONAL_KEYWORDS
            if kw in text_lower
        )
        
        # Uma pÃ¡gina Ã© "operacional" se tem palavras-chave E nÃºmeros
        if keyword_count >= 2 and page.has_numbers:
            relevant.append(page)
            logger.debug(
                f"PÃ¡gina {page.page_number} selecionada "
                f"({keyword_count} keywords encontradas)"
            )
    
    logger.info(
        f"{len(relevant)}/{len(pages)} pÃ¡ginas selecionadas como operacionais"
    )
    return relevant


def create_chunks(pages: list[PageContent], max_tokens: int = 6000) -> list[DocumentChunk]:
    """
    Agrupa pÃ¡ginas operacionais em chunks.
    Nunca ultrapassa max_tokens por chunk (custo de API).
    """
    operational = identify_operational_pages(pages)
    
    if not operational:
        # Fallback: se nÃ£o encontrou nada, usa todas as pÃ¡ginas
        logger.warning("Nenhuma pÃ¡gina operacional detectada. Usando full-scan.")
        operational = pages
    
    chunks = []
    current_pages = []
    current_text = ""
    
    for page in operational:
        new_text = current_text + "\n\n" + f"=== PÃGINA {page.page_number} ===\n" + page.text
        
        if estimate_tokens(new_text) > max_tokens and current_pages:
            # Chunk atual ficou grande demais â€” fecha ele e comeÃ§a novo
            chunks.append(DocumentChunk(
                source_pages=current_pages[:],
                combined_text=current_text,
                chunk_type="operational_data",
                token_estimate=estimate_tokens(current_text),
            ))
            current_pages = [page.page_number]
            current_text = f"=== PÃGINA {page.page_number} ===\n" + page.text
        else:
            current_pages.append(page.page_number)
            current_text = new_text
    
    # Adiciona o Ãºltimo chunk
    if current_pages:
        chunks.append(DocumentChunk(
            source_pages=current_pages,
            combined_text=current_text,
            chunk_type="operational_data",
            token_estimate=estimate_tokens(current_text),
        ))
    
    total_tokens = sum(c.token_estimate for c in chunks)
    logger.info(
        f"Chunking completo: {len(chunks)} chunks, "
        f"~{total_tokens} tokens estimados"
    )
    
    return chunks
```

---

## Como Lidar com PDFs ProblemÃ¡ticos

### Caso 1: PDF com Texto Corrompido (Encoding Quebrado)

Ocorre quando `fitz` extrai texto ilegÃ­vel como `Ã¿Ã¿Ã¿Ã¿`. SoluÃ§Ã£o: rasterize e use visÃ£o.

```python
def is_text_corrupted(text: str) -> bool:
    """Detecta se o texto extraÃ­do estÃ¡ corrompido."""
    if not text.strip():
        return True
    # Muitos caracteres nÃ£o-ASCII sÃ£o sinal de encoding quebrado
    non_ascii = sum(1 for c in text if ord(c) > 127)
    ratio = non_ascii / max(len(text), 1)
    return ratio > 0.3  # Mais de 30% de caracteres estranhos


def extract_with_fallback(pdf_path: str, page_number: int) -> str:
    """Tenta texto primeiro; se corrompido, usa imagem."""
    doc = fitz.open(pdf_path)
    page = doc[page_number - 1]
    text = page.get_text("text")
    doc.close()
    
    if is_text_corrupted(text):
        # Retorna indicaÃ§Ã£o de que esta pÃ¡gina precisa de visÃ£o
        return f"[IMAGEM_NECESSARIA:pagina_{page_number}]"
    
    return text
```

### Caso 2: PDF Escaneado (Sem Camada de Texto)

```python
import pytesseract
from PIL import Image

def ocr_page(pdf_path: str, page_number: int) -> str:
    """OCR para PDFs escaneados sem camada de texto."""
    # Rasteriza em alta resoluÃ§Ã£o para OCR
    doc = fitz.open(pdf_path)
    page = doc[page_number - 1]
    zoom = 300 / 72  # 300 DPI para OCR
    matrix = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=matrix)
    
    img_path = f"/tmp/ocr_page_{page_number}.png"
    pix.save(img_path)
    doc.close()
    
    # OCR com Tesseract em portuguÃªs
    text = pytesseract.image_to_string(
        Image.open(img_path),
        lang="por",
        config="--psm 6"  # Modo: blocos unifomes de texto
    )
    return text
```

### Caso 3: Tabela ExtraÃ­da de Forma Errada

Quando o texto sai desalinhado, use `pdfplumber` especificamente para tabelas:

```python
import pdfplumber

def extract_tables_from_page(pdf_path: str, page_number: int) -> list[list]:
    """Extrai tabelas com pdfplumber quando PyMuPDF falha."""
    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[page_number - 1]
        tables = page.extract_tables()
        return tables  # Lista de tabelas; cada tabela Ã© lista de linhas
```

---

## DiagnÃ³stico de PDF (Rode Antes de Processar)

```python
# diagnostico.py â€” execute para entender o PDF antes de processar
import fitz
import sys

def diagnosticar_pdf(pdf_path: str):
    doc = fitz.open(pdf_path)
    print(f"\n{'='*50}")
    print(f"Arquivo: {pdf_path}")
    print(f"PÃ¡ginas: {len(doc)}")
    print(f"Metadados: {doc.metadata}")
    print(f"{'='*50}\n")
    
    for i, page in enumerate(doc):
        text = page.get_text("text")
        words = len(text.split())
        print(f"PÃ¡gina {i+1}: {words} palavras | {len(text)} chars")
        if words > 0:
            print(f"  PrÃ©via: {text[:200].replace(chr(10), ' ')}...")
    
    doc.close()

if __name__ == "__main__":
    diagnosticar_pdf(sys.argv[1])
```

---

## Checklist de Qualidade do Chunking

Antes de enviar os chunks para o LLM, verifique:

- [ ] O texto de cada chunk contÃ©m pelo menos uma tabela de dados?
- [ ] Os tokens estimados por chunk estÃ£o abaixo de 6.000?
- [ ] NÃ£o hÃ¡ texto com encoding corrompido (`Ã¿Ã¿Ã¿`)?
- [ ] As palavras-chave operacionais aparecem no texto?
- [ ] O nÃºmero de pÃ¡gina foi preservado no contexto?

---

## PrÃ³ximos Passos

Com o PDF processado em chunks, vÃ¡ para:
- **SKILL_03_LLM_EXTRACTION.md** â€” enviar os chunks para Gemini e extrair os dados

