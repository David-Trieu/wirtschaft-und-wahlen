"""Klick-Tests im echten Browser: Jede Bedienung des Dashboards muss funktionieren."""
import functools, http.server, os, shutil, threading
import pytest
from playwright.sync_api import sync_playwright, expect

DOCS = os.path.join(os.path.dirname(__file__), "..", "docs")


@pytest.fixture(scope="session")
def url():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=DOCS)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/"
    srv.shutdown()


@pytest.fixture()
def page(url):
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
        pg = b.new_page(viewport={"width": 1280, "height": 900})
        fehler = []
        pg.on("pageerror", lambda e: fehler.append(str(e)))
        pg.on("console", lambda m: m.type == "error" and fehler.append(m.text))
        pg.goto(url)
        expect(pg.locator("#kpis .kpi").first).to_be_visible()
        yield pg
        assert not fehler, f"JavaScript-Fehler: {fehler}"
        b.close()


def test_kennzahlen_und_tabellen_gefuellt(page):
    expect(page.locator("#kpis .kpi")).to_have_count(4)
    assert page.locator("#tKorr tr").count() >= 6
    assert page.locator("#tModell tr").count() >= 6
    expect(page.locator("#noteModell")).to_contain_text("Parteien")


def test_kennzahl_rechts_wechseln(page):
    for wert in ["MSCI World", "arbeitslosenquote", "inflation", "DAX"]:
        page.select_option("#selF", wert)
        label = page.evaluate("Chart.getChart('cVerlauf').data.datasets.at(-1).label")
        assert label == {"arbeitslosenquote": "Arbeitslosenquote", "inflation": "Inflation"}.get(wert, wert)


def test_korrelation_umschalten(page):
    vorher = page.locator("#tKorr").inner_text()
    page.click("#bVer")
    expect(page.locator("#bVer")).to_have_class("on")
    expect(page.locator("#noteKorr")).to_contain_text("Veränderungen")
    assert page.locator("#tKorr").inner_text() != vorher
    page.click("#bNiveau")
    expect(page.locator("#bNiveau")).to_have_class("on")


def test_zeitversatz_reagiert(page):
    daten = lambda: page.evaluate("Chart.getChart('cZeit').data.datasets[0].data.join()")
    vorher = daten()
    page.select_option("#selZP", "AfD")
    page.select_option("#selZF", "inflation")
    assert daten() != vorher


def test_legende_blendet_partei_aus(page):
    page.locator("#cVerlauf").scroll_into_view_if_needed()
    box = page.locator("#cVerlauf").bounding_box()
    hit = page.evaluate("(()=>{const h=Chart.getChart('cVerlauf').legend.legendHitBoxes[0];return [h.left+h.width/2,h.top+h.height/2]})()")
    page.wait_for_timeout(400)
    page.mouse.click(box["x"] + hit[0], box["y"] + hit[1])
    page.wait_for_timeout(400)
    sichtbar = page.evaluate("Chart.getChart('cVerlauf').isDatasetVisible(0)")
    assert sichtbar is False
