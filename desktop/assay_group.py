"""Layout and persisted membership for a standard ELISA planning block.

Child nodes stay in the normal nodes list with absolute canvas coordinates. Older
documents have no groups. Shared clients can still edit each step by its usual ID.
"""

from .domain import FORMATS, new_node, uid

TEMPLATE_PREFIX = "assay:"
CARD_WIDTH, CARD_HEIGHT = 200, 68
COLUMN_PITCH, ROW_PITCH = 252, 102


def insert_group(plan, fmt, x, y):
    if fmt not in FORMATS or fmt != plan["format"]:
        raise ValueError("Select the matching ELISA format before adding its template.")
    bindings = FORMATS[fmt]
    kinds = [
        "sample",
        *bindings,
        "readout",
        "block",
        "wash",
        "timing",
        "storage",
        "controls",
    ]
    gid = uid()
    plan.setdefault("groups", []).append({"id": gid, "format": fmt})
    children = {}
    for i, kind in enumerate(kinds):
        node = new_node(
            kind, i, x + 24 + (i % 2) * COLUMN_PITCH, y + 54 + (i // 2) * ROW_PITCH
        )
        node["group"] = gid
        plan["nodes"].append(node)
        children[kind] = node["id"]
    # These links are planning inputs. Buffers, exposure, and timing remain editable
    # independent records until the planner specifies their dependencies.
    pairs = [("sample", bindings[0]), (bindings[-1], "readout")]
    if len(bindings) > 1:
        pairs.append(
            (bindings[0], bindings[1]) if fmt == "Indirect" else ("sample", bindings[1])
        )
    plan["edges"].extend([children[a], children[b]] for a, b in pairs)
    return gid
