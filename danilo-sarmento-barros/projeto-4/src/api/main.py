from fastapi import FastAPI
from src.api.routes import router
from src.core.database import Base, engine

Base.metadata.create_all(bind=engine)

app = FastAPI(title="API UDA Habitacional")
app.include_router(router, prefix="/api")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
