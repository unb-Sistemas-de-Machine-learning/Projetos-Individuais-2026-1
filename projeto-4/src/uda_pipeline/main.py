from fastapi import FastAPI

from uda_pipeline.api.routes import router
from uda_pipeline.storage.sqlite_db import init_db
from uda_pipeline.services.scheduler import scheduler

app = FastAPI(title="UDA Pipeline")
app.include_router(router)


@app.on_event("startup")
def startup_event() -> None:
    init_db()
    scheduler.start()


@app.on_event("shutdown")
def shutdown_event() -> None:
    scheduler.stop()
