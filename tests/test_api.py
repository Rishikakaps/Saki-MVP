import io
import os
import unittest
import uuid

from fastapi.testclient import TestClient
from openpyxl import Workbook
from server.main import app, db, hashkey
from server.reader import read_document


class WorkspaceTest(unittest.TestCase):
    def test_shared_workspace(self):
        with TestClient(app) as client:

            def login(email):
                token = uuid.uuid4().hex
                with db() as conn:
                    conn.execute(
                        "INSERT INTO session_token VALUES(%s,%s,now()+interval '1 hour')",
                        [hashkey(token), email],
                    )
                return {"Authorization": "Bearer " + token}

            owner = "owner@example.test"
            collaborator = "student@example.test"
            headers = login(owner)
            other = login(collaborator)
            stranger = login("outside@example.test")
            state = {
                "active": "main",
                "branches": {"main": {"draft": {"title": "A"}, "head": "a"}},
                "commits": {"a": {"message": "start"}},
            }
            r = client.post("/api/spaces", headers=headers, json={"state": state})
            self.assertEqual(r.status_code, 200, r.text)
            url = "/api/spaces/" + r.json()["id"]
            self.assertEqual(client.get(url, headers=stranger).status_code, 404)
            self.assertEqual(
                client.post(
                    url + "/members", headers=headers, json={"email": collaborator}
                ).status_code,
                200,
            )
            state["branches"]["main"]["draft"]["title"] = "B"
            self.assertEqual(
                client.put(
                    url, headers=other, json={"state": state, "revision": 1}
                ).status_code,
                403,
            )
            self.assertEqual(
                client.put(
                    url, headers=headers, json={"state": state, "revision": 1}
                ).status_code,
                200,
            )
            self.assertEqual(
                client.put(
                    url, headers=headers, json={"state": state, "revision": 1}
                ).status_code,
                409,
            )
            self.assertEqual(
                client.get(url, headers=other).json()["state"]["branches"]["main"][
                    "draft"
                ]["title"],
                "B",
            )
            self.assertEqual(
                client.get(url + "/audit", headers=headers).json()[-1]["actor"], owner
            )
            state["commits"]["a"]["message"] = "changed"
            self.assertEqual(
                client.put(
                    url, headers=headers, json={"state": state, "revision": 2}
                ).status_code,
                409,
            )

    def test_spreadsheet_and_text(self):
        wb = Workbook()
        ws = wb.active
        ws.append(["Well", "Assignment"])
        ws.append(["A1", "Blank"])
        stream = io.BytesIO()
        wb.save(stream)
        self.assertEqual(
            read_document("map.xlsx", stream.getvalue())[0]["rows"][1], ["A1", "Blank"]
        )
        self.assertEqual(
            read_document("a.csv", b"Well,Assignment\nA1,Blank")[0]["rows"][1],
            ["A1", "Blank"],
        )


if __name__ == "__main__":
    unittest.main()
