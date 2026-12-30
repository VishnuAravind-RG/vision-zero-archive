"""Summarize archived dashboard exports without loading the vision stack."""
import argparse
import json
import math
from html import escape
from pathlib import Path


def summarize(events):
    if not isinstance(events, list):
        raise ValueError("Expected a JSON array of dashboard cards")
    groups = {}
    for row, event in enumerate(events, 1):
        if not isinstance(event, dict):
            raise ValueError(f"Card {row}: expected an object")
        track = event.get("track_id")
        sign = event.get("sign")
        breach = event.get("breached")
        ttc = event.get("ttc")
        if track is not None and type(track) is not int:
            raise ValueError(f"Card {row}: invalid track_id")
        if not isinstance(sign, str) or not sign.strip() or type(breach) is not bool:
            raise ValueError(f"Card {row}: expected sign and boolean breached")
        if ttc is not None and (type(ttc) not in (float, int) or
                                not 0 <= ttc < math.inf):
            raise ValueError(f"Card {row}: invalid ttc")
        # Keep untracked events separate even when labels match.
        key = (track, sign, row if track is None else None)
        stats = groups.setdefault(key, {"cards": 0, "breaches": 0, "minimum": None})
        stats["cards"] += 1
        stats["breaches"] += breach
        if ttc is not None and (stats["minimum"] is None or ttc < stats["minimum"]):
            stats["minimum"] = ttc
    return groups


def render(groups):
    parts = ['<!doctype html><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             '<title>Archived track report</title>',
             '<style>body{font:1rem/1.6 system-ui;margin:5%;color:#162941}'
             'article{padding:1rem;border-left:4px solid #086865;margin:1rem 0;'
             'background:#eff8f8;overflow-wrap:anywhere}h2{margin:0}</style>',
             '<main lang="en"><h1>Archived track report</h1>',
             '<p>Counts include all exported cards, including simulations and rejected events. '
             'No authenticity checks are performed.</p>']
    if not groups:
        parts.append('<p>No cards. Export again after the first alert.</p>')
    for (track, sign, row), stats in groups.items():
        label = f"Track {track}" if track is not None else f"Untracked card {row}"
        minimum = stats["minimum"]
        value = "unavailable" if minimum is None else f"{minimum} s"
        parts.append(f'<article><h2>{label} · {escape(sign)}</h2>'
                     f'Breaches: {stats["breaches"]} · Cards: {stats["cards"]}'
                     f' · Minimum time to collision: {value}</article>')
    return "".join(parts) + "</main>"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        groups = summarize(json.loads(args.session.read_text(encoding="utf-8")))
        page = render(groups)
        with args.report.open("x", encoding="utf-8") as output:
            output.write(page)
        print(f"Saved {len(groups)} groups to {args.report}")
    except (OSError, ValueError, RecursionError) as error:
        parser.error(str(error))
