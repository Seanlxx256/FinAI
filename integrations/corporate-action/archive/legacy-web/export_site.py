"""Export a shareable, read-only snapshot of the official CA research dashboard."""

import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from flask import url_for

from app import create_app, load_json
from fetch import ROOT


OUTPUT = ROOT / "public_site" / "dist"


def public_url_for(endpoint, **options):
    original = url_for(endpoint, **options)
    if endpoint not in {"events", "review_queue", "coverage", "runs", "detail", "filings"}:
        return original
    parts = urlsplit(original)
    return urlunsplit(parts._replace(path=parts.path.rstrip("/") + "/"))


def export(output=OUTPUT):
    records = load_json(ROOT / "runs/stage3/events.json")
    event_ids = sorted({row["event_id"] for row in records})
    pages = ["/", "/events", "/coverage", "/reviews", "/runs", "/filings", "/export/events.csv"]
    pages.extend(f"/events/{event_id}" for event_id in event_ids)

    with tempfile.TemporaryDirectory(dir=ROOT) as scratch:
        app = create_app(reviews=Path(scratch) / "empty.sqlite3")
        app.config.update(PUBLIC_EXPORT=True, TESTING=True)
        app.jinja_env.globals["url_for"] = public_url_for
        with app.test_client() as client:
            for page in pages:
                response = client.get(page)
                if response.status_code != 200:
                    raise RuntimeError(f"Export failed for {page}: HTTP {response.status_code}")
                relative = page.lstrip("/")
                target = output / relative if page.endswith(".csv") else output / relative / "index.html"
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(response.data)
    destination = output / "static"
    destination.mkdir(exist_ok=True)
    for name in ("dashboard.css", "published.js"):
        shutil.copyfile(ROOT / "static" / name, destination / name)
    (output / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="ascii")
    (output / "404.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>Page not found</title>'
        '<link rel="stylesheet" href="/static/dashboard.css"><main class="content"><h1>Page not found</h1>'
        '<p><a href="/">Open the CA Evidence dashboard</a></p></main></html>', encoding="utf-8",
    )
    print(f"Exported {len(event_ids)} evidence pages and {len(pages) - len(event_ids)} dashboard views.")
    return output


if __name__ == "__main__":
    export()

