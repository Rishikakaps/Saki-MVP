"""Pure ELISA planning rules and schema shared with the existing SAKI workspace API."""

from copy import deepcopy
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import subprocess
from uuid import uuid4

ASSETS = Path(__file__).resolve().parent / "assets"
SCHEMA = json.loads((ASSETS / "assay.json").read_text(encoding="utf-8"))
BLOCKS, FORMATS = SCHEMA["blocks"], SCHEMA["formats"]
WELLS = [f"{row}{col}" for row in "ABCDEFGH" for col in range(1, 13)]


def uid():
    return str(uuid4())


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def required(fmt):
    return ["sample", *FORMATS[fmt], "block", "wash", "timing", "readout", "controls"]


def empty(fmt="Sandwich"):
    return dict(
        title="Untitled ELISA",
        format=fmt,
        nodes=[],
        edges=[],
        wells={},
        plateImage="",
        calc={},
        files=[],
        observed={},
        exceptions={},
    )


def new_node(kind, i, x=None, y=None):
    return dict(
        id=uid(),
        kind=kind,
        fields={},
        x=24 + (i % 3) * 210 if x is None else x,
        y=25 + (i // 3) * 90 if y is None else y,
    )


def initial():
    plan, cid = empty(), uid()
    return {
        "schema": 1,
        "active": "main",
        "template": None,
        "audit": [],
        "commits": {
            cid: {
                "id": cid,
                "at": now(),
                "message": "Workspace created",
                "plan": deepcopy(plan),
                "parent": None,
            }
        },
        "branches": {
            "main": {"head": cid, "draft": plan, "base": None, "working": None}
        },
    }


def issues(p):
    """Find documented contradictions and incomplete inputs. IDs drive jump-to-field and audit."""
    out = []

    def flag(key, field, message, severity="Review"):
        out.append((key, field, message, severity))

    kinds = {n["kind"] for n in p["nodes"]}
    for k in required(p["format"]):
        if k not in kinds and not p.get("exceptions", {}).get(k):
            flag(k, "", "Add or account for " + BLOCKS[k][0].lower(), "Missing")
    samples = [n["fields"] for n in p["nodes"] if n["kind"] == "sample"]

    def names(value):
        return {
            s.strip().casefold() for s in re.split(r"[,;\n]", value or "") if s.strip()
        }

    for node in p["nodes"]:
        k, f, identifier = node["kind"], node["fields"], node["id"]

        def review(field, message):
            flag(identifier, field, message)

        if k in {"capture", "primary", "detector"}:
            if not f.get("Source") or not f.get("Documented target"):
                review("Documented target", "Add reagent specificity evidence.")
            for sample in samples:
                overlap = names(f.get("Known cross-reactants")) & names(
                    sample.get("Other antigens")
                )
                if overlap:
                    review(
                        "Known cross-reactants",
                        "Documented cross-reactant also listed in sample: "
                        + ", ".join(sorted(overlap)),
                    )
                target, reference = (
                    f.get("Documented target", "").strip(),
                    sample.get("Reference antigen", "").strip(),
                )
                if (
                    p["format"] != "Competitive"
                    and target
                    and reference
                    and target.casefold() != reference.casefold()
                ):
                    review(
                        "Documented target",
                        "Recorded binding target differs from reference antigen.",
                    )
        if k in {"timing", "storage"}:
            keys = BLOCKS[k][3][:3] if k == "timing" else BLOCKS[k][3][1:4]
            missing = next(
                (key for key in [*keys, "Source"] if not str(f.get(key, "")).strip()),
                None,
            )
            if missing:
                review(
                    missing,
                    "Supply the measured or planned value and its sourced limits.",
                )
            else:
                try:
                    value, lo, hi = (float(f[key]) for key in keys)
                except ValueError:
                    value = lo = hi = math.nan
                if not all(map(math.isfinite, [value, lo, hi])) or lo > hi:
                    review(keys[1], "Check the recorded numeric bounds.")
                elif not lo <= value <= hi:
                    review(keys[0], "Value falls outside the recorded source interval.")
        if (
            k == "readout"
            and f.get("Detection mode", "").strip().casefold() != "nonenzymatic"
        ):
            for key in [
                "Substrate",
                "Label enzyme",
                "Documented compatible enzyme",
                "Source",
            ]:
                if not f.get(key):
                    review(key, "Document substrate and label compatibility.")
                    break
            else:
                if (
                    f["Label enzyme"].strip().casefold()
                    != f["Documented compatible enzyme"].strip().casefold()
                ):
                    review(
                        "Label enzyme",
                        "Label and substrate documentation name different enzymes.",
                    )
        for kind, key in [
            ("secondary", "Recognizes primary"),
            ("competitor", "Format description"),
            ("block", "Buffer ID"),
            ("wash", "Buffer ID"),
        ]:
            if k == kind and not f.get(key):
                review(key, "Complete " + BLOCKS[k][0] + " · " + key + ".")
    if p.get("calc") and any(p["calc"].get(k) for k in ("c1", "c2", "v1", "v2")):
        from .bench import solve

        try:
            status, field, message = solve(p["calc"])
        except (OSError, ValueError, subprocess.SubprocessError):
            flag(
                "calc",
                "",
                "Bench engine unavailable. Recheck the dilution before use.",
                "Unavailable",
            )
        else:
            if status == "INPUT":
                flag("calc", field, message, "Calculation")
    return list(dict.fromkeys(out))


def changes(before, after, path=""):
    """Use stable node IDs so moving a block produces two coordinate edits, not a new protocol."""
    if before == after:
        return []
    if (
        isinstance(before, list)
        and isinstance(after, list)
        and all(isinstance(v, dict) and "id" in v for v in before + after)
    ):
        return changes({v["id"]: v for v in before}, {v["id"]: v for v in after}, path)
    if isinstance(before, dict) and isinstance(after, dict):
        return [
            d
            for key in sorted(before.keys() | after.keys())
            for d in changes(before.get(key), after.get(key), path + "/" + key)
        ]
    return [{"field": path, "before": before, "after": after}]


def commit(state, branch, reason):
    b = state["branches"][branch]
    cid = uid()
    state["commits"][cid] = {
        "id": cid,
        "at": now(),
        "message": reason,
        "parent": b["head"],
        "plan": deepcopy(b["draft"]),
    }
    b["head"] = cid
    return cid


def connections_valid(edges):
    parents = {}
    for a, b in edges:
        parents.setdefault(b, []).append(a)
    done, visiting = set(), set()

    def visit(n):
        if n in visiting:
            return False
        if n in done:
            return True
        visiting.add(n)
        if not all(visit(p) for p in parents.get(n, [])):
            return False
        visiting.remove(n)
        done.add(n)
        return True

    return all(visit(n) for n in parents)
