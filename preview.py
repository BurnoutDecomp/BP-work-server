"""Local-only dashboard preview. Read the public data without copying production databases."""
from __future__ import annotations

import asyncio
import re
import time
from collections import OrderedDict
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from bp_work_server.github import GitHubClient
from bp_work_server.history import pc_progress_points
from bp_work_server.project import ACTIVE, BUILDS, BuildProgress
from bp_work_server.routes.static import THEME_COLOR_META, StaticAssets, static_dir
from bp_work_server.services.page import fill_page

SITE = "https://decomp.adriwin.fr"
READS = {
    "bytematch": "/api/bytematch/summary",
    "bytematch_functions": "/api/bytematch/functions?sort=size&order=desc&limit=10&offset=0",
    "bytematch_map": "/api/bytematch/map?include_functions=false",
}
ARCHIVE_READS = {
    "state": "/dashboard/state",
    "builds": "/api/builds",
    "gap_files": "/api/audit/files?gaps_only=true&sort=weight&order=desc&limit=10&offset=0",
    "gap_top": "/api/audit/top?category=MISSING_CASE&limit=12",
    "history": "/api/history",
}
PUBLIC = re.compile(
    r"/(?:dashboard/state|events/file-history|api/(?:bytematch/(?:summary|functions|map|files)"
    r"|builds(?:/\d+/contents)?|audit/(?:top|summary|files|functions)|stubs(?:/top|/files)?"
    r"|asm/functions|history|facets|progress-map|goal|profile|tus?|funcs))"
)


@asynccontextmanager
async def lifespan(app):
    app.state.github = GitHubClient(ref="x360", token=None)
    app.state.cache = OrderedDict()
    async with httpx.AsyncClient(base_url=SITE, timeout=25) as client:
        app.state.client = client
        try:
            yield
        finally:
            await app.state.github.aclose()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticAssets(directory=str(static_dir())))


async def public(path: str) -> httpx.Response:
    cache = app.state.cache
    if path in cache and cache[path][0] > time.monotonic():
        return cache[path][1]
    result = await app.state.client.get(path)
    if result.is_success and len(result.content) < 8_000_000:
        cache[path] = (time.monotonic() + 55, result)
        cache.move_to_end(path)
        while len(cache) > 40:
            cache.popitem(last=False)
    return result


@app.get("/", response_class=HTMLResponse)
@app.get("/builds/{target}", response_class=HTMLResponse)
async def page(target: str = ACTIVE, archive: bool = False):
    if target not in BUILDS:
        raise HTTPException(404)
    paths = {k: v for k, v in READS.items() if target == ACTIVE or not k.startswith("bytematch_")}
    if archive:
        paths.update(ARCHIVE_READS)
    results = await asyncio.gather(*(public(path) for path in paths.values()), return_exceptions=True)
    data = {k: value.json() for k, value in zip(paths, results, strict=True)
            if isinstance(value, httpx.Response) and value.is_success}
    data["github"] = app.state.github.last_overview
    data["target"] = target
    if target != ACTIVE:
        data["targets"] = {ACTIVE: BuildProgress.from_summary(data.get("bytematch"))}
        data["bytematch"] = {"available": False}
    source = static_dir().joinpath("index.html").read_text(encoding="utf-8")
    if archive:
        data["gap_top"] = data.get("gap_top", {}).get("items", [])
        data["history"] = data.get("history", {}).get("points", [])
        source = source.replace('<details id="legacy">', '<details id="legacy" open>')
    source = source.replace(THEME_COLOR_META, "")
    return fill_page(source, data, datetime.now(timezone.utc))


@app.get("/github/overview")
async def github():
    return await app.state.github.overview()


@app.get("/api/history/pc")
async def pc_history():
    points = (await public("/api/history")).json()["points"]
    return {"points": pc_progress_points(points)}


@app.get("/api/bytematch/history")
async def history(target: str = ACTIVE):
    if target != ACTIVE:
        raise HTTPException(404)
    # The published long-term series includes all runs. The public summary caps these at 365.
    points = (await public("/api/history")).json()["points"]
    return {"points": [
        {"imported_at": p["ts"], "commit": p.get("bm_commit"), "bytes": p.get("bm_bytes"),
         "exact_bytes": p.get("bm_exact_bytes"), "functions": p.get("bm_functions"),
         "exact": p.get("bm_exact"), "nonmatching": p.get("bm_nonmatching")}
        for p in points if "bytematch" in p["sources"]
    ]}


@app.api_route("/{path:path}", methods=["HEAD", "GET"])
async def read_only(request: Request, path: str):
    if re.fullmatch(r"download/(?:latest|\d+)(?:/update)?", path):
        if request.method == "HEAD":
            check = await app.state.client.head("/" + path)
            return Response(status_code=check.status_code)
        return RedirectResponse(f"{SITE}/{path}")
    if path.startswith("api/bytematch/") and request.query_params.get("target", ACTIVE) != ACTIVE:
        raise HTTPException(404)
    if not PUBLIC.fullmatch("/" + path):
        raise HTTPException(404)
    result = await public("/" + path + ("?" + request.url.query if request.url.query else ""))
    return Response(result.content, status_code=result.status_code, media_type="application/json")


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8766)
