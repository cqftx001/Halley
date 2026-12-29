import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .db import DATA, ROOT, connect, migrate


def create_app(path=None):
    path = path or DATA / "bagu.db"
    migrate(path)
    app = FastAPI(title="Halley", docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def local(request: Request, call_next):
        if request.url.hostname not in ("127.0.0.1", "localhost", "testserver"):
            return JSONResponse({"detail": "仅限本机"}, 403)
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            return JSONResponse({"detail": "请使用本机页面"}, 403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request, exc):
        # 无效地址可能含用户误粘贴的凭据，错误响应不带原输入值。
        return JSONResponse(
            {"detail": [{"loc": e["loc"], "msg": e["msg"]} for e in exc.errors()]}, 422
        )

    @app.exception_handler(ValueError)
    async def bad_request(request, exc):
        return JSONResponse({"detail": str(exc)}, 400)

    @app.get("/api/models")
    def models():
        try:
            with httpx.Client(timeout=2.0, trust_env=False) as client:
                r = client.get("http://127.0.0.1:11434/api/tags")
                r.raise_for_status()
                return [m["name"] for m in r.json()["models"]]
        except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
            raise ValueError("无法连接本机 Ollama，请先启动 Ollama") from exc

    @app.get("/api/health")
    def health():
        with connect(path) as db:
            return {
                "database": "ok",
                "version": db.execute("pragma user_version").fetchone()[0],
            }

    from . import asr, bank, diagnostics, interview, report

    app.include_router(bank.router(path))
    app.include_router(diagnostics.router(path))
    app.include_router(interview.router(path))
    app.include_router(report.router(path))
    app.include_router(asr.router(path.parent))
    from . import practice

    app.include_router(practice.router(path))
    from . import packs

    app.include_router(packs.router(path))
    dist = ROOT / "frontend/dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="web")
    return app
