"""Convert a permitted source into a preview. The user chooses when to apply it."""

import base64
import mimetypes
from pathlib import Path
import re
from urllib.parse import quote

from .domain import WELLS, new_node
from server.reader import read_document

TERMS = {
    "sample": "sample",
    "capture": "capture antibody",
    "primary": "primary antibody",
    "secondary": "secondary antibody",
    "detector": "detection antibody",
    "wash": "wash",
    "block": "block",
    "competitor": "competit",
    "storage": "storage",
    "timing": "incubat",
    "readout": "substrate",
    "controls": "control",
}
CALC_ALIASES = {
    "stock concentration": "c1",
    "stock volume": "v1",
    "final concentration": "c2",
    "final volume": "v2",
}


def preview(path, mode, api=None):
    path = Path(path)
    if path.stat().st_size > 4 * 1024 * 1024:
        raise ValueError("Choose a file under 4 MB.")
    data = path.read_bytes()
    out = {"nodes": [], "wells": {}, "calc": {}, "image": "", "source": path.name}
    if mode == "Plate map" and path.suffix.lower() in {".png", ".jpg", ".jpeg"}:
        out["image"] = (
            "data:"
            + mimetypes.guess_type(path.name)[0]
            + ";base64,"
            + base64.b64encode(data).decode()
        )
        return out
    # Reading stays local unless the user explicitly chose to use their connected import service.
    parts = (
        api.request("import?name=" + quote(path.name), "POST", raw=data)["parts"]
        if api
        else read_document(path.name, data)
    )

    def put(well, label):
        if not str(label).strip():
            return
        if well in out["wells"]:
            raise ValueError(
                "Two assignments refer to "
                + well
                + ". Resolve the duplicate in the sheet."
            )
        out["wells"][well] = str(label)

    for part in parts:
        rows = part.get("rows", [])
        text = part.get("text", "")
        if mode == "Method or SOP":
            lines = text.splitlines() + [" ".join(map(str, r)) for r in rows]
            for line in lines:
                for kind, term in TERMS.items():
                    if term in line.casefold():
                        n = new_node(kind, len(out["nodes"]))
                        n["fields"] = {"Imported": line[:600], "Source": part["source"]}
                        out["nodes"].append(n)
                        if len(out["nodes"]) > 120:
                            raise ValueError(
                                "Import a shorter methods excerpt (up to 120 candidate blocks)."
                            )
        else:
            for row in rows:
                if len(row) < 2:
                    continue
                first = str(row[0]).strip()
                if mode == "Plate map":
                    if first.upper() in WELLS:
                        put(first.upper(), row[1])
                    elif re.fullmatch("[A-H]", first.upper()) and len(row) >= 13:
                        for col, label in enumerate(row[1:13], 1):
                            put(first.upper() + str(col), label)
                else:
                    key = CALC_ALIASES.get(first.casefold(), first.casefold())
                    if key in {"c1", "v1", "c2", "v2"}:
                        out["calc"][key] = str(row[1])
                        if len(row) > 2 and row[2]:
                            out["calc"][key + "u"] = str(row[2])
    if not any(out[k] for k in ("nodes", "wells", "calc", "image")):
        raise ValueError(
            "No supported fields were found. Check the source or the import purpose."
        )
    return out
