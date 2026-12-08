import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from app.errors import install_error_handlers
from app.db import pool
from app.holds import router as holds_router
from app.bookings import router as bookings_router
from app.admin import router as admin_router
from app.search import router as search_router
from app.restart import wait_after_restart

BOOT_ID = uuid.uuid4().hex


@asynccontextmanager
async def lifespan(app: FastAPI):
    await wait_after_restart()
    pool.open(wait=True)
    yield
    pool.close()


app = FastAPI(lifespan=lifespan)
install_error_handlers(app)
app.include_router(holds_router)
app.include_router(bookings_router)
app.include_router(admin_router)
app.include_router(search_router)


@app.middleware("http")
async def server_timing(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000
    response.headers["Server-Timing"] = f"app;dur={elapsed_ms:.1f}"
    return response


@app.get("/health")
def health():
    with pool.connection() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok", "boot_id": BOOT_ID, "version": "0.1"}