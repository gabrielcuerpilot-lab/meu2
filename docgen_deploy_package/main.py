import importlib
import traceback
import os
import pathlib

from fastapi import FastAPI, Path
from fastapi.responses import RedirectResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

# Base dirs
BASE_DIR = pathlib.Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR.mkdir(exist_ok=True)
TEMPLATES_DIR.mkdir(exist_ok=True)

# Create app BEFORE any decorator use
app = FastAPI(title="trabalho - unified app")

# ---------------- CORS ----------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:9000",
        "http://localhost:9000",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------- Static / Root ----------------
app.mount("/static", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
app.mount("/static/templates", StaticFiles(directory=str(TEMPLATES_DIR)), name="templates")

@app.get("/")
def root():
    return RedirectResponse(url="/static/frontend.html")

# ---------------- Download endpoint (safe) ----------------
@app.get("/download/{filename}")
def download_file(filename: str = Path(...)):
    safe_name = pathlib.Path(filename).name
    file_path = STATIC_DIR / safe_name
    if not file_path.exists():
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    return FileResponse(path=str(file_path), filename=safe_name, media_type="application/octet-stream")

# ---------------- Try to mount docgen and ingest ----------------
def try_mount(module_name: str, prefix: str):
    try:
        mod = importlib.import_module(module_name)
    except Exception:
        print(f"Failed to import {module_name} — traceback below:")
        traceback.print_exc()
        return False

    mounted = []
    try:
        if hasattr(mod, "app"):
            app.mount(f"/{prefix}", getattr(mod, "app"))
            mounted.append("app")
        if hasattr(mod, "router"):
            app.include_router(getattr(mod, "router"), prefix=f"/{prefix}")
            mounted.append("router")
    except Exception:
        print(f"Error while mounting {module_name} — traceback below:")
        traceback.print_exc()
        return False

    if mounted:
        print(f"{module_name} mounted at /{prefix}, exposed: {mounted}")
        return True
    else:
        print(f"{module_name} imported but has no 'app' or 'router' attribute.")
        return False

docgen_mounted = try_mount("docgen", "docgen")
ingest_mounted = try_mount("ingest", "ingest")

# ---------------- Fallback debug routers (for development/testing) ----------------
from fastapi import APIRouter

def mount_debug_if_missing(prefix: str, route_defs: dict):
    if any(r.path.startswith(f"/{prefix}") for r in app.routes):
        return
    router = APIRouter()
    for path, func in route_defs.items():
        router.add_api_route(path, func, methods=["POST"])
    app.include_router(router, prefix=f"/{prefix}")
    print(f"debug fallback mounted at /{prefix}")

async def _debug_generate(payload: dict = None):
    return JSONResponse(
        {
            "ok": True,
            "note": "DEBUG fallback for docgen",
            "received": payload,
            "docx": "/static/fake_output.docx",
            "pdf": None,
            "html": "/static/fake_output.docx",
        }
    )

async def _debug_ingest(payload: dict = None):
    return JSONResponse(
        {"ok": True, "note": "DEBUG fallback for ingest", "received": payload}
    )

mount_debug_if_missing("docgen", {"/generate": _debug_generate})
mount_debug_if_missing("ingest", {"/upload": _debug_ingest})

# ---------------- Health endpoint ----------------
@app.get("/health")
def health():
    files = {}
    for fname in ["model_pipeline.joblib"]:
        files[fname] = os.path.exists(fname)
    return {"status": "ok", "files": files}

# ---------------- Templates listing endpoint ----------------
@app.get("/templates/list")
def list_templates():
    files = []
    for p in sorted(TEMPLATES_DIR.glob("*.html")):
        files.append({
            "name": p.name,
            "path": f"/static/templates/{p.name}",
            "mtime": p.stat().st_mtime,
            "size": p.stat().st_size,
        })
    return {"ok": True, "templates": files}
