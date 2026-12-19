"""Local FastAPI adapter. Run one Uvicorn process per data directory."""

import asyncio
import logging
import os
import secrets
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import quote
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from fastapi.security import APIKeyHeader

import core
from jobs import JobConflict, JobNotFound, Jobs

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
api_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def split_values(values):
    return [item.strip() for value in values or [] for item in value.split(",") if item.strip()]


def save_audio(upload, destination):
    if upload.size is not None and upload.size > core.MAX_BYTES:
        raise HTTPException(413, "Ukuran audio melebihi batas 2 GB.")
    total = 0
    with destination.open("xb") as output:
        while block := upload.file.read(1024 * 1024):
            total += len(block)
            if total > core.MAX_BYTES:
                raise HTTPException(413, "Ukuran audio melebihi batas 2 GB.")
            output.write(block)
    if not total:
        raise HTTPException(400, "Berkas audio kosong.")


def create_app(data_dir: Path | None = None, *, workers=2):
    directory = Path(data_dir or ROOT / "data").resolve()
    token = os.getenv("API_AUTH_TOKEN", "").strip().encode()
    origins = split_values([os.getenv("CORS_ORIGINS", "*")]) or ["*"]

    @asynccontextmanager
    async def lifespan(app):
        if not token:
            logging.warning("API_AUTH_TOKEN belum diatur. /jobs terbuka tanpa autentikasi. "
                            "Gunakan hanya untuk pengembangan lokal.")
        if "*" in origins:
            logging.warning("CORS_ORIGINS=* mengizinkan semua asal. Batasi untuk penggunaan LAN.")
        app.state.jobs = await asyncio.to_thread(Jobs, directory, workers)
        try:
            yield
        finally:
            await asyncio.to_thread(app.state.jobs.close)

    app = FastAPI(title="Transkrip Indonesia", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=origins,
                       allow_methods=["GET", "POST", "DELETE"],
                       allow_headers=["X-API-Key", "Content-Type"],
                       expose_headers=["Content-Disposition"])

    class JobRoute(APIRoute):
        """Reject anonymous uploads before FastAPI parses multipart bodies."""

        def get_route_handler(self):
            handler = super().get_route_handler()

            async def checked(request: Request):
                if token:
                    supplied = await api_header(request)
                    if not secrets.compare_digest(token, (supplied or "").encode()):
                        raise HTTPException(401, "X-API-Key tidak valid.")
                return await handler(request)

            return checked

    # Include the header in the OpenAPI schema for /docs.
    router = APIRouter(prefix="/jobs", route_class=JobRoute, dependencies=[Depends(api_header)])

    @app.exception_handler(JobNotFound)
    async def missing(request, exc):
        return JSONResponse({"detail": "Tugas tidak ditemukan."}, status_code=404)

    @app.exception_handler(JobConflict)
    async def conflict(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        # Default validation errors may echo raw input fields.
        return JSONResponse({"detail": "Parameter permintaan tidak valid."}, status_code=422)

    @app.exception_handler(sqlite3.Error)
    @app.exception_handler(OSError)
    async def storage_error(request, exc):
        return JSONResponse({"detail": "Penyimpanan lokal tidak tersedia."}, status_code=503)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    # Sync routes let FastAPI offload SQLite, file I/O and response preparation.
    @router.post("", status_code=202)
    def submit(file: UploadFile = File(...), diarize: bool = Form(False),
               timestamps: bool = Form(False), background: bool = Form(False),
               terms: list[str] | None = Form(None), languages: list[str] | None = Form(None)):
        jobs = app.state.jobs
        filename = Path((file.filename or "").replace("\\", "/")).name
        if (Path(filename).suffix.lower() not in core.MIME_TYPES or not filename.isprintable()
                or len(filename) > 255 or jobs.redact(filename) != filename):
            raise HTTPException(400, "Nama atau format audio tidak didukung.")
        job_id = uuid4().hex
        destination = jobs.path(job_id, filename)
        try:
            save_audio(file, destination)
            jobs.submit(job_id, filename, {
                "diarize": diarize, "timestamps": timestamps, "background": background,
                "terms": split_values(terms), "languages": split_values(languages),
            })
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        return {"job_id": job_id, "status": "queued"}

    @router.get("")
    def recent(limit: int = Query(20, ge=1, le=100)):
        return app.state.jobs.recent(limit)

    @router.get("/{job_id}")
    def details(job_id: str):
        return app.state.jobs.get(job_id)

    @router.get("/{job_id}/result")
    def result(job_id: str, format: Literal["json", "txt", "srt"] = "json"):
        payload = app.state.jobs.get(job_id, result=True)
        if format == "json":
            return JSONResponse(payload)
        content = payload["text" if format == "txt" else "srt"]
        if content is None:
            raise HTTPException(409, "Aktifkan timestamps untuk menghasilkan SRT.")
        stem = Path(payload["metadata"]["filename"]).stem
        filename = (stem + "_verbatim.txt") if format == "txt" else (stem + ".srt")
        disposition = f"attachment; filename*=UTF-8''{quote(filename, safe='')}"
        return Response(content, media_type="text/plain; charset=utf-8",
                        headers={"Content-Disposition": disposition})

    @router.post("/{job_id}/cancel", status_code=202)
    def cancel(job_id: str):
        return {"job_id": job_id, "status": app.state.jobs.cancel(job_id)}

    @router.delete("/{job_id}", status_code=204)
    def delete(job_id: str):
        app.state.jobs.delete(job_id)
        return Response(status_code=204)

    app.include_router(router)
    return app


app = create_app()
