from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends
from app.core.database import init_db
from app.core.security import require_service_key
from app.routes.order_routes import router as order_router
from app.routes.user_routes import router as user_router
from app.routes.automation_routes import router as automation_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="LogistIA | Intelligent Logistics", version="1.0.0",
              description="Extracción híbrida de pedidos, inventario y automatizaciones n8n.",
              lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok"}


for router in (order_router, user_router, automation_router):
    app.include_router(router, dependencies=[Depends(require_service_key)])
