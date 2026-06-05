"""API routes."""
from collections.abc import Generator

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.models import OperationalMetric
from app.database.session import get_session

router = APIRouter()


def get_db() -> Generator[Session, None, None]:
    session = get_session()
    try:
        yield session
    finally:
        session.close()


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/api/conjuntura")
def conjuntura(
    company: str | None = Query(default=None),
    year: int | None = Query(default=None),
    quarter: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """
    Return extracted operational metrics with optional filters.

    Query params:
      - company  (e.g. MRV, Direcional, Cury)
      - year     (e.g. 2025)
      - quarter  (1–4)
    """
    q = db.query(OperationalMetric)

    if company:
        q = q.filter(OperationalMetric.company.ilike(f"%{company}%"))
    if year:
        q = q.filter(OperationalMetric.year == year)
    if quarter:
        q = q.filter(OperationalMetric.quarter == quarter)

    rows = q.order_by(
        OperationalMetric.company,
        OperationalMetric.year.desc(),
        OperationalMetric.quarter.desc(),
    ).all()

    return [
        {
            "id": r.id,
            "company": r.company,
            "year": r.year,
            "quarter": r.quarter,
            "launches_vgv": r.launches_vgv,
            "net_sales_vgv": r.net_sales_vgv,
            "inventory_vgv": r.inventory_vgv,
            "vso": r.vso,
            "launched_units": r.launched_units,
            "sold_units": r.sold_units,
        }
        for r in rows
    ]

