"""
Lineage: record the provenance of every extracted data point.
"""
import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.database.models import Lineage

logger = logging.getLogger(__name__)


def record_lineage(
    session: Session,
    document_id: int,
    source_url: str,
    source_page: int | None,
) -> Lineage:
    """Persist a lineage record and return it (not yet committed)."""
    entry = Lineage(
        document_id=document_id,
        source_url=source_url,
        source_page=source_page,
        extraction_timestamp=datetime.now(timezone.utc),
    )
    session.add(entry)
    logger.debug(
        "Lineage recorded — doc_id=%s page=%s", document_id, source_page
    )
    return entry
