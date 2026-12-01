"""Command line entry point: python -m report_builder LOG [options]."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    # Run as a plain script (python report_builder/cli.py): make the package importable.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from report_builder.analyze import LogError, analyze
from report_builder.render import DEFAULT_SCREENSHOT_PATTERN, render_json, render_markdown


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m report_builder",
        description="Run the defect detectors on an agent step log and write a readable report.",
    )
    parser.add_argument("log", type=Path, help="path to the step log JSON")
    parser.add_argument("-o", "--output", type=Path,
                        help="file to write (default: print to stdout)")
    parser.add_argument("-s", "--screenshots", type=Path,
                        help="folder with per-step screenshots to embed")
    parser.add_argument("--screenshot-pattern", default=DEFAULT_SCREENSHOT_PATTERN,
                        help=f"screenshot filename pattern (default: {DEFAULT_SCREENSHOT_PATTERN})")
    parser.add_argument("-b", "--baseline-clicks", type=int,
                        help="human click count for this task (default: log's "
                             "human_baseline_clicks, else the detector default)")
    parser.add_argument("-t", "--title", help="report title")
    parser.add_argument("-f", "--format", choices=["markdown", "json"], default="markdown",
                        help="markdown for people, json for tooling (default: markdown)")
    parser.add_argument("--no-evidence", action="store_true",
                        help="leave out the raw detector output under each finding")
    args = parser.parse_args(argv)

    try:
        report = analyze(args.log, baseline_clicks=args.baseline_clicks, title=args.title)
    except LogError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    if args.format == "json":
        text = render_json(report)
    else:
        text = render_markdown(
            report,
            screenshots_dir=args.screenshots,
            screenshot_pattern=args.screenshot_pattern,
            output_path=args.output,
            include_evidence=not args.no_evidence,
        )

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
        print(f"Wrote {len(report.findings)} findings to {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(text)
    for w in report.warnings:
        print(f"warning: {w}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
