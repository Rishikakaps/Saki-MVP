"""Rank discovery records locally. Titles and abstracts never become automatic scientific warnings."""

import json
import math
import re
from urllib.parse import quote
from urllib.request import urlopen
from .domain import ASSETS

WEIGHTS = json.loads((ASSETS / "weights.json").read_text(encoding="utf-8"))


def vector(text):
    words = re.findall("[a-z]+", text.lower())
    scores = [sum(topic.get(w, 0) for w in words) for topic in WEIGHTS.values()]
    values = [math.exp(s - max(scores)) for s in scores]
    return [s / sum(values) for s in values]


def search(fmt, topic, api=None):
    records = []
    status = ""
    if api:
        try:
            for source in api.request("literature/" + fmt)["sources"]:
                if source["refreshed"]:
                    status += (
                        source["provider"]
                        + " "
                        + str(source["refreshed"])[:16]
                        + (" (last refresh failed)" if source["failed"] else "")
                        + "  "
                    )
                    records.extend(
                        {**r, "provider": source["provider"]} for r in source["records"]
                    )
        except (OSError, RuntimeError):
            pass
    if not records:
        query = quote(f'"ELISA" AND "{fmt}" AND (immunoassay OR validation)')
        with urlopen(
            "https://www.ebi.ac.uk/europepmc/webservices/rest/search?format=json&pageSize=12&resultType=core&query="
            + query,
            timeout=9,
        ) as reply:
            articles = json.load(reply)["resultList"]["result"]
        records = [
            {
                "title": r["title"],
                "abstract": r.get("abstractText", ""),
                "url": "https://europepmc.org/article/"
                + quote(r["source"], safe="")
                + "/"
                + quote(r["id"], safe=""),
                "access": (
                    "Open access"
                    if r.get("isOpenAccess") == "Y"
                    else "Check publisher access"
                ),
                "provider": "Europe PMC",
            }
            for r in articles
        ]
        status = "Europe PMC"
    return status, rank(records, topic)


def rank(records, topic):
    q = vector(topic)

    def score(r):
        return sum(
            a * b for a, b in zip(q, vector(r["title"] + " " + r.get("abstract", "")))
        )

    return sorted(records, key=score, reverse=True)
