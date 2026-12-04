import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from server.main import app, db
from server import literature


class LiteratureTest(unittest.TestCase):
    def test_refresh_and_retention(self):
        records = [
            {
                "title": "Reference record",
                "url": "https://doi.org/example",
                "abstract": "",
                "access": "Check publisher access",
            }
        ]
        with TestClient(app) as client, db() as conn:
            conn.execute("DELETE FROM literature_snapshot WHERE format='Direct'")
            with patch.object(literature, "search", return_value=records) as search:
                literature.refresh(conn, "Direct", "Crossref")
                literature.refresh(conn, "Direct", "Crossref")
                search.assert_called_once()
            conn.execute(
                "UPDATE literature_snapshot SET checked=now()-interval '1 day' WHERE format='Direct'"
            )
            with patch.object(literature, "search", side_effect=OSError("unavailable")):
                literature.refresh(conn, "Direct", "Crossref")
            conn.commit()
            data = client.get("/api/literature/Direct").json()["sources"][0]
            self.assertEqual(data["records"], records)
            self.assertTrue(data["failed"])
            self.assertIsNotNone(data["refreshed"])
            self.assertEqual(client.get("/api/literature/Unknown").status_code, 404)
