"""Root FastAPI entry point mounting all 4 top-level persona apps (b2c, b2b, admin, delivery_partner) and db."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from admin.router import router as admin_router
from b2b.flow_router import router as b2b_flow_router
from b2b.router import router as b2b_router
from b2c.flow_router import router as b2c_flow_router
from b2c.flow_router import v1_router as b2c_v1_router
from b2c.router import router as b2c_router
from db.database import SessionLocal, init_db
from db.seed import seed_database
from delivery_partner.router import router as delivery_router
from edge.router import router as edge_router
from shared.config import settings

ROOT_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database schema and seed baseline data on startup."""
    init_db()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Dairy Supply Chain & E-Commerce Platform with top-level b2c, b2b, admin, delivery_partner, and db folders.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# RFC 7807 application/problem+json error handler (Section 7)
@app.exception_handler(HTTPException)
async def problem_json_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        media_type="application/problem+json",
        content={
            "type": f"https://puredairy.local/problems/http-{exc.status_code}",
            "title": "Request Error",
            "status": exc.status_code,
            "detail": exc.detail,
            "instance": str(request.url.path),
        },
    )


# Mount 4 separate persona API routers + FastAPI Edge router + B2C FigJam flow routes
app.include_router(edge_router)
app.include_router(b2c_router)
app.include_router(b2c_flow_router)
app.include_router(b2c_v1_router)
app.include_router(b2b_router)
app.include_router(b2b_flow_router)
app.include_router(admin_router)
app.include_router(delivery_router)

# Mount shared assets and each persona's UI directory
app.mount("/shared", StaticFiles(directory=str(ROOT_DIR / "shared")), name="shared-assets")
for persona in ("b2c", "b2b", "admin", "delivery_partner"):
    ui_dir = ROOT_DIR / persona / "ui"
    if ui_dir.exists():
        app.mount(f"/{persona}/ui", StaticFiles(directory=str(ui_dir), html=True), name=f"{persona}-ui")


@app.get("/")
def root_portal():
    return FileResponse(str(ROOT_DIR / "shared" / "index.html"))


@app.get("/api/health")
def health_check():
    return {"status": "ok", "app": settings.APP_NAME, "version": settings.APP_VERSION}
