"""Load the human-walked baselines from defect_detector/baselines.csv.

The CSV is laid out sideways: each block of rows is one site category, each
column is one (site, task) pair, and each row is one measurement:

    Site:,WebApp-Claude,WebApp-Claude,...,WebApp-Codex,
    Task:,Make New Homework Task,Change Name of Task,...
    Clicks:,5,3,3,...
    Scrolled:,0,Down ~1 screen-length,...
    Pages Visited:,1,1,...
    Went Backward:,No,No,...
    Completed:,Yes,Yes,...
    Notes:,N/A,...,<optional note about the whole block>
    (blank row)

This module turns that into one `Baseline` per column, keyed by the same
category and model names used for folders under sites/ and reports/, so a run
log's metadata can be matched to the human run of the same task.

Command line, to check what was parsed:
    python -m report_builder.baselines
"""

from __future__ import annotations

import csv
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

DEFAULT_BASELINES_PATH = Path(__file__).resolve().parent.parent / "defect_detector" / "baselines.csv"

# Site prefix in the CSV -> category folder under sites/ and reports/.
CATEGORY_ALIASES = {
    "webapp": "productivity",
    "productivity": "productivity",
    "ecommerce": "ecommerce",
    "business": "small-business",
    "smallbusiness": "small-business",
    "dashboard": "dashboard",
}

# Model suffix in the CSV -> model folder under sites/ and reports/.
# The Gemini-built sites are the ones under sites/*/antigravity/.
MODEL_ALIASES = {
    "claude": "claude-code",
    "claudecode": "claude-code",
    "gemini": "antigravity",
    "antigravity": "antigravity",
    "codex": "codex-astra",
    "codexastra": "codex-astra",
}

_FIELDS = {
    "site": "site",
    "task": "task",
    "clicks": "clicks",
    "scrolled": "scrolled",
    "pages visited": "pages_visited",
    "went backward": "went_backward",
    "completed": "completed",
    "notes": "notes",
}


class BaselineError(ValueError):
    """The baselines CSV is missing or not in the expected layout."""


@dataclass
class Baseline:
    category: str               # e.g. "ecommerce"
    model: str                  # e.g. "claude-code"
    site_label: str             # as written in the CSV, e.g. "Ecommerce-Claude"
    task: str                   # as written in the CSV
    clicks: int | None
    scrolled: str               # as written, e.g. "Down ~1 screen-length"
    scroll_screens: float       # total screen-lengths scrolled, both directions
    pages_visited: int | None
    went_backward: bool | None
    completed: bool | None
    notes: str | None           # None when the CSV says N/A
    category_notes: str | None  # note that applies to the whole category block

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _key(text: str) -> str:
    """Lowercase and drop everything but letters and digits, for loose matching."""
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def normalize_category(name: str) -> str:
    return CATEGORY_ALIASES.get(_key(name), str(name).strip().lower())


def normalize_model(name: str) -> str:
    return MODEL_ALIASES.get(_key(name), str(name).strip().lower())


def _int(value: str) -> int | None:
    value = value.strip()
    return int(value) if value.isdigit() else None


def _yes_no(value: str) -> bool | None:
    v = value.strip().lower()
    if v in ("yes", "y", "true"):
        return True
    if v in ("no", "n", "false"):
        return False
    return None


def _note(value: str) -> str | None:
    value = value.strip()
    return None if value.upper() in ("", "N/A", "NA") else value


def parse_scroll_screens(text: str) -> float:
    """'Down ~1 screen-length, then Up ~1 screen-length' -> 2.0; '0' -> 0.0."""
    return float(sum(float(n) for n in re.findall(r"\d+(?:\.\d+)?", text or "")))


def _parse_block(rows: dict[str, list[str]]) -> list[Baseline]:
    sites = [s.strip() for s in rows.get("site", [])]
    n = len([s for s in sites if s])
    if n == 0:
        return []
    sites = sites[:n]

    def col(field: str) -> list[str]:
        values = rows.get(field, [])
        return [(values[i] if i < len(values) else "") for i in range(n)]

    # A notes cell past the last site column is a remark about the whole block.
    extra_notes = rows.get("notes", [])[n:]
    category_notes = _note(" ".join(v for v in extra_notes if _note(v))) if extra_notes else None

    tasks, clicks, scrolled = col("task"), col("clicks"), col("scrolled")
    pages, backward, completed, notes = (
        col("pages_visited"), col("went_backward"), col("completed"), col("notes"),
    )

    out = []
    for i, site in enumerate(sites):
        prefix, _, suffix = site.partition("-")
        out.append(Baseline(
            category=normalize_category(prefix),
            model=normalize_model(suffix),
            site_label=site,
            task=tasks[i].strip(),
            clicks=_int(clicks[i]),
            scrolled=scrolled[i].strip(),
            scroll_screens=parse_scroll_screens(scrolled[i]),
            pages_visited=_int(pages[i]),
            went_backward=_yes_no(backward[i]),
            completed=_yes_no(completed[i]),
            notes=_note(notes[i]),
            category_notes=category_notes,
        ))
    return out


def load_baselines(path: str | Path = DEFAULT_BASELINES_PATH) -> list[Baseline]:
    """Parse the baselines CSV into one Baseline per (site, task) column."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError as e:
        raise BaselineError(f"baselines file not found: {path}") from e

    baselines: list[Baseline] = []
    block: dict[str, list[str]] = {}
    for row in csv.reader(text.splitlines()):
        label = row[0].strip().rstrip(":").strip().lower() if row else ""
        if not label:
            if any(cell.strip() for cell in row):
                continue  # stray values with no row label
            baselines.extend(_parse_block(block))
            block = {}
            continue
        field = _FIELDS.get(label)
        if field is None:
            continue  # an extra measurement row we don't know about; ignore it
        if field == "site" and block:
            baselines.extend(_parse_block(block))  # new block without a blank line between
            block = {}
        block[field] = row[1:]
    baselines.extend(_parse_block(block))

    if not baselines:
        raise BaselineError(f"no baselines found in {path}; expected rows starting with 'Site:'")
    return baselines


def find_baseline(
    baselines: list[Baseline],
    *,
    category: str | None,
    model: str | None,
    task: str | None,
) -> Baseline | None:
    """Return the human run matching a log's category, model and task, if there is one.

    Names are matched loosely (case, spaces and punctuation ignored), and
    category/model accept either the CSV's names ("WebApp", "Gemini") or the
    folder names ("productivity", "antigravity").
    """
    if not (category and model and task):
        return None
    category, model, task_key = normalize_category(category), normalize_model(model), _key(task)
    for b in baselines:
        if b.category == category and b.model == model and _key(b.task) == task_key:
            return b
    return None


def _print_table(baselines: list[Baseline]) -> None:
    print(f"{'category':<15} {'model':<12} {'clicks':>6} {'scroll':>6}  task")
    for b in baselines:
        clicks = "?" if b.clicks is None else b.clicks
        print(f"{b.category:<15} {b.model:<12} {clicks:>6} {b.scroll_screens:>6g}  {b.task}")
    print(f"\n{len(baselines)} baselines")


if __name__ == "__main__":
    try:
        _print_table(load_baselines(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_BASELINES_PATH))
    except BaselineError as e:
        sys.exit(f"error: {e}")
