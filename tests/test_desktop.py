"""Exercise native workspace behavior without a display or a live research index."""

import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from desktop.domain import commit, connections_valid, issues
from desktop.evidence import rank
from desktop.imports import preview
from desktop.workspace import Workspace


class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "w.sqlite3"
        self.w = Workspace(self.path)
        self.addCleanup(self.w.db.close)

    def test_edit_audit_branches_and_restore(self):
        w = self.w
        initial = deepcopy(w.draft)
        w.fill()
        self.assertTrue(w.state["audit"][-1]["resolved"])
        old = commit(w.state, "main", "Initial plan")
        w.write()
        w.fork("variant")
        with w.edit("Test different plan name"):
            w.draft["title"] = "Pilot variant"
        self.assertEqual(
            w.state["branches"]["main"]["draft"]["title"], initial["title"]
        )
        w.adopt("variant", True)
        self.assertTrue(
            any(
                change["field"] == "/branches/main/draft/title"
                for change in w.state["audit"][-1]["changes"]
            )
        )
        self.assertEqual(w.branch, "main")
        self.assertEqual(w.draft["title"], "Pilot variant")
        self.assertEqual(w.state["commits"][old]["plan"]["title"], initial["title"])
        again = Workspace(self.path)
        self.addCleanup(again.db.close)
        self.assertEqual(again.draft, w.draft)

    def test_branch_permission_and_dependency(self):
        w = self.w
        w.open(
            "remote",
            {"revision": 1, "owner": "owner@example.test", "state": deepcopy(w.state)},
        )
        w.actor = "person@example.test"
        with self.assertRaises(ValueError):
            w.fill()
        w.fork("my branch")
        w.fill()
        self.assertFalse(connections_valid([["a", "b"], ["b", "a"]]))
        self.assertTrue(connections_valid([["a", "b"]]))

    def test_new_method_uses_saved_plate(self):
        self.w.state["template"] = {"wells": {"B2": "Reference"}, "image": ""}
        self.w.fork("Study two", fresh=True)
        self.assertEqual(self.w.draft["wells"], {"B2": "Reference"})
        self.assertEqual(self.w.draft["nodes"], [])
        self.assertEqual(self.w.state["branches"]["main"]["draft"]["wells"], {})

    def test_stale_local_window(self):
        other = Workspace(self.path)
        self.addCleanup(other.db.close)
        self.w.fill()
        with self.assertRaises(ValueError):
            other.fill()
        self.assertEqual(other.draft["nodes"], [])

    def test_import_and_model(self):
        file = Path(self.tmp.name) / "plan.csv"
        file.write_text("well,assignment\nA1,Reference\nA1,Second", encoding="utf-8")
        with self.assertRaises(ValueError):
            preview(file, "Plate map")
        file.write_text("Variable,Value,Unit\nc1,2,mg/mL", encoding="utf-8")
        self.assertEqual(
            preview(file, "Calculation sheet")["calc"], {"c1": "2", "c1u": "mg/mL"}
        )
        result = rank(
            [
                {"title": "binding antibody specificity"},
                {"title": "temperature storage heat"},
            ],
            "storage temperature",
        )
        self.assertEqual(result[0]["title"], "temperature storage heat")

    def test_format_issues(self):
        for fmt in ["Direct", "Indirect", "Sandwich", "Competitive"]:
            self.w.draft["format"] = fmt
            self.w.fill()
            self.assertFalse(any(i[3] == "Missing" for i in issues(self.w.draft)))
