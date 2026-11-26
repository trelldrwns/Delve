"""Screenshots of the running app for the submission report (needs `make up` and a seeded demo).

Run from the repo root, then rebuild:
    uv run --no-project --with playwright python submission/tools/shots.py
"""

from pathlib import Path

from playwright.sync_api import sync_playwright

proj = Path(__file__).resolve().parents[2]
out = proj / "submission" / "img"
out.mkdir(parents=True, exist_ok=True)
env = dict(
    line.split("=", 1) for line in (proj / ".env").read_text().splitlines() if "=" in line and not line.startswith("#")
)
pw = env["SEED_PASSWORD"].strip().strip('"')
BASE = "http://localhost:8080"


def ctx(browser, email, **kw):
    c = browser.new_context(base_url=BASE, color_scheme="light", **kw)
    r = c.request.post("/api/auth/login", data={"email": email, "password": pw})
    assert r.ok, r.status
    return c


with sync_playwright() as p:
    b = p.chromium.launch()
    phone = ctx(b, "student@delve.example.org", viewport={"width": 390, "height": 844}, device_scale_factor=2,
                is_mobile=True, has_touch=True)
    pg = phone.new_page()
    pg.goto("/?demo=1"); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(1200)
    pg.screenshot(path=out / "app_home.png")
    pg.get_by_label("Search", exact=True).first.click(); pg.wait_for_timeout(500)
    pg.get_by_label("Search Delve").last.fill("graph neural networks")
    pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(4000)
    pg.screenshot(path=out / "app_search.png")
    pg.goto("/library"); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(1200)
    pg.screenshot(path=out / "app_library.png")
    pg.goto("/commons"); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(1200)
    pg.screenshot(path=out / "app_commons.png")

    desk = ctx(b, "admin@delve.example.org", viewport={"width": 1440, "height": 900})
    pg = desk.new_page()
    for name, path in [("admin_overview", "/admin"), ("admin_collab", "/admin/collaboration"),
                       ("admin_trends", "/admin/trends"), ("admin_moderation", "/admin/moderation"),
                       ("admin_topics", "/admin/topics")]:
        pg.goto(path); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(1800)
        pg.screenshot(path=out / f"{name}.png")
    b.close()
print("ok", sorted(x.name for x in out.iterdir()))
