"""Refresh a shared, format-level literature index without sending workspace contents."""

import json
import logging
import os
import time
from datetime import datetime, timezone
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

import psycopg
from psycopg.types.json import Jsonb

FORMATS = ("Direct", "Indirect", "Sandwich", "Competitive")
INTERVAL = 1800
SCHEMA = """CREATE TABLE IF NOT EXISTS literature_snapshot (
    format text, provider text, checked timestamptz, refreshed timestamptz,
    records jsonb NOT NULL DEFAULT '[]', failed boolean NOT NULL,
    PRIMARY KEY(format, provider))"""


def get_json(base, params):
    req = Request(
        base + "?" + urlencode(params),
        headers={"User-Agent": "SAKI/0.1 (https://github.com/Rishikakaps/Saki-MVP)"},
    )
    with urlopen(req, timeout=12) as response:
        body = response.read(2_000_001)
    if len(body) > 2_000_000:
        raise ValueError("Literature response exceeds size limit")
    return json.loads(body)


def search(provider, fmt):
    if provider == "Europe PMC":
        data = get_json(
            "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
            {
                "format": "json",
                "pageSize": 12,
                "resultType": "core",
                "query": f'"ELISA" AND "{fmt}" AND (immunoassay OR validation)',
            },
        )
        return [
            {
                "title": x["title"],
                "abstract": x.get("abstractText", "")[:6000],
                "url": "https://europepmc.org/article/"
                + quote(x["source"], safe="")
                + "/"
                + quote(x["id"], safe=""),
                "access": (
                    "Open access"
                    if x.get("isOpenAccess") == "Y"
                    else "Check publisher access"
                ),
            }
            for x in data["resultList"]["result"]
            if x.get("title") and x.get("source") and x.get("id")
        ]
    data = get_json(
        "https://api.crossref.org/works",
        {
            "query.bibliographic": fmt + " ELISA immunoassay methods",
            "filter": "type:book-chapter",
            "select": "title,DOI",
            "rows": 4,
        },
    )
    return [
        {
            "title": x["title"][0],
            "abstract": "",
            "url": "https://doi.org/" + quote(x["DOI"], safe="/"),
            "access": "Book chapter · check publisher access",
        }
        for x in data["message"]["items"]
        if x.get("DOI") and x.get("title")
    ]


def refresh(conn, fmt, provider):
    # Skip fresh records across restarts. A failed request retains the last usable snapshot.
    current = conn.execute(
        "SELECT checked > now() - %s * interval '1 second' FROM literature_snapshot WHERE format=%s AND provider=%s",
        [INTERVAL, fmt, provider],
    ).fetchone()
    if current and current[0]:
        return
    try:
        records = search(provider, fmt)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        logging.warning("%s refresh failed for %s: %s", provider, fmt, exc)
        conn.execute(
            """INSERT INTO literature_snapshot(format,provider,checked,failed) VALUES (%s,%s,now(),true)
                     ON CONFLICT(format,provider) DO UPDATE SET checked=now(), failed=true""",
            [fmt, provider],
        )
        return
    now = datetime.now(timezone.utc)
    conn.execute(
        """INSERT INTO literature_snapshot VALUES (%s,%s,%s,%s,%s,false)
                 ON CONFLICT(format,provider) DO UPDATE SET checked=excluded.checked,
                 refreshed=excluded.refreshed, records=excluded.records, failed=false""",
        [fmt, provider, now, now, Jsonb(records)],
    )


def run():
    while True:
        try:
            with psycopg.connect(
                os.environ["DATABASE_URL"], autocommit=True, connect_timeout=5
            ) as conn:
                if conn.execute("SELECT pg_try_advisory_lock(73540031)").fetchone()[0]:
                    for fmt in FORMATS:
                        for provider in ("Europe PMC", "Crossref"):
                            refresh(conn, fmt, provider)
                            time.sleep(1)
        except psycopg.Error:
            logging.exception("Literature database unavailable")
        time.sleep(60)


if __name__ == "__main__":
    run()
