"""Transactional local drafts and revision tracking. Network credentials never enter SQLite."""

from contextlib import contextmanager
from copy import deepcopy
import json
import re
import sqlite3

from .domain import (
    changes,
    empty,
    commit,
    initial,
    issues,
    new_node,
    now,
    required,
    uid,
)


class Workspace:
    def __init__(self, file):
        self.db = sqlite3.connect(file, timeout=5)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS drafts (key TEXT PRIMARY KEY, generation INTEGER, document TEXT)"
        )
        self.key = "device"
        self.actor = "Device tester"
        self.open("device")

    def open(self, key, remote=None):
        row = self.db.execute(
            "SELECT generation, document FROM drafts WHERE key=?", [key]
        ).fetchone()
        self.key = key
        if row:
            self.generation, self.record = row[0], json.loads(row[1])
        else:
            self.generation = 0
            self.record = {
                "state": deepcopy(remote["state"]) if remote else initial(),
                "revision": remote["revision"] if remote else 0,
                "owner": remote["owner"] if remote else "",
                "dirty": False,
                "branch": "main",
            }
            self.write()
        return self

    @property
    def state(self):
        return self.record["state"]

    @property
    def branch(self):
        return self.record["branch"]

    @property
    def draft(self):
        return self.state["branches"][self.branch]["draft"]

    def write(self):
        # Local generation protects edits if a user happens to open two application windows.
        payload = json.dumps(self.record, ensure_ascii=False)
        with self.db:
            if not self.generation:
                self.db.execute(
                    "INSERT INTO drafts VALUES (?,1,?)", (self.key, payload)
                )
            else:
                cur = self.db.execute(
                    "UPDATE drafts SET generation=generation+1,document=? WHERE key=? AND generation=?",
                    (payload, self.key, self.generation),
                )
                if cur.rowcount != 1:
                    raise ValueError(
                        "Another window has edited this workspace. Reopen it to load the latest draft."
                    )
        self.generation += 1

    def switch(self, name):
        if name not in self.state["branches"]:
            raise ValueError("Unknown branch")
        self.record["branch"] = name
        self.write()

    def editable(self):
        if self.key != "device" and self.actor != self.record["owner"]:
            if (
                self.branch == "main"
                or self.state["branches"][self.branch].get("author") != self.actor
            ):
                raise ValueError(
                    "Create your own branch before editing this shared plan."
                )

    @contextmanager
    def edit(self, reason, *, workspace=False):
        """A change, its rationale and resulting issue transitions reach disk together."""
        if not reason.strip():
            raise ValueError("Enter a reason for this change.")
        if not workspace:
            self.editable()
        previous = deepcopy(self.record)
        try:
            yield
            if self.record == previous:
                return
            # Compare the destination branch with its prior version, including for owner adoption.
            # For a fresh branch, its source draft is the natural issue baseline.
            prior = previous["state"]
            old_plan = prior["branches"].get(
                self.branch, prior["branches"][previous["branch"]]
            )["draft"]
            diffs = changes(prior["branches"], self.state["branches"], "/branches")
            diffs.extend(
                changes(prior.get("template"), self.state.get("template"), "/template")
            )
            before = {i[:3] for i in issues(old_plan)}
            after = {i[:3] for i in issues(self.draft)}
            self.state.setdefault("audit", []).append(
                {
                    "id": uid(),
                    "at": now(),
                    "actor": self.actor,
                    "branch": self.branch,
                    "reason": reason.strip(),
                    "intent": None,
                    "changes": diffs,
                    "opened": [" · ".join(i) for i in sorted(after - before)],
                    "resolved": [" · ".join(i) for i in sorted(before - after)],
                }
            )
            self.record["dirty"] = True
            self.write()
        except Exception:
            self.record = previous
            raise

    def fork(self, name, *, fresh=False):
        if (
            not re.fullmatch(r"[\w -]{1,45}", name)
            or name in self.state["branches"]
            or name in {"constructor", "__proto__", "prototype"}
        ):
            raise ValueError(
                "Use a new name of up to 45 letters, numbers, spaces or hyphens."
            )
        with self.edit(
            ("Created method " if fresh else "Created branch ") + name, workspace=True
        ):
            source = self.state["branches"][self.branch]
            self.state["branches"][name] = {
                **deepcopy(source),
                "author": self.actor,
                "base": source["head"],
                "approved": None,
            }
            self.record["branch"] = name
            if fresh:
                plan = empty(source["draft"]["format"])
                plan["title"] = name
                template = self.state.get("template")
                if template:
                    plan.update(
                        wells=deepcopy(template["wells"]),
                        plateImage=template.get("image", ""),
                    )
                self.state["branches"][name]["draft"] = plan
                commit(self.state, name, "Created empty method board")

    def adopt(self, source, replace):
        if source == "main" or (
            self.key != "device" and self.actor != self.record["owner"]
        ):
            raise ValueError("Only the workspace owner can review a variant.")
        with self.edit(
            ("Adopted " if replace else "Approved ") + source, workspace=True
        ):
            variant = self.state["branches"][source]
            if replace:
                self.record["branch"] = "main"
                self.state["branches"]["main"]["draft"] = deepcopy(variant["draft"])
                commit(self.state, "main", "Adopted " + source + " after owner review")
            variant["approved"] = variant["head"]

    def fill(self):
        with self.edit("Added missing blocks for " + self.draft["format"]):
            for kind in [*required(self.draft["format"]), "storage"]:
                if not any(n["kind"] == kind for n in self.draft["nodes"]):
                    self.draft["nodes"].append(new_node(kind, len(self.draft["nodes"])))

    def apply_remote(self, remote):
        self.record.update(
            state=deepcopy(remote["state"]),
            revision=remote["revision"],
            owner=remote["owner"],
            dirty=False,
        )
        if self.branch not in self.state["branches"]:
            self.record["branch"] = "main"
        self.write()
