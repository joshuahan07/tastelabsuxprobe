"""Task definitions (tasks/<category>/*.yaml) and the sites they run on (sites/<category>/<model>/).

A task file looks like tasks/example.yaml:

    name: Remove Item from Bag          # must match the Task: row in baselines.csv
    category: ecommerce
    instruction: >                       # what the model is told to do
      Remove the item that is in your shopping bag.
    done_when: The bag is empty.         # told to the model so it knows when to stop
    max_steps: 20
    setup:                               # optional, per site model; runs before the first screenshot
      claude-code:
        - local_storage: {halden-cart: [{id: essential-tee, size: M, qty: 1}]}
      antigravity:
        - script: "localStorage.setItem('k', 'v')"

Setup is done by the harness, never by the model, and the page is reloaded
after it so the site reads the seeded state.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
TASKS_DIR = REPO_ROOT / "tasks"
SITES_DIR = REPO_ROOT / "sites"
REPORTS_DIR = REPO_ROOT / "reports"

CATEGORIES = ("productivity", "ecommerce", "small-business", "dashboard")
SITE_MODELS = ("antigravity", "claude-code", "codex-astra")

# How baselines.csv names each site ("Ecommerce-Claude"); the detectors
# match the log's `site` key against it.
_CSV_CATEGORY = {"productivity": "WebApp", "ecommerce": "Ecommerce",
                 "small-business": "Business", "dashboard": "Dashboard"}
_CSV_MODEL = {"claude-code": "Claude", "antigravity": "Gemini", "codex-astra": "Codex"}

DEFAULT_MAX_STEPS = 25
SETUP_KINDS = ("local_storage", "script")


class TaskError(ValueError):
    """A task file is missing a field or has a wrong value."""


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def csv_site_label(category: str, model: str) -> str:
    return f"{_CSV_CATEGORY[category]}-{_CSV_MODEL[model]}"


@dataclass
class Task:
    name: str
    category: str
    instruction: str
    done_when: str | None = None
    max_steps: int = DEFAULT_MAX_STEPS
    setup: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    path: Path | None = None

    @property
    def slug(self) -> str:
        return slugify(self.name)

    def setup_for(self, model: str) -> list[dict[str, Any]]:
        return self.setup.get(model, [])


@dataclass
class Site:
    category: str
    model: str
    root: Path        # folder to serve
    entry: str        # path of the start page inside root

    @property
    def label(self) -> str:
        return csv_site_label(self.category, self.model)


def _require(data: dict, key: str, kind: type, where: str):
    value = data.get(key)
    if not isinstance(value, kind) or (isinstance(value, str) and not value.strip()):
        raise TaskError(f"{where}: '{key}' must be a non-empty {kind.__name__}")
    return value


def parse_task(data: Any, where: str = "task") -> Task:
    if not isinstance(data, dict):
        raise TaskError(f"{where}: expected a mapping at the top level")
    name = _require(data, "name", str, where).strip()
    category = _require(data, "category", str, where).strip()
    if category not in CATEGORIES:
        raise TaskError(f"{where}: unknown category {category!r} (expected one of {', '.join(CATEGORIES)})")
    instruction = " ".join(_require(data, "instruction", str, where).split())
    done_when = data.get("done_when")
    if done_when is not None and not isinstance(done_when, str):
        raise TaskError(f"{where}: 'done_when' must be text")
    max_steps = data.get("max_steps", DEFAULT_MAX_STEPS)
    if not isinstance(max_steps, int) or isinstance(max_steps, bool) or max_steps < 1:
        raise TaskError(f"{where}: 'max_steps' must be a positive integer")

    setup = data.get("setup") or {}
    if not isinstance(setup, dict):
        raise TaskError(f"{where}: 'setup' must map site model -> list of steps")
    for model, steps in setup.items():
        if model not in SITE_MODELS:
            raise TaskError(f"{where}: setup for unknown site model {model!r}")
        if not isinstance(steps, list):
            raise TaskError(f"{where}: setup for {model} must be a list")
        for step in steps:
            if not (isinstance(step, dict) and len(step) == 1 and next(iter(step)) in SETUP_KINDS):
                raise TaskError(f"{where}: setup step {step!r} must be one of {SETUP_KINDS}")

    return Task(
        name=name,
        category=category,
        instruction=instruction,
        done_when=" ".join(done_when.split()) if done_when else None,
        max_steps=max_steps,
        setup=setup,
    )


def load_task(path: str | Path) -> Task:
    path = Path(path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise TaskError(f"task file not found: {path}") from e
    except yaml.YAMLError as e:
        raise TaskError(f"{path}: not valid YAML ({e})") from e
    task = parse_task(data, where=str(path))
    task.path = path
    return task


def load_tasks(category: str | None = None, tasks_dir: Path = TASKS_DIR) -> list[Task]:
    """Every task under tasks/<category>/, sorted by category then file name."""
    categories = [category] if category else list(CATEGORIES)
    tasks = []
    for cat in categories:
        for path in sorted((tasks_dir / cat).glob("*.yaml")):
            task = load_task(path)
            if task.category != cat:
                raise TaskError(f"{path}: category {task.category!r} doesn't match its folder {cat!r}")
            tasks.append(task)
    return tasks


def find_task(category: str, name_or_slug: str, tasks_dir: Path = TASKS_DIR) -> Task:
    wanted = slugify(name_or_slug)
    for task in load_tasks(category, tasks_dir):
        if task.slug == wanted or (task.path and task.path.stem == wanted):
            return task
    raise TaskError(f"no task {name_or_slug!r} in {tasks_dir / category}")


def find_site(category: str, model: str, sites_dir: Path = SITES_DIR) -> Site:
    """Locate a site's start page: index.html, or dist/index.html for built sites."""
    root = sites_dir / category / model
    for entry in ("index.html", "dist/index.html"):
        if (root / entry).is_file():
            return Site(category=category, model=model, root=root, entry=entry)
    raise FileNotFoundError(f"no index.html or dist/index.html in {root}")
