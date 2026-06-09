# SKILL 01 â€” Scraping dos Portais RI (RelaÃ§Ãµes com Investidores)
> **Como detectar e coletar novos PDFs de prÃ©vias operacionais automaticamente**

---

## Objetivo

Monitorar automaticamente os portais de RI das incorporadoras e detectar quando novos PDFs de prÃ©vias operacionais sÃ£o publicados, sem sobrecarregar os servidores e sem processar o mesmo arquivo duas vezes.

---

## ConfiguraÃ§Ã£o das Empresas (`scraper/companies.py`)

Este arquivo centraliza as configuraÃ§Ãµes de cada incorporadora. Ã‰ o Ãºnico lugar que vocÃª precisa alterar quando adicionar novas empresas.

```python
# scraper/companies.py

from dataclasses import dataclass
from typing import Optional

@dataclass
class Company:
    name: str           # Nome como aparecerÃ¡ no banco
    ri_url: str         # URL da Central de Resultados
    pdf_selector: str   # Seletor CSS para encontrar links de PDF
    pdf_keyword: str    # Palavra-chave que identifica prÃ©vias operacionais
    base_url: str       # URL base para construir links relativos

COMPANIES = [
    Company(
        name="MRV",
        ri_url="https://ri.mrv.com.br/pt-br/informacoes-financeiras/central-de-resultados",
        pdf_selector="a[href*='.pdf']",
        pdf_keyword="previa",
        base_url="https://ri.mrv.com.br"
    ),
    Company(
        name="Cury",
        ri_url="https://ri.cury.com.br/resultados",
        pdf_selector="a[href*='.pdf']",
        pdf_keyword="prÃ©via",
        base_url="https://ri.cury.com.br"
    ),
    Company(
        name="Tenda",
        ri_url="https://ri.construtora-tenda.com/pt-br/central-de-resultados",
        pdf_selector="a[href$='.pdf']",
        pdf_keyword="operacional",
        base_url="https://ri.construtora-tenda.com"
    ),
    Company(
        name="Plano&Plano",
        ri_url="https://ri.planoplano.com.br/central-de-resultados",
        pdf_selector="a[href*='pdf']",
        pdf_keyword="prÃ©via",
        base_url="https://ri.planoplano.com.br"
    ),
    Company(
        name="Direcional",
        ri_url="https://ri.direcional.com.br/pt/resultados/central-de-resultados",
        pdf_selector="a[href*='.pdf']",
        pdf_keyword="prÃ©via",
        base_url="https://ri.direcional.com.br"
    ),
    Company(
        name="Pacaembu",
        ri_url="https://ri.pacaembuconstrutora.com.br/resultados",
        pdf_selector="a[href*='.pdf']",
        pdf_keyword="operacional",
        base_url="https://ri.pacaembuconstrutora.com.br"
    ),
]
```

---

## O Scraper Principal (`scraper/ri_scraper.py`)

```python
# scraper/ri_scraper.py

import requests
import hashlib
import time
import logging
from pathlib import Path
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from typing import Optional
from .companies import COMPANIES, Company

logger = logging.getLogger(__name__)

# Headers para simular um navegador real (evita bloqueio 403)
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# Pasta onde os PDFs serÃ£o salvos localmente
PDF_CACHE_DIR = Path("data/pdfs")
PDF_CACHE_DIR.mkdir(parents=True, exist_ok=True)


def get_page_html(url: str, timeout: int = 30) -> Optional[str]:
    """Acessa uma URL e retorna o HTML da pÃ¡gina."""
    try:
        response = requests.get(url, headers=HEADERS, timeout=timeout)
        response.raise_for_status()
        return response.text
    except requests.RequestException as e:
        logger.error(f"Erro ao acessar {url}: {e}")
        return None


def extract_pdf_links(html: str, company: Company) -> list[str]:
    """
    Extrai links de PDF da pÃ¡gina RI de uma empresa.
    Filtra apenas links que contÃªm a palavra-chave da empresa (ex: 'prÃ©via').
    """
    soup = BeautifulSoup(html, "html.parser")
    links = soup.select(company.pdf_selector)
    
    pdf_urls = []
    for link in links:
        href = link.get("href", "")
        text = link.get_text(strip=True).lower()
        
        # Verifica se o texto do link contÃ©m a palavra-chave
        if company.pdf_keyword.lower() in text or company.pdf_keyword.lower() in href.lower():
            # ConstrÃ³i URL absoluta se for relativa
            full_url = urljoin(company.base_url, href)
            pdf_urls.append(full_url)
    
    logger.info(f"[{company.name}] {len(pdf_urls)} PDFs encontrados em {company.ri_url}")
    return pdf_urls


def compute_sha256_from_url(url: str) -> Optional[str]:
    """
    Baixa o PDF da URL e computa seu hash SHA-256.
    Retorna o hash sem baixar o arquivo inteiro se possÃ­vel.
    
    IMPORTANTE: Este hash Ã© a chave de idempotÃªncia do pipeline.
    Um mesmo PDF sempre terÃ¡ o mesmo hash, mesmo se a URL mudar.
    """
    try:
        # HEAD request para verificar se Ã© PDF antes de baixar tudo
        head = requests.head(url, headers=HEADERS, timeout=15, allow_redirects=True)
        content_type = head.headers.get("Content-Type", "")
        
        if "pdf" not in content_type.lower() and not url.endswith(".pdf"):
            logger.warning(f"URL nÃ£o parece ser um PDF: {url} ({content_type})")
            return None
        
        # Baixa o conteÃºdo
        response = requests.get(url, headers=HEADERS, timeout=60, stream=True)
        response.raise_for_status()
        
        # Computa SHA-256 em streaming (nÃ£o carrega tudo na memÃ³ria)
        sha256 = hashlib.sha256()
        content_bytes = b""
        for chunk in response.iter_content(chunk_size=8192):
            sha256.update(chunk)
            content_bytes += chunk
        
        return sha256.hexdigest(), content_bytes
    
    except requests.RequestException as e:
        logger.error(f"Erro ao baixar PDF {url}: {e}")
        return None, None


def save_pdf_locally(content: bytes, company_name: str, pdf_hash: str) -> Path:
    """Salva o PDF no cache local para evitar re-download."""
    filename = f"{company_name}_{pdf_hash[:12]}.pdf"
    filepath = PDF_CACHE_DIR / filename
    
    if not filepath.exists():
        filepath.write_bytes(content)
        logger.info(f"PDF salvo em: {filepath}")
    
    return filepath


def scrape_company(company: Company) -> list[dict]:
    """
    Faz o scraping completo de uma empresa.
    Retorna lista de dicionÃ¡rios com: url, hash, bytes do PDF.
    """
    logger.info(f"Verificando portal RI de {company.name}...")
    
    html = get_page_html(company.ri_url)
    if not html:
        return []
    
    pdf_urls = extract_pdf_links(html, company)
    
    results = []
    for url in pdf_urls:
        # Intervalo educado entre requests (nÃ£o sobrecarregar o servidor)
        time.sleep(2)
        
        hash_result = compute_sha256_from_url(url)
        if hash_result and hash_result[0]:
            pdf_hash, pdf_bytes = hash_result
            results.append({
                "company": company.name,
                "url": url,
                "hash": pdf_hash,
                "bytes": pdf_bytes,
            })
    
    return results


def scrape_all_companies() -> list[dict]:
    """Scrapa todos os portais RI configurados. Chamado pelo scheduler."""
    all_results = []
    
    for company in COMPANIES:
        try:
            results = scrape_company(company)
            all_results.extend(results)
            # Pausa maior entre empresas diferentes
            time.sleep(5)
        except Exception as e:
            logger.error(f"Erro inesperado ao processar {company.name}: {e}")
    
    logger.info(f"Scraping completo. {len(all_results)} PDFs encontrados no total.")
    return all_results
```

---

## O Agendador (`scraper/scheduler.py`)

```python
# scraper/scheduler.py

import logging
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

logger = logging.getLogger(__name__)


def create_scheduler(pipeline_function) -> BackgroundScheduler:
    """
    Cria e configura o scheduler.
    
    pipeline_function: funÃ§Ã£o que recebe um PDF e processa
    (serÃ¡ implementada na Camada B â€” Processamento)
    """
    scheduler = BackgroundScheduler(timezone="America/Sao_Paulo")
    
    def scrape_and_process():
        """FunÃ§Ã£o executada pelo scheduler: scrapa e processa novos PDFs."""
        from .ri_scraper import scrape_all_companies
        from catalog.catalog_db import is_hash_known, register_pdf
        
        logger.info("Scheduler: iniciando varredura dos portais RI...")
        
        new_pdfs = scrape_all_companies()
        
        processed_count = 0
        skipped_count = 0
        
        for pdf_data in new_pdfs:
            # VERIFICAÃ‡ÃƒO DE IDEMPOTÃŠNCIA: jÃ¡ processamos este PDF?
            if is_hash_known(pdf_data["hash"]):
                logger.debug(f"JÃ¡ processado: {pdf_data['url']} (hash={pdf_data['hash'][:8]}...)")
                skipped_count += 1
                continue
            
            # PDF novo! Dispara o pipeline de processamento
            logger.info(f"Novo PDF detectado: {pdf_data['url']}")
            try:
                pipeline_function(pdf_data)
                processed_count += 1
            except Exception as e:
                logger.error(f"Erro ao processar {pdf_data['url']}: {e}")
        
        logger.info(
            f"Ciclo completo. Novos: {processed_count} | Ignorados (duplicados): {skipped_count}"
        )
    
    # Agenda para rodar todo dia Ã s 08:00 (horÃ¡rio de BrasÃ­lia)
    scheduler.add_job(
        scrape_and_process,
        trigger=CronTrigger(hour=8, minute=0),
        id="daily_scrape",
        name="Varredura diÃ¡ria dos portais RI",
        replace_existing=True,
    )
    
    return scheduler
```

---

## EstratÃ©gias para Sites DifÃ­ceis

Alguns portais RI usam JavaScript para carregar o conteÃºdo dinamicamente, o que quebra o `requests` + `BeautifulSoup`. Nesses casos:

### OpÃ§Ã£o 1: Selenium (sites com JavaScript)

```python
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
import time

def get_page_html_dynamic(url: str) -> str:
    """Para sites que carregam conteÃºdo via JavaScript."""
    options = Options()
    options.add_argument("--headless")          # Sem janela
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    
    driver = webdriver.Chrome(options=options)
    driver.get(url)
    time.sleep(3)  # Aguarda JavaScript carregar
    html = driver.page_source
    driver.quit()
    return html
```

### OpÃ§Ã£o 2: Verificar RSS (quando disponÃ­vel)

```python
import feedparser

def check_rss_feed(rss_url: str) -> list[str]:
    """Para empresas que publicam RSS no portal RI."""
    feed = feedparser.parse(rss_url)
    pdf_links = []
    
    for entry in feed.entries:
        # Procura por links PDF nos enclosures
        for link in entry.get("links", []):
            if link.get("type") == "application/pdf":
                pdf_links.append(link["href"])
    
    return pdf_links
```

---

## Tratamento de Erros Comuns

| Erro                  | Causa ProvÃ¡vel              | SoluÃ§Ã£o                              |
|-----------------------|-----------------------------|--------------------------------------|
| HTTP 403 Forbidden    | Bot detection               | Adicionar User-Agent realista        |
| HTTP 404              | URL desatualizada           | Atualizar `companies.py`             |
| Timeout               | Servidor lento              | Aumentar `timeout` para 60s         |
| PDF sem conteÃºdo      | Site usa JavaScript         | Usar Selenium                        |
| Links relativos       | `href="/docs/prev.pdf"`     | `urljoin(base_url, href)`            |

---

## Teste Manual do Scraper

```python
# teste_scraper.py
from scraper.ri_scraper import scrape_company
from scraper.companies import COMPANIES

# Testa apenas uma empresa primeiro
empresa = COMPANIES[0]  # MRV
resultados = scrape_company(empresa)

print(f"Empresa: {empresa.name}")
print(f"PDFs encontrados: {len(resultados)}")
for r in resultados:
    print(f"  URL: {r['url']}")
    print(f"  Hash: {r['hash'][:16]}...")
    print()
```

---

## PrÃ³ximos Passos

ApÃ³s implementar o scraper, vÃ¡ para:
- **SKILL_02_PDF_PROCESSING.md** â€” para processar os PDFs baixados
- **SKILL_05_CATALOGO_DADOS.md** â€” para implementar `is_hash_known()`

