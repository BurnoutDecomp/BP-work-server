from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bp_work_server.api import create_app
from bp_work_server.routes.static import THEME_COLOR_META, static_dir
from bp_work_server.services import dashboard as dashboard_service
from bp_work_server.services import page as page_service
from bp_work_server.services.page import (
    DOWNLOAD_DESIGN, ICONS, Edits, collation_key, download_data, download_view, fill_page, fixed, fmt_compact, pager,
    rel_time, sign_game, template_ids,
)
from bp_work_server.store import WorkStore, iso

NOW = datetime(2026, 11, 22, 15, 0, tzinfo=timezone.utc)
STATIC = Path(str(static_dir()))

BYTEMATCH = {
    "available": True,
    "meta": {"b5_commit": "dd72274ead61af76", "generated_at": "2026-11-22T14:30:44Z", "toolchain": "cl 14.00.6502",
             "verified_commit": "dd72274ead61af76", "verified_at": "2026-11-22T13:30:00Z", "behind": 0},
    "totals": {
        "all": {"bytes": 11166660, "functions": 31503, "matched": 10624, "matched_bytes": 3087564},
        "game": {"bytes": 8106804, "exact": 5752, "exact_bytes": 786876, "functions": 23683},
        "sdk": {"bytes": 2300688, "functions": 4872},
        "objects": {"compiled": 3710, "sources": 3710, "stale": 0},
    },
    "status_counts": {
        "exact": {"functions": 5752, "bytes": 786876}, "sdk": {"functions": 4872, "bytes": 2300688},
        "nonmatching": {"functions": 13793, "bytes": 6322204}, "missing": {"functions": 4138, "bytes": 997724},
        "unnamed": {"functions": 2948, "bytes": 760720},
    },
    "percent": {"matched_functions": 33.72, "exact_functions": 24.29, "exact_bytes": 9.71, "fuzzy_bytes": 35.6,
                "image_bytes": 27.65},
    "areas": [{"area": "GameSource/Gui", "bytes": 896804, "exact": 686, "exact_bytes": 88168, "functions": 2383,
               "fuzzy_bytes": 410410.9, "missing": 30, "nonmatching": 1667}],
    "recent": [{"artist": "8268D7B8", "name": "CgsSound::<Prepare>", "size": 20, "at": "2026-11-22T14:14:00Z",
                "commit": "dd72274ead61af76"}],
    "history": [
        {"commit": "aaa", "imported_at": "2026-11-01T10:00:00+00:00", "functions": 23600, "exact": 1761,
         "nonmatching": 16889, "missing": 5758},
        {"commit": "bbb", "imported_at": "2026-11-22T14:30:00+00:00", "functions": 23700, "exact": 5775,
         "nonmatching": 13791, "missing": 4134},
    ],
}

BUILDS = {
    "latest": {"id": 180, "commit_short": "12a1d5500e0b", "built_at": "2026-11-22T12:27:42.101229Z", "downloads": 3,
               "size_bytes": 5037977319, "download_url": "/download/180", "update_url": "/download/180/update",
               "bundle_size": 10024449, "assets_changed": False},
    "builds": [
        {"id": 180, "commit_short": "12a1d5500e0b", "built_at": "2026-11-22T12:27:42Z"},
        {"id": 179, "commit_short": "3add8adc5a37", "built_at": "2026-11-21T11:00:00Z"},
    ],
}

GITHUB = {
    "repo": {"owner": "BurnoutDecomp", "name": "b5-decomp", "ref": "dev"},
    "info": {"full_name": "BurnoutDecomp/b5-decomp", "description": "Burnout Paradise decompilation effort",
             "html_url": "https://github.com/BurnoutDecomp/b5-decomp", "stargazers_count": 26, "forks_count": 1,
             "open_issues_count": 11, "watchers_count": 4, "language": "C++", "pushed_at": "2026-11-22T13:00:00Z"},
    "latest_commit": {"short_sha": "d211923", "message": "ICE editor <HUD>", "author": "Adriwin", "login": "Adriwin06",
                      "avatar_url": "https://avatars.githubusercontent.com/u/1?v=4", "date": "2026-11-20T15:00:00Z",
                      "html_url": "https://github.com/BurnoutDecomp/b5-decomp/commit/d211923"},
    "commits": [{"short_sha": "d211923"}, {"short_sha": "e6e283f", "message": "Earlier", "author": "macadelic",
                                           "date": "2026-11-09T15:00:00Z"}],
    "tree": {"count": 6, "truncated": False, "tree": [
        {"path": "src", "type": "tree"}, {"path": "src/Game", "type": "tree"}, {"path": "src/Game/a.cpp", "type": "blob", "size": 10},
        {"path": "README.md", "type": "blob", "size": 2048}, {"path": "docs", "type": "tree"},
        {"path": "docs/GUIDE.md", "type": "blob", "size": 600},
    ]},
    "rate_limit": {"remaining": 39, "limit": 60, "authenticated": False},
    "errors": [],
    "fetched_at": 0,
}


@pytest.fixture(autouse=True)
def _no_token(monkeypatch):
    monkeypatch.setenv("BP_WORK_REQUIRE_TOKEN", "0")


def template() -> str:
    return page_service.compose_template(static_dir().joinpath("index.html").read_text(encoding="utf-8"))


def make_client(tmp_path) -> TestClient:
    store = WorkStore(tmp_path / "page.sqlite3")
    store.migrate()
    with store.connect() as con:
        con.execute(
            """
            INSERT INTO tu(id, source, status, n_funcs, n_decfigs, dest_path, updated_at)
            VALUES
              ('GameSource/A.cpp', 'decfigs', 'done', 1, 1, 'b5-decomp/src/GameSource/A.cpp', ?),
              ('GameSource/<img src=x>.cpp', 'decfigs', 'todo', 1, 1, 'b5-decomp/src/GameSource/B.cpp', ?)
            """,
            (iso(), iso()),
        )
        con.execute("INSERT INTO func(name, tu_id, status) VALUES('A::Run', 'GameSource/A.cpp', 'reviewed')")
        con.execute("INSERT INTO func(name, tu_id) VALUES('B::Run', 'GameSource/<img src=x>.cpp')")
    return TestClient(create_app(store))


def test_the_page_is_sent_with_the_figures_in_it(tmp_path):
    client = make_client(tmp_path)

    page = client.get("/?archive=true")

    assert page.status_code == 200
    assert page.headers["cache-control"] == "no-cache" and page.headers["vary"] == "User-Agent"
    text = page.text
    assert '<span id="subtitle" class="b5-hint">2 translation units · 2 functions</span>' in text
    assert '<strong id="tuPercent">50.0%</strong>' in text
    assert '<div class="metric-total" id="tuCount">1 / 2 complete</div>' in text
    assert '<span class="lg-label">done</span> <span class="lg-n">1</span> <span class="lg-pct">50.0%</span>' in text
    assert 'class="ring-seg seg-green lead" data-index="0"' in text
    assert '<span id="connectionText">Archived PC records</span>' in text
    assert '<span class="b5-license-chip__value" id="licenseChipValue">—</span>' in text
    # the queue's first page, not "No available TUs."
    assert '<div id="nextQueue" class="queue"><div class="queue-row clickable">' in text
    assert "No available TUs." not in text
    assert page_service.STATIC_DESCRIPTION in text
    assert 'id="headlines" class="headlines" aria-label="Reconstruction progress" hidden' in text
    # the store's empty lists, as app.js words them: nothing published, measured or audited
    assert '<div id="downloadSlot" class="wp-download" hidden></div>' in text
    assert "Nothing measured yet." in text and "No audit has been imported yet." in text
    assert '<button type="button" data-key="tu_done" class="evo-chip on">' in text
    # the repository panel waits for a GitHub overview, which the page never asks for first
    assert '<p id="repoDesc" class="gh-desc">Loading repository…</p>' in text
    # every element app.js looks up is still there, once
    assert set(template_ids(template())) <= set(template_ids(text))


@pytest.mark.parametrize(("path", "bot"), [("/", "Discordbot/2.0"), ("/builds/v16-ps3", "Twitterbot/1.0")])
def test_link_previews_use_the_burnoutdecomp_logo(tmp_path, path, bot):
    client = make_client(tmp_path)
    page = client.get(path, headers={"User-Agent": bot}).text
    image = re.search(r'property="og:image" content="(https://decomp\.adriwin\.fr/static/b5-ui/assets/burnoutdecomp-[^"]+)"', page)
    assert image and f'name="twitter:image" content="{image[1]}"' in page
    assert 'property="og:image:alt" content="BurnoutDecomp logo"' in page
    assert "seal-paradise-city.png" not in page
    response = client.get(image[1])
    assert response.status_code == 200 and response.headers["content-type"] == "image/png"
    # PNG's IHDR dimensions must match the size advertised to crawlers.
    for axis, offset in (("width", 16), ("height", 20)):
        size = int.from_bytes(response.content[offset:offset + 4], "big")
        assert f'property="og:image:{axis}" content="{size}"' in page


def test_dashboard_consumes_the_pinned_ui_distribution(tmp_path):
    client = make_client(tmp_path)
    page = client.get("/").text
    assert 'class="b5-ui b5-dashboard"' in page
    assert "<!-- b5:" not in page
    paths = set(re.findall(r'(?:src|href)="(/static/[^"?#]+)', page))
    assert "/static/b5-ui/dashboard.css" in paths
    assert "/static/b5-ui/assets/burnoutdecomp-favicon.svg" in paths
    assert {path for path in paths if not path.startswith("/static/b5-ui/")} == {"/static/app.js"}
    for path in paths | {"/static/b5-ui/dashboard.js", "/static/b5-ui/history-chart.js"}:
        assert client.get(path).status_code == 200, path


def test_text_from_the_database_is_escaped(tmp_path):
    page = make_client(tmp_path).get("/?archive=true").text

    assert "GameSource/&lt;img src=x&gt;.cpp" in page
    assert "<img src=x>" not in page


def test_without_figures_the_roadmap_still_renders(tmp_path, monkeypatch):
    async def nothing(_app):
        return None

    async def no_reads(_app):
        return {}

    monkeypatch.setattr(page_service, "dashboard_state_for_page", nothing)
    monkeypatch.setattr(page_service, "page_reads", no_reads)
    monkeypatch.setattr(page_service, "github_for_page", nothing)

    page = make_client(tmp_path).get("/").text

    assert 'id="phase-6"' in page and 'id="phase-1" class="phase active" open' in page
    assert 'id="byteValue">—' in page


def test_a_failure_to_fill_the_page_sends_the_template(tmp_path, monkeypatch):
    def broken(*_args):
        raise ValueError("boom")

    monkeypatch.setattr(page_service, "fill_page", broken)

    page = make_client(tmp_path).get("/").text

    assert page == template().replace(THEME_COLOR_META, "")


def test_a_slow_rebuild_leaves_the_page_with_the_last_state(tmp_path, monkeypatch):
    app = make_client(tmp_path).app
    app.state.dashboard_cache.update(data=None, expires_at=0.0, last={"totals": {"tus": 7}})
    release = threading.Event()

    def slow_build(*_args):
        release.wait(5)
        return {"totals": {"tus": 9}}

    monkeypatch.setattr(dashboard_service, "build_dashboard_state", slow_build)

    async def read():
        try:
            return await dashboard_service.dashboard_state_for_page(app, wait=0.05)
        finally:
            release.set()

    assert asyncio.run(read()) == {"totals": {"tus": 7}}


def test_the_github_overview_is_reused_and_a_slow_refresh_waited_for_briefly(tmp_path, monkeypatch):
    app = make_client(tmp_path).app
    github = app.state.github
    calls = []

    async def slow_overview():
        calls.append(1)
        await asyncio.sleep(5)

    monkeypatch.setattr(github, "overview", slow_overview)

    assert asyncio.run(page_service.github_for_page(app)) is None  # never the first request
    github.last_overview = {**GITHUB, "fetched_at": time.time()}
    assert asyncio.run(page_service.github_for_page(app)) is github.last_overview and not calls
    github.last_overview = {**GITHUB, "fetched_at": time.time() - 600}
    assert asyncio.run(page_service.github_for_page(app, wait=0.05)) is github.last_overview and calls


def test_byte_matching_is_written_in():
    page = fill_page(template(), {"bytematch": BYTEMATCH}, NOW)

    assert '<strong id="bytematchPercent">27.65%</strong>' in page
    assert '<div class="metric-total" id="bytematchCount">2.9 MB / 10.6 MB of code matches ARTIST</div>' in page
    assert 'id="bytematchScope"' in page
    assert 'role="switch"' in page
    assert 'id="bytematchUnit"' in page
    assert re.search(r'<span id="bytematchStamp" class="b5-ribbon b5-ribbon--gold" title="summary built '
                     r'2026-11-22 14:30:44 UTC · cl 14.00.6502">x360 dd72274ead · 29m ago</span>', page)
    assert '<span class="b5-meter__label">Source similarity · includes fuzzy matches</span> <span class="b5-meter__value">35.6%</span>' in page
    assert "9.7% exact" in page
    assert "25.9% fuzzy credit inside compiled, not matching" in page
    assert "all 3,710 native sources compile</span> · <span" in page
    assert "every record proven at x360 dd72274, 1h ago" in page
    recent = page.split('id="bytematchRecent"', 1)[1].split('</ol>', 1)[0]
    assert "CgsSound::&lt;Prepare&gt;" in recent
    assert "8268D7B8 · 20 bytes" in recent
    assert 'class="top-n"' not in recent
    assert "No whole-executable byte measurements yet." in page
    assert 'id="matchHistoryScope" type="button" role="switch" aria-checked="false"' in page
    # areas, folded to 8 on a phone, and the state filters with their counts
    assert '<div id="bytematchAreas" class="bm-area-list" data-fold="8">' in page
    assert '<span class="bm-area-nums">686 / 2,383 · 9.8%</span>' in page
    assert '<i class="sw sw-amber" aria-hidden="true"></i>compiled, not matching<span class="">13,793</span>' in page
    # the licence card's meter, and a description with the byte match alone
    assert 'aria-label="Code bytes matched" aria-valuenow="27.65"' in page
    assert 'Code bytes matched</span> <span class="b5-meter__value" data-b5-progress-label>27.65%</span>' in page
    assert "27.65% of catalogued code bytes matched." in page


def test_the_byte_match_list_is_written_in():
    functions = {"total": 34244, "items": [
        {"artist": "823A0A18", "name": "ProcessGameEvents", "size": 17744, "status": "nonmatching", "score": 91.26,
         "source": "src/GameSource/GameState/A.cpp", "stale": 1, "tu": "GameSource/A.cpp", "first_exact": None},
    ]}

    page = fill_page(template(), {"bytematch": BYTEMATCH, "bytematch_functions": functions}, NOW)

    assert ('<div class="evidence-file-meta">ARTIST 823A0A18 · 17,744 bytes · <a href="https://github.com/BurnoutDecomp/'
            'b5-decomp/blob/x360/src/GameSource/GameState/A.cpp" target="_blank" rel="noopener">') in page
    assert '<span class="b5-ribbon" data-tone="warning">compiled, not matching</span>' in page
    assert '<span class="b5-ribbon" title="Fuzzy match: how alike its instructions are to the original&#x27;s">91.3%</span>' in page
    assert '<span class="b5-ribbon" data-tone="info" title="Its source file' in page
    assert '<span id="bytematchRange" class="muted-text">1–10 of 34,244 functions</span>' in page
    assert '<span id="bmPageStatus" class="page-status">Page 1 of 3,425</span>' in page
    assert '<button id="bmPagePrev" class="b5-page-button" type="button" disabled>' in page


X360_MAP = {"units": [
    {"id": "GameSource/World/A.cpp", "bytes": 3000, "matched_bytes": 1000, "exact_bytes": 1000, "fuzzy_bytes": 2200.5,
     "function_count": 3, "recorded_funcs": 1, "exact_funcs": 1, "sdk_funcs": 0, "unidentified": False},
    {"id": "GameSource/Unity/../Gui/<B>.cpp", "bytes": 1024, "matched_bytes": 0, "exact_bytes": 0, "fuzzy_bytes": 512.3,
     "function_count": 2, "recorded_funcs": 0, "exact_funcs": 0, "sdk_funcs": 0, "unidentified": False},
    {"id": "class:Brn'Thing", "bytes": 500, "matched_bytes": 500, "exact_bytes": 200, "fuzzy_bytes": 200.0,
     "function_count": 2, "recorded_funcs": 2, "exact_funcs": 1, "sdk_funcs": 1, "unidentified": False},
    {"id": "SDKs/zlib/inflate.c", "bytes": 500, "matched_bytes": 0, "exact_bytes": 0, "fuzzy_bytes": 0.0,
     "function_count": 1, "recorded_funcs": 0, "exact_funcs": 0, "sdk_funcs": 0, "unidentified": False},
    {"id": "vendor:crt", "bytes": 6000, "matched_bytes": 6000, "exact_bytes": 0, "fuzzy_bytes": 0.0,
     "function_count": 10, "recorded_funcs": 10, "exact_funcs": 0, "sdk_funcs": 10, "unidentified": False},
    {"id": "unidentified:BURNOUT_X360_ARTIST.XEX", "bytes": 4096, "matched_bytes": 0, "exact_bytes": 0,
     "fuzzy_bytes": 0.0, "function_count": 7, "recorded_funcs": 0, "unidentified": True},
]}


def test_the_x360_tree_is_written_in():
    page = fill_page(template(), {"bytematch_map": X360_MAP}, NOW)

    node = template_ids(page)["x360TreeRows"]
    rows = page[node.open_end:node.close_start]
    # the whole program open, the Tab stop on it; the unnamed bucket left out
    assert ('<div class="bm-tree-row" role="row" aria-level="1" aria-expanded="true" data-id="root" tabindex="0" '
            'title="Whole program · 13 of 18 functions match (2 exact, 11 SDK library) · 7.3 KB of 10.8 KB of code '
            'matches (1.2 KB exact, 6.2 KB SDK library) · 83.6% alike, counting fuzzy matches">') in rows
    assert '<span class="bm-tree-pct">68.0%</span>' in rows
    assert "unidentified" not in rows
    # its top level by size, a tie by name, every row closed
    order = [rows.index(f'data-id="{key}"') for key in (
        "tu:vendor:crt", "dir:[&quot;GameSource&quot;]", "dir:[&quot;Classes&quot;]", "dir:[&quot;SDKs&quot;]")]
    assert order == sorted(order)
    assert rows.count('aria-expanded="false"') == 4
    assert ('<span class="twist" aria-hidden="true">▶</span><span class="icon" aria-hidden="true">📄</span>'
            '<span class="name">vendor:crt</span>') in rows
    assert ('<i class="bm-tree-exact" style="width: 0.00%;"></i><i class="bm-tree-sdk" style="width: 100.00%;"></i>'
            '<i class="bm-tree-alike" style="width: 0.00%;"></i>') in rows
    assert '<span class="bm-tree-cell bm-tree-num bm-tree-funcs" role="gridcell">13 / 18</span>' in rows
    assert ('<span id="x360TreeNote">The 7 unnamed functions of the console image (4.0 KB) are left out, as on the '
            "map: nothing can be paired with them yet.</span>") in page
    assert '<span id="x360MapCount" class="b5-ribbon b5-ribbon--gold">5 translation units</span>' in page
    # the tree stays behind its tab until app.js shows it
    assert '<div id="x360Tree" class="bm-tree" hidden>' in page


def test_the_x360_tree_groups_as_the_map_does():
    tree = page_service.build_x360_tree(X360_MAP)
    folders = {node["name"]: node for node in tree["children"]}

    assert [node["name"] for node in folders["GameSource"]["children"]] == ["World", "Gui"]
    assert folders["GameSource"]["children"][1]["children"][0]["name"] == "<B>.cpp"
    assert folders["Classes"]["children"][0]["name"] == "Brn'Thing"
    assert (folders["GameSource"]["bytes"], folders["GameSource"]["matched"], folders["GameSource"]["units"]) == (4024, 1000, 2)


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js to run the tree's script")
def test_the_x360_tree_is_the_script_s_own_markup(tmp_path):
    (tmp_path / "map.json").write_text(json.dumps(X360_MAP), encoding="utf-8")
    script = tmp_path / "tree.cjs"
    script.write_text(
        "const { readFileSync } = require('node:fs');\n"
        "// numbers as an English browser writes them, which is how the server writes them\n"
        "const toLocale = Number.prototype.toLocaleString;\n"
        "Number.prototype.toLocaleString = function (locale, options) { return toLocale.call(this, locale ?? 'en-US', options); };\n"
        f"const tree = require({json.dumps(str(STATIC / 'b5-ui' / 'x360-tree.js'))});\n"
        "const snapshot = JSON.parse(readFileSync(process.argv[2], 'utf8'));\n"
        "process.stdout.write(tree.firstRows(tree.buildFileTree(snapshot)));\n",
        encoding="utf-8",
    )
    drawn = subprocess.run(["node", str(script), str(tmp_path / "map.json")], capture_output=True, encoding="utf-8",
                           check=True).stdout

    assert drawn == page_service.x360_tree_rows(X360_MAP)


def test_the_latest_build_is_the_sign_app_js_draws():
    page = fill_page(template(), {"builds": BUILDS}, NOW)

    assert '<div id="downloadSlot" class="wp-download" data-download-design="sign-game">' in page
    assert 'id="download-group" data-dd-chooser data-phase="closed">' in page
    assert '<a class="dd-choice dd-choice--full dd-lane" href="/download/180">' in page
    assert '<a class="dd-choice dd-choice--update dd-lane" href="/download/180/update">' in page
    assert "<span>commit 12a1d5500e0b · <span data-dl=\"age\">2h ago</span></span>" in page
    assert "Game assets unchanged since build 3add8adc5a37 (1d ago)" in page
    assert '<span class="sv-supp" aria-hidden="true">Build 180 · 4.69 GB <i>▾</i></span>' in page


def test_the_download_notes_follow_app_js():
    latest = BUILDS["latest"]

    assert download_view({**latest, "update_url": None}, [], NOW)["note"] == {
        "text": "This build predates the exe-only update; the next published build will offer one."}
    assert download_view({**latest, "assets_changed": True}, [], NOW)["note"]["label"] == "Assets changed"
    assert download_view(latest, [latest], NOW)["note"] == {"text": "First published build: take the full game."}


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js to run the UI library")
def test_the_sign_is_the_ui_library_s_own_markup(tmp_path):
    view = download_view(BUILDS["latest"], BUILDS["builds"], NOW)
    module = (STATIC / "b5-ui" / "download-designs.js").as_uri()
    (tmp_path / "view.json").write_text(json.dumps(view), encoding="utf-8")
    script = tmp_path / "sign.mjs"
    script.write_text(
        f"import {{ readFileSync }} from 'node:fs';\n"
        f"import {{ downloadDesigns, downloadData }} from {json.dumps(module)};\n"
        f"const design = downloadDesigns.find((item) => item.id === {json.dumps(DOWNLOAD_DESIGN)});\n"
        "const view = JSON.parse(readFileSync(process.argv[2], 'utf8'));\n"
        "process.stdout.write(design.markup('download', downloadData(view)));\n",
        encoding="utf-8",
    )
    drawn = subprocess.run(["node", str(script), str(tmp_path / "view.json")], capture_output=True, encoding="utf-8",
                           check=True).stdout
    icons = (STATIC / "b5-ui" / "assets" / "icons.svg").as_uri()

    assert drawn.replace(icons, ICONS) == sign_game("download", download_data(view))


def test_the_page_draws_the_design_app_js_draws():
    app_js = STATIC.joinpath("app.js").read_text(encoding="utf-8")

    assert re.search(r'const DOWNLOAD_DESIGN = "([^"]+)"', app_js).group(1) == DOWNLOAD_DESIGN


def test_crawlers_are_kept_off_the_downloads(tmp_path):
    robots = make_client(tmp_path).get("/robots.txt")

    assert robots.status_code == 200 and robots.headers["content-type"].startswith("text/plain")
    assert "User-agent: *\nDisallow: /download/\n" in robots.text


def test_the_console_gaps_are_written_in():
    state = {"audit": {"funcaudit": {"commit": "d21192332d58f729", "generated_at": "2026-11-22T09:00:00Z",
                                     "paired": 9000, "categories": {"MISSING_CASE": {"functions": 354},
                                                                    "NO_BODY": {"functions": 268}}}}}
    files = {"total": 1401, "items": [{"file": "GameSource/<B>.cpp", "functions": 43, "weight": 186, "no_body": 2,
                                       "missing_case": 3, "missing_event": 1, "missing_callee": 137, "missing_assert": 43}]}
    top = [{"name": "ProcessGameEvents", "file": "GameSource/A.cpp", "ids": 134, "count": 1, "preview": "0, 3, 8"}]

    page = fill_page(template(), {"state": state, "gap_files": files, "gap_top": top}, NOW)

    assert '<span class="b5-ribbon b5-ribbon--gold" id="evidenceMeta" title="audited 2026-11-22 09:00:00 UTC">' \
           "b5-decomp d21192332d · 6h ago</span>" in page
    assert ('<button type="button" class="b5-filter" aria-pressed="true">all files</button><button type="button" '
            'class="b5-filter" aria-pressed="false"><i class="sw sw-crimson" aria-hidden="true"></i>no body'
            '<span class="">268</span></button>') in page
    assert "missing callees" not in page.split('id="evidenceChips"')[1].split("</div>")[0]  # no count, no filter
    assert '<div class="evidence-file-path">GameSource/&lt;B&gt;.cpp</div>' in page
    assert ('<span class="b5-ribbon" data-tone="danger">186 gaps</span><span class="b5-ribbon" data-tone="danger">'
            '2 no body</span><span class="b5-ribbon" data-tone="warning">3 switch gaps</span>') in page
    assert '<span class="b5-pagination__range" role="status">1–10 of 1,401 files</span>' in page
    assert '<ol id="evidenceTop" class="evidence-top" data-fold="5"><li><span class="top-n">134</span>' in page
    assert "GameSource/A.cpp — 0, 3, 8" in page


def test_the_pager_is_the_libraries():
    drawn = pager(1401, 10, "files")

    assert drawn.startswith('<span class="b5-pagination__range" role="status">1–10 of 1,401 files</span>')
    assert ('<button type="button" class="b5-page-button" data-b5-page="0" data-b5-page-key="previous" disabled>'
            "Previous</button>") in drawn
    assert ('data-b5-page="1" data-b5-page-key="number" aria-label="Page 1" aria-current="page">1</button>'
            '<button type="button" class="b5-page-button" data-b5-page="2" data-b5-page-key="number" aria-label="Page 2">'
            '2</button><span class="b5-pagination__gap" aria-hidden="true">…</span>') in drawn
    assert 'max="141" value="1"' in drawn
    assert pager(0, 10, "files").startswith('<span class="b5-pagination__range" role="status">No files</span>')


def test_the_repository_is_written_in():
    page = fill_page(template(), {"github": GITHUB}, NOW)

    assert '<a id="repoLink" href="https://github.com/BurnoutDecomp/b5-decomp" target="_blank" rel="noopener">' \
           "BurnoutDecomp/b5-decomp</a>" in page
    assert '<p id="repoDesc" class="gh-desc">Burnout Paradise decompilation effort</p>' in page
    assert '<span id="ghRate" class="gh-rate">API 39/60 (anon)</span>' in page
    assert '<div class="gh-stat">★ <strong>26</strong> stars</div>' in page
    assert '<div class="commit-msg"><a href="https://github.com/BurnoutDecomp/b5-decomp/commit/d211923" ' \
           'target="_blank" rel="noopener">ICE editor &lt;HUD&gt;</a></div>' in page
    assert '<img class="avatar" src="https://avatars.githubusercontent.com/u/1?v=4&amp;s=36" alt="Adriwin06" loading="lazy">' in page
    assert '<li><span class="sha">e6e283f</span><div class="body"><div>Earlier</div>' in page
    # folders first; the top level open, the next one closed and empty until app.js
    tree = page.split('id="fileTree"')[1]
    assert tree.index(">docs<") < tree.index(">src<") < tree.index(">README.md<")
    assert ('<div class="tree-node dir" style="padding-left: 22px;"><span class="twist">▶</span><span class="icon">📁'
            '</span><span class="name">Game</span></div><div class="tree-children collapsed"></div>') in tree
    assert 'href="https://github.com/BurnoutDecomp/b5-decomp/blob/dev/docs/GUIDE.md"' in tree
    assert '<span id="treeMeta" class="tree-meta">6 entries</span>' in page


def test_the_tree_sends_its_top_level_and_the_first_rows_under_it():
    entries = [{"path": "tests", "type": "tree"}] + [
        {"path": f"tests/case{n:03}.json", "type": "blob", "size": 1} for n in range(300)] + [
        {"path": "README.md", "type": "blob", "size": 1}]

    page = fill_page(template(), {"github": {**GITHUB, "tree": {"count": 302, "tree": entries}}}, NOW)

    tree = page.split('id="fileTree"')[1].split('id="treeMeta"')[0]
    assert tree.count('class="tree-node"') == page_service.TREE_ROWS + 1  # 40 under tests/, and README.md
    assert ">README.md<" in tree


def test_the_evolution_panel_is_written_in():
    history = [
        {"date": "2026-06-11", "ts": "2026-06-11T21:53:05+00:00", "tu_total": 5000, "funcs_total": 25000,
         "tu_done": 5, "funcs_done": 5, "tu_linked": None},
        {"date": "2026-11-20", "ts": "2026-11-20T15:43:29+00:00", "tu_total": 5000, "funcs_total": 25000,
         "tu_done": 4250, "funcs_done": 22500, "tu_linked": 3750},
        {"date": "2026-12-20", "ts": "2026-12-20T18:32:04+00:00", "tu_total": 5000,
         "funcs_total": 25000, "tu_done": 4750, "funcs_done": 23800, "tu_linked": 4000},
    ]

    page = fill_page(template(), {"history": history}, NOW)

    assert '<div class="metric-total" id="evolutionCount">163 days · 2026-06-11 → 2026-11-20</div>' in page
    assert ('<div class="evo-group"><span class="evo-group-name">Translation units</span><button type="button" '
            'data-key="tu_done" class="evo-chip on"><span class="sw" style="background: #6fcf57;"></span>done</button>'
            '<button type="button" data-key="tu_compiled" class="evo-chip">') in page
    # the page opens on Shares: each series over its own total, the totals themselves counts only
    assert 'done <span class="evo-legend-values">0.1% → 85.0%</span>' in page
    assert 'linked <span class="evo-legend-values">75.0% → 75.0%</span>' in page
    assert 'data-key="tu_total" class="evo-chip" disabled' in page
    assert '<button class="b5-filter" type="button" data-mode="share" data-b5-value="share" aria-pressed="true">' in page
    assert "No history yet" in fill_page(template(), {"history": []}, NOW)


def test_the_file_tree_sorts_as_the_browser_does():
    names = ["README.md", "cmake", ".gitignore", "CMakeLists.txt", "a10", "a2", "_x", "Docs", "docs"]

    assert sorted(names, key=collation_key) == [
        "_x", ".gitignore", "a10", "a2", "cmake", "CMakeLists.txt", "docs", "Docs", "README.md"]


def test_edits_change_contents_and_attributes_by_id():
    source = ('<div id="a" class="x"><div id="b">old</div><div>keep</div></div>'
              '<p id="c" hidden>t</p><svg><circle id="d" r="1"/></svg>')
    edits = Edits(source)
    edits.text("b", "<new>")
    edits.attr("a", "class", "y")
    edits.attr("a", "data-z", "1")
    edits.attr("c", "hidden", None)
    edits.attr("d", "r", "2")

    assert edits.render() == ('<div id="a" class="y" data-z="1"><div id="b">&lt;new&gt;</div><div>keep</div></div>'
                              '<p id="c">t</p><svg><circle id="d" r="2"/></svg>')


def test_edits_find_the_end_of_nested_elements_and_refuse_overlaps():
    source = '<div id="outer"><div>inner</div>tail</div><span>after</span>'
    edits = Edits(source)
    edits.text("outer", "x")
    assert edits.render() == '<div id="outer">x</div><span>after</span>'

    nested = Edits('<div id="a"><div id="b">b</div></div>')
    nested.text("a", "x")
    nested.text("b", "y")
    with pytest.raises(ValueError):
        nested.render()


def test_numbers_are_formatted_as_the_browser_formats_them():
    assert fixed(96.25) == "96.3"  # toFixed takes a half up
    assert fixed(0.04) == "0.0"
    assert fmt_compact(950) == "950"
    assert fmt_compact(1150) == "1.2k"
    assert fmt_compact(11168) == "11.2k"
    assert fmt_compact(2_000_000) == "2M"
    assert rel_time("2026-11-22T14:59:30+00:00", NOW) == "just now"
    assert rel_time("2026-11-22T12:00:00Z", NOW) == "3h ago"
    assert rel_time("2026-09-01T00:00:00Z", NOW) == "2026-09-01"


def test_reconstruction_is_the_headline_and_pc_is_archived():
    data = {"bytematch": BYTEMATCH, "state": {"totals": {"tus": 1, "done_tus": 1}}}
    page = fill_page(template(), data, NOW)
    assert 'id="byteValue">27.65%' in page
    assert 'id="functionValue">33.72%' in page
    assert 'id="compileValue">100.00%' in page
    assert 'id="licenseChipValue">27.65%' in page
    assert 'id="licenseRank">D-class license' in page
    assert 'id="step-artist">27.65% matched' in page
    assert page.count("27.65% of catalogued code bytes matched.") == 3
    assert 'id="phase-1" class="phase active" open' in page
    assert page.count('<details id="phase-') == 6
    assert page.count('class="route-stop"') == 6
    assert page.count('class="phase-emblem"') == 6
    assert 'id="paradise-recombined"' in page
    assert "Paradise Recombined" in page and "Diligent Engine is a candidate" in page
    ids = template_ids(page)
    for part in ("tuRing", "fnRing", "exeRing", "downloadSlot", "gaps", "evolution", "progress"):
        assert ids["legacy"].open_end < ids[part].start < ids["legacy"].close_start
    assert ids["overview"].start < ids["bytematch"].start < ids["roadmap"].start
    assert ids["roadmap"].start < ids["activity"].start < ids["archive"].start


@pytest.mark.parametrize(("matched", "rank", "gap", "remaining"), [
    (0, "L", "20.00%", "200,000 bytes to go"),
    (200_000, "D", "20.00%", "200,000 bytes to go"),
    (400_000, "C", "20.00%", "200,000 bytes to go"),
    (600_000, "B", "20.00%", "200,000 bytes to go"),
    (800_000, "A", "15.00%", "150,000 bytes to go"),
    (929_300, "A", "2.07%", "20,700 bytes to go"),
    (949_900, "A", "0.01%", "100 bytes to go"),
    (949_999, "A", "&lt;0.01%", "1 byte to go"),  # The headline already rounds to 95.00%.
    (950_000, "B5", "5.00%", "50,000 bytes to go"),
    (1_000_000, "Elite", "", ""),
])
def test_license_art_and_next_rank_follow_exact_byte_counts(matched, rank, gap, remaining):
    totals = BYTEMATCH["totals"]
    whole = dict(totals["all"], bytes=1_000_000, matched_bytes=matched)
    summary = dict(BYTEMATCH, totals=dict(totals, all=whole),
                   percent=dict(BYTEMATCH["percent"], image_bytes=matched / 10_000))
    page = fill_page(template(), {"bytematch": summary, "target": "v16-ps3"}, NOW)
    ids = template_ids(page)
    for element in ("licenseCard", "licenseChip"):
        node = ids[element]
        assert f'data-rank="{rank}"' in page[node.start:node.open_end]
    assert 'id="licenseHolder">Version 1.6 · PlayStation 3</span>' in page
    upgrade = ids["licenseUpgrade"]
    assert ("hidden" in page[upgrade.start:upgrade.open_end]) == (rank == "Elite")
    assert f'Next license upgrade in <strong id="licenseGap">{gap}</strong>' in page
    assert f'id="licenseRemaining">{remaining}</span>' in page
    assert ("Every catalogued code byte matches." in page) == (rank == "Elite")


def test_roadmap_has_one_checkpoint_target_per_milestone():
    from bp_work_server.project import MILESTONES, PHASES

    page = fill_page(template(), {"bytematch": BYTEMATCH}, NOW)
    ids = template_ids(page)
    legs = re.findall(r'<path id="(?:leg-\d+|routeReturn)" d="M([^"]+)"', page)
    assert len(legs) == len(MILESTONES) + 1
    for leg, following in zip(legs, legs[1:] + legs[:1]):
        assert leg.split()[-2:] == following.split()[:2]
    for phase, steps in enumerate(MILESTONES, 1):
        stop = ids[f"routeStop{phase}"]
        link = page[stop.start:stop.open_end]
        x, y = map(int, legs[phase - 1].split()[:2])
        assert f'--x:{x / 440:.3%};--y:{y / 620:.3%}' in link
        assert f'href="#phase-{phase}"' in link
        assert f'title="{page_service.esc(PHASES[phase - 1])}"' in link
        section = ids[f"phase-{phase}"]
        rows = page[section.open_end:section.close_start]
        assert re.findall(r'<li id="(checkpoint-\d+-\d+)"', rows) == [
            f"checkpoint-{phase}-{step}" for step in range(1, len(steps) + 1)
        ]
    assert 'class="route-finish" href="#paradise-recombined"' in page


def test_matching_page_does_not_request_pc_ledger(tmp_path, monkeypatch):
    client = make_client(tmp_path)

    async def no_pc(*_):
        pytest.fail("The matching page requested the old PC ledger")

    monkeypatch.setattr(page_service, "dashboard_state_for_page", no_pc)
    page = client.get("/").text
    assert "Archived PC work server" in page
    assert 'href="#work"' not in page.split('id="activity"')[1].split('id="archive"')[0]
    assert 'id="historyTarget">Artist Breaker · Xbox 360' in page
    assert 'href="/builds/v16-ps3#match-history"' in page
    assert '<span>Version 1.6 · PlayStation 3</span><small>Planned' in page
    assert 'id="historyTarget">Internal Breaker · Xbox 360' in client.get("/builds/internal").text
    assert 'id="matchPanel" hidden' in client.get("/builds/internal").text


@pytest.mark.parametrize(("key", "label"), [
    ("artist", "Artist Breaker · Xbox 360"),
    ("internal", "Internal Breaker · Xbox 360"),
    ("external", "External Breaker · Xbox 360"),
    ("v16-x360", "Version 1.6 · Xbox 360"),
    ("v16-ps3", "Version 1.6 · PlayStation 3"),
    ("tub-pc", "The Ultimate Box · PC"),
    ("v19", "Version 1.9 · Xbox 360 or PlayStation 3"),
    ("2006-11", "November 13, 2006 · Xbox 360"),
    ("2007-02-22", "February 22, 2007 · Xbox 360"),
    ("2007-08-31", "August 31, 2007 · PlayStation 3"),
])
def test_build_label_is_consistent_across_surfaces(key, label):
    page = fill_page(template(), {"target": key}, NOW)
    ids = template_ids(page)
    for menu in ("buildOptions", "historyBuildOptions", "phases"):
        node = ids[menu]
        assert label in page[node.open_end:node.close_start]
    for selected in ("matchingLabel", "historyTarget"):
        node = ids[selected]
        assert label == page[node.open_end:node.close_start]
    assert f"<title>BurnoutDecomp — {label}</title>" in page
    assert page.count(f'content="BurnoutDecomp — {label}"') == 2


def test_build_icons_distinguish_progress_from_menu_selection():
    from bp_work_server.project import BuildProgress

    data = {"target": "internal", "bytematch": {"available": False},
            "targets": {"artist": BuildProgress.from_summary(BYTEMATCH),
                        "external": BuildProgress(percent=100, complete=True)}}
    page = fill_page(template(), data, NOW)
    ids = template_ids(page)
    for section in ("buildOptions", "historyBuildOptions", "phases"):
        node = ids[section]
        content = page[node.open_end:node.close_start]
        for key, label in (("internal", "Planned"), ("artist", "Active"), ("external", "Complete")):
            assert f'data-build="{key}" role="img" aria-label="{label}"' in content
            assert f'href="#build-{label.lower()}"' in content
    assert page.count('data-match="artist">27.65%') == 2
    assert 'href="/builds/internal" aria-current="page"' in page


@pytest.mark.parametrize(("size", "matched", "expected"), [
    (100000, 99999, "Active"),
    (100000, 100000, "Complete"),
    (0, 0, "Active"),
])
def test_build_completion_uses_exact_counts(size, matched, expected):
    from bp_work_server.project import BuildProgress

    summary = {"available": True, "percent": {"image_bytes": 100 if size else 0},
               "totals": {"all": {"bytes": size, "matched_bytes": matched}}}
    icon = BuildProgress.from_summary(summary).icon("internal")
    assert f'aria-label="{expected}"' in icon


def test_history_starts_with_whole_executable_values():
    summary = {**BYTEMATCH, "history": [
        {"imported_at": "2026-11-20T12:00:00Z", "matched_bytes": 100, "image_bytes": 400},
        {"imported_at": "2026-11-21T12:00:00Z", "matched_bytes": 200, "image_bytes": 400},
    ]}
    page = fill_page(template(), {"bytematch": summary}, NOW)
    assert "25.00% → 50.00% matched bytes · 2 recent runs" in page
