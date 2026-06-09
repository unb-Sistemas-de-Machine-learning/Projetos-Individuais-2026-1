from __future__ import annotations

from apscheduler.schedulers.background import BackgroundScheduler

from uda_pipeline.services.collector_job import run_ri_collection_cycle
from uda_pipeline.settings import settings


class CollectionScheduler:
    def __init__(self) -> None:
        self._scheduler = BackgroundScheduler(timezone="UTC")

    def start(self) -> None:
        if self._scheduler.running:
            return
        self._scheduler.add_job(
            run_ri_collection_cycle,
            trigger="interval",
            minutes=settings.poll_interval_minutes,
            id="ri-collection-cycle",
            replace_existing=True,
            max_instances=1,
        )
        self._scheduler.start()

    def stop(self) -> None:
        if self._scheduler.running:
            self._scheduler.shutdown(wait=False)


scheduler = CollectionScheduler()
