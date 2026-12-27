"""The page shows text written by agents, so it must never treat it as HTML."""

import re

from scripts.start import REPO

SCRIPT = (REPO / "web" / "app.js").read_text("utf-8")


def test_page_is_served_with_its_files(http_without_agents):
    page = http_without_agents.get("/")
    assert page.status_code == 200
    for name in re.findall(r'(?:src|href)="([^"]+)"', page.text):
        assert http_without_agents.get(f"/{name}").status_code == 200


def test_page_never_builds_html_from_text():
    risky = r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\("
    assert re.findall(risky, SCRIPT) == []


def test_page_never_stores_the_operator_key():
    assert re.findall(r"localStorage|sessionStorage|document\.cookie", SCRIPT) == []


def test_page_loads_nothing_from_other_sites():
    for path in (REPO / "web").iterdir():
        assert "http://" not in path.read_text("utf-8")
        assert "https://" not in path.read_text("utf-8")
