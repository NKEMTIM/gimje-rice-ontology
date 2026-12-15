"""
Automated tests for /explore, local vendored Chart.js, daily on-demand API,
units display, provenance footer, and /favicon.ico.

Run with:
    python tests/test_explore.py
or:
    pytest tests/test_explore.py -v
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import app as web_app

NAV_LINKS = [
    'href="/"',
    'href="/explore"',
    'href="/inferred"',
    'href="/sparql"',
    'href="/downloads"',
    'href="/quality"',
]

REQUIRED_UNITS = [
    "°C",
    "mm per day",
    "g CH4 m^-2 day^-1",
    "kg CH4 ha^-1 season^-1",
    "g m^-2",
]


def _assert_explore_common(resp, url: str) -> None:
    assert resp.status_code == 200, f"{url}: expected 200, got {resp.status_code}"
    html = resp.text
    assert len(html) >= 5000, f"{url}: response too short ({len(html)} chars < 5000)"
    assert '<nav class="nav">' in html, f"{url}: missing nav bar"
    for link in NAV_LINKS:
        assert link in html, f"{url}: missing nav link {link}"
    # Local vendored Chart.js (no external CDN)
    assert "/static/chart.umd.min.js" in html, f"{url}: missing local Chart.js script"
    assert "cdn.jsdelivr.net" not in html, f"{url}: unexpected external CDN reference"
    # On-demand daily fetch (no inline embedded daily weather/flux arrays)
    assert "INITIAL_DAILY" not in html, f"{url}: daily data must not be embedded inline"
    assert "/api/plot/" in html, f"{url}: missing on-demand /api/plot/<id>/daily fetch"
    # Units shown on charts & tables
    for unit in REQUIRED_UNITS:
        assert unit in html, f"{url}: missing unit label {unit!r}"
    # Provenance footer
    assert "10.5281/zenodo.17111992" in html, f"{url}: missing DOI in provenance footer"
    assert "CC BY 4.0" in html, f"{url}: missing CC BY 4.0 in provenance footer"
    assert "Hyoung Seok Lee" in html, f"{url}: missing creator in provenance footer"


def _wait_until_ready(client: TestClient, timeout_s: float = 60.0) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        resp = client.get("/health")
        assert resp.status_code == 200, f"/health returned {resp.status_code}: {resp.text}"
        if resp.json().get("status") == "ok":
            return
        time.sleep(0.2)
    raise TimeoutError("Timed out waiting for /health status == 'ok'")


def test_explore_unfiltered() -> None:
    with TestClient(web_app.app) as client:
        _wait_until_ready(client)
        resp = client.get("/explore")
        _assert_explore_common(resp, "/explore")
        assert "Showing <strong>60</strong> of 60 plots" in resp.text
        print(f"[PASS] GET /explore -> {resp.status_code}, len={len(resp.text)} chars, nav & units OK")
        print(f"       first 300 chars: {resp.text[:300]!r}")


def test_explore_filtered_2024_md21() -> None:
    url = "/explore?year=2024&water_management=md_21days"
    with TestClient(web_app.app) as client:
        _wait_until_ready(client)
        resp = client.get(url)
        _assert_explore_common(resp, url)
        assert "Showing <strong>3</strong> of 60 plots" in resp.text
        for fid in ("GJ2024010121", "GJ2024010122", "GJ2024010123"):
            assert fid in resp.text, f"Expected plot {fid} in filtered page"
        assert "GJ2022010111" not in resp.text, "Unexpected 2022 plot in 2024 filtered page"
        print(f"[PASS] GET {url} -> {resp.status_code}, len={len(resp.text)} chars, 3 plots & nav OK")
        print(f"       first 300 chars: {resp.text[:300]!r}")


def test_daily_api_and_static_assets() -> None:
    with TestClient(web_app.app) as client:
        _wait_until_ready(client)
        r_daily = client.get("/api/plot/GJ2024010121/daily")
        assert r_daily.status_code == 200
        payload = r_daily.json()
        assert len(payload["days"]) == 142
        assert payload["plot"]["field_id"] == "GJ2024010121"
        print(f"[PASS] GET /api/plot/GJ2024010121/daily -> 200, {len(payload['days'])} daily rows OK")

        r_js = client.get("/static/chart.umd.min.js")
        assert r_js.status_code == 200 and len(r_js.content) > 100_000
        print(f"[PASS] GET /static/chart.umd.min.js -> 200, {len(r_js.content):,} bytes (local vendored)")

        r_fav = client.get("/favicon.ico")
        assert r_fav.status_code == 200 and len(r_fav.content) > 0
        print(f"[PASS] GET /favicon.ico -> 200, {len(r_fav.content)} bytes ({r_fav.headers['content-type']})")


def main() -> None:
    test_explore_unfiltered()
    test_explore_filtered_2024_md21()
    test_daily_api_and_static_assets()
    print("\nALL /explore TESTS PASSED!")


if __name__ == "__main__":
    main()
