"""URL shortener API for the ESOF401 final assignment."""

import asyncio
import logging
import secrets
import string
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel

from app.logging_config import setup_logging
from app.metrics import LATENCY, LINKS_CREATED, REQUESTS

setup_logging()
logger = logging.getLogger("urlshortener")

app = FastAPI(title="URL Shortener")

CODE_ALPHABET = string.ascii_letters + string.digits
CODE_LENGTH = 6

# In-memory storage: code -> {"url", "clicks", "created_at"}. Data is lost on restart.
links: dict[str, dict] = {}


class ShortenRequest(BaseModel):
    url: str


def is_valid_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def new_code() -> str:
    while True:
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        if code not in links:
            return code


@app.middleware("http")
async def observe_requests(request: Request, call_next):
    """Logs every request and records it in the Prometheus metrics."""
    # Prometheus scrapes /metrics every few seconds; recording those calls would only add noise.
    if request.url.path == "/metrics":
        return await call_next(request)

    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("unhandled error", extra={"method": request.method, "path": request.url.path})
        response = JSONResponse({"detail": "Internal server error"}, status_code=500)
    duration = time.perf_counter() - start

    status = response.status_code
    # Route template such as "/{code}"; unknown paths share one label to keep metrics small.
    route = request.scope.get("route")
    endpoint = route.path if route else "unmatched"
    REQUESTS.labels(request.method, endpoint, str(status)).inc()
    LATENCY.labels(request.method, endpoint).observe(duration)

    level = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
    logger.log(
        level,
        "request completed",
        extra={
            "method": request.method,
            "path": request.url.path,
            "status": status,
            "duration_ms": round(duration * 1000, 2),
        },
    )
    return response


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/metrics")
async def metrics():
    """Prometheus scrape endpoint (text exposition format)."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/shorten", status_code=201)
async def shorten(body: ShortenRequest, request: Request):
    if not is_valid_url(body.url):
        logger.warning("invalid url rejected", extra={"url": body.url})
        raise HTTPException(status_code=400, detail="Invalid URL: must start with http:// or https://")

    code = new_code()
    links[code] = {
        "url": body.url,
        "clicks": 0,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    LINKS_CREATED.inc()
    logger.info("link created", extra={"code": code, "url": body.url})
    return {"code": code, "short_url": f"{request.base_url}{code}", "url": body.url}


@app.get("/stats/{code}")
async def stats(code: str):
    link = links.get(code)
    if link is None:
        logger.warning("stats requested for unknown code", extra={"code": code})
        raise HTTPException(status_code=404, detail="Short code not found")
    return {"code": code, **link}


@app.get("/slow")
async def slow(seconds: float = Query(1.0, ge=0, le=5)):
    """Demo endpoint: waits `seconds` to make latency visible on dashboards."""
    await asyncio.sleep(seconds)
    return {"slept_seconds": seconds}


@app.get("/error")
async def error():
    """Demo endpoint: simulates an internal failure to produce a 500 and an error log."""
    raise RuntimeError("simulated internal failure")


# Must stay last: it matches any single path segment, so it would shadow the routes above.
@app.get("/{code}")
async def redirect(code: str):
    link = links.get(code)
    if link is None:
        logger.warning("unknown code", extra={"code": code})
        raise HTTPException(status_code=404, detail="Short code not found")
    link["clicks"] += 1
    logger.info("redirect", extra={"code": code, "url": link["url"]})
    return RedirectResponse(link["url"], status_code=307)
