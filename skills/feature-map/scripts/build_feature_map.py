#!/usr/bin/env python3
"""Check a feature-map JSON file and render it into a self-contained HTML page.

Usage: python3 -I build_feature_map.py <feature.json> [<out.html>]
Default output: index.html next to the JSON file. Exit 1 with a list of problems
when the data breaks the format in references/data-format.md.
"""
import json
import sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "template.html"
PLACEHOLDER = "/*__FEATURE_DATA__*/null"
COLORS = {"blue", "green", "pink", "orange", "purple", "teal"}
MAX_LABEL_WORDS = 4
MAX_TEXT = 140
MAX_STEPS = 10
MAX_COL = 3
MAX_ROW = 2


def check(data):
    errs = []
    if data.get("mode") not in ("current", "plan"):
        errs.append('mode must be "current" or "plan"')
    if not data.get("title"):
        errs.append("title is missing")
    flows = data.get("flows") or []
    if not flows:
        errs.append("flows is empty")
    for fi, flow in enumerate(flows, 1):
        where = f"flow {fi} ({flow.get('title', '?')})"
        if flow.get("color") and flow["color"] not in COLORS:
            errs.append(f"{where}: color must be one of {sorted(COLORS)}")
        nodes = flow.get("nodes") or {}
        cells = {}
        for nid, node in nodes.items():
            for key in ("name", "col", "row"):
                if key not in node:
                    errs.append(f"{where}: node {nid} has no {key}")
            col, row = node.get("col", 0), node.get("row", 0)
            if not (0 <= col <= MAX_COL and 0 <= row <= MAX_ROW):
                errs.append(f"{where}: node {nid} is outside the 4x3 grid (col 0-{MAX_COL}, row 0-{MAX_ROW})")
            if (col, row) in cells:
                errs.append(f"{where}: nodes {cells[(col, row)]} and {nid} share col {col}, row {row}")
            cells[(col, row)] = nid
        steps = flow.get("steps") or []
        if not steps:
            errs.append(f"{where}: no steps")
        if len(steps) > MAX_STEPS:
            errs.append(f"{where}: {len(steps)} steps, split it into two flows (max {MAX_STEPS})")
        for si, step in enumerate(steps, 1):
            for end in ("from", "to"):
                if step.get(end) not in nodes:
                    errs.append(f"{where} step {si}: {end} '{step.get(end)}' is not a node")
            if step.get("from") == step.get("to"):
                errs.append(f"{where} step {si}: from and to are the same node")
            label = step.get("label", "")
            if not label or len(label.split()) > MAX_LABEL_WORDS:
                errs.append(f"{where} step {si}: label must be 1-{MAX_LABEL_WORDS} words")
            text = step.get("text", "")
            if not text or len(text) > MAX_TEXT:
                errs.append(f"{where} step {si}: text must be 1-{MAX_TEXT} characters")
    return errs


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    src = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) == 3 else src.with_name("index.html")
    data = json.loads(src.read_text(encoding="utf-8"))
    errs = check(data)
    if errs:
        print("\n".join(f"- {e}" for e in errs))
        sys.exit(1)
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE.read_text(encoding="utf-8")
    if PLACEHOLDER not in html:
        sys.exit("template has no data placeholder")
    out.write_text(html.replace(PLACEHOLDER, payload), encoding="utf-8")
    print(f"ok {out}")


if __name__ == "__main__":
    main()
