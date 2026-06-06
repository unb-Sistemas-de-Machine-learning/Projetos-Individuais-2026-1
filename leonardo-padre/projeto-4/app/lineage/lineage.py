"""Registra a proveniência (linhagem) de cada dado extraído."""
import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.database.models import Linhagem

logger = logging.getLogger(__name__)


def registrar_linhagem(
    session: Session,
    documento_id: int,
    source_pdf_url: str,
    source_pdf_hash: str,
    pagina_origem: int | None,
) -> Linhagem:
    entrada = Linhagem(
        documento_id=documento_id,
        source_pdf_url=source_pdf_url,
        source_pdf_hash=source_pdf_hash,
        pagina_origem=pagina_origem,
        extraido_em=datetime.now(timezone.utc),
    )
    session.add(entrada)
    logger.debug("Linhagem registrada — doc_id=%s página=%s", documento_id, pagina_origem)
    return entrada
