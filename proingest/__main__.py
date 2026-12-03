"""Command line entry point.

`proingest` with no subcommand launches the UI (M5). The subcommands exist so core
can be driven headless, which is how the scan, render and QC stages are exercised
without Qt.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path
from typing import Any

from proingest import __version__
from proingest.core import (
    batchfile,
    clf,
    expiry,
    exports,
    logsetup,
    naming,
    planner,
    platecsv,
    qc,
    render,
    scan,
    stringout,
)
from proingest.core.models import DEFAULT_WORKERS, Batch, Deliverable, ShotRow, Turnover

COLUMNS = ("STATUS", "SHOT", "ELEM", "SOURCE", "RES", "FPS", "IN", "OUT", "DUR", "MAX", "AUDIO")

INTERRUPTED_EXIT = 130
"""Ctrl-C during a render: the shell's own code for a process stopped by SIGINT."""

EXPIRED_EXIT = 3
"""A packaged build a calendar month past its release refuses every subcommand (`core/expiry.py`)."""


def _show_pattern(text: str) -> str:
    """`--show-pattern` refused at the prompt when it cannot be used, rather than as an
    `re.error` out of the scan or plan (review, 2026-11-08; `naming.show_pattern_problem`)."""
    problem = naming.show_pattern_problem(text)
    if problem is not None:
        raise argparse.ArgumentTypeError(problem)
    return text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="proingest", description=__doc__)
    parser.add_argument("--version", action="version", version=f"proingest {__version__}")
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="log every ffmpeg command (subcommands only; the app takes its level from Settings)",
    )
    subparsers = parser.add_subparsers(dest="command")
    pattern_help = (
        "the show code pattern, a regular expression, when the Settings page has a custom one "
        f"(default {naming.DEFAULT_SHOW_PATTERN})"
    )

    scan_parser = subparsers.add_parser("scan", help="scan turnover folders and print the row table")
    scan_parser.add_argument("folders", nargs="+", type=Path)
    scan_parser.add_argument("--save", type=Path, help="write the result to a .pibatch file")
    scan_parser.add_argument(
        "--name", help="batch name (default: the --save file's name, as the app names a batch, else untitled)"
    )
    scan_parser.add_argument(
        "--show-pattern", default=naming.DEFAULT_SHOW_PATTERN, type=_show_pattern, help=pattern_help
    )
    scan_parser.add_argument(
        "--rules",
        type=Path,
        help="JSON file of rule threshold overrides (FR-12); saved into the batch",
    )

    run_parser = subparsers.add_parser(
        "run",
        help="plan and render a saved batch, then write each delivered turnover's stringout, the QC log "
        "and the shot tracker, as the app's Run does",
    )
    run_parser.add_argument("batch", type=Path, help="a .pibatch file")
    run_parser.add_argument("--delivery-root", type=Path, help="overrides the batch's own root")
    run_parser.add_argument(
        "--jobs",
        type=int,
        default=DEFAULT_WORKERS,
        help=f"worker processes (default {DEFAULT_WORKERS})",
    )
    run_parser.add_argument("--dry-run", action="store_true", help="print the plan and write nothing")
    run_parser.add_argument(
        "--show-pattern", default=naming.DEFAULT_SHOW_PATTERN, type=_show_pattern, help=pattern_help
    )

    qc_parser = subparsers.add_parser("qc", help="write the QC log and shot tracker for a batch")
    qc_parser.add_argument("batch", type=Path, help="a .pibatch file")
    qc_parser.add_argument("--delivery-root", type=Path, help="overrides the batch's own root")
    qc_parser.add_argument(
        "--out", type=Path, help="write both files here instead of the show's _reports folder"
    )
    qc_parser.add_argument(
        "--show-pattern", default=naming.DEFAULT_SHOW_PATTERN, type=_show_pattern, help=pattern_help
    )

    # Support only, so hidden: the Ask model answering one question (core/assistant/selftest.py),
    # and timed at two prompt sizes (core/assistant/bench.py). Without a folder, the installed model.
    for flag in ("--ask-selftest", "--ask-bench"):
        parser.add_argument(flag, nargs="?", const=INSTALLED, metavar="MODEL_FOLDER", help=argparse.SUPPRESS)
    parser.add_argument("--ask-mlx-check", action="store_true", help=argparse.SUPPRESS)

    args = parser.parse_args(argv)
    # Console only: the log file lives in a folder `ui/paths.py` asks Qt for, and the
    # subcommands are the headless half that must not import PySide6 to print a table.
    logsetup.configure(level=logging.INFO if args.verbose else logging.WARNING)

    if args.ask_selftest is not None:
        return _ask_selftest(args.ask_selftest)
    if args.ask_bench is not None:
        return _ask_bench(args.ask_bench)
    if args.ask_mlx_check:
        from proingest.core.assistant import bench

        return bench.mlx_check(sys.stdout)

    refused = expiry.refusal() if args.command else None
    if refused is not None:
        print(refused, file=sys.stderr)
        return EXPIRED_EXIT

    if args.command == "scan":
        name = args.name or (batchfile.batch_path(args.save).stem if args.save else "untitled")
        return _scan(args.folders, args.save, name, args.rules, args.show_pattern)

    if args.command == "run":
        return _run(
            args.batch,
            args.delivery_root,
            args.jobs,
            args.dry_run,
            args.show_pattern,
        )

    if args.command == "qc":
        return _qc(args.batch, args.delivery_root, args.out, args.show_pattern)

    return _launch_ui()


INSTALLED = ""
"""`--ask-selftest` or `--ask-bench` given no folder: the model Settings installed."""


def _model_folder(given: str) -> Path | None:
    if given != INSTALLED:
        return Path(given)
    from PySide6.QtCore import QCoreApplication

    from proingest.core.assistant import modelfile
    from proingest.ui import paths

    # The app data folder is named from the application name, as `ui/app.py` sets it.
    QCoreApplication.setApplicationName(paths.APPLICATION_NAME)
    model = modelfile.installed_model(paths.models_dir())
    if model is None:
        print(f"No model is installed in {paths.models_dir()}. Give its folder.", file=sys.stderr)
        return None
    return model.folder


def _ask_selftest(given: str) -> int:
    from proingest.core.assistant import selftest
    from proingest.core.assistant.process import MlxFactory, ProcessBackend

    folder = _model_folder(given)
    if folder is None:
        return 1
    backend = ProcessBackend(MlxFactory(folder))
    try:
        return selftest.run(backend, sys.stdout)
    finally:
        backend.stop()


def _ask_bench(given: str) -> int:
    from proingest.core.assistant import bench

    folder = _model_folder(given)
    if folder is None:
        return 1
    bench.mlx_run(folder, sys.stdout)
    return 0


def _launch_ui() -> int:
    """No subcommand: the app. Qt is imported here rather than at module scope.

    Every subcommand above runs headless, and importing PySide6 to print a scan table
    would cost the import and would fail on a machine with no Qt at all. The UI is the
    one path that needs it, so it is the one path that imports it.
    """
    from proingest.ui import app

    return app.run()


def _scan(
    folders: list[Path],
    save: Path | None,
    name: str,
    rules_path: Path | None,
    show_pattern: str = naming.DEFAULT_SHOW_PATTERN,
) -> int:
    missing = [folder for folder in folders if not folder.is_dir()]
    if missing:
        for folder in missing:
            print(f"error: {folder} is not a directory", file=sys.stderr)
        return 2

    try:
        overrides = _load_rule_overrides(rules_path)
    except (OSError, TypeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    settings = scan.ScanSettings(show_pattern=show_pattern, rules=qc.RuleSettings.from_dict(overrides))
    batch = scan.scan_batch(folders, name=name, settings=settings)
    if overrides:
        batch.settings_overrides[qc.RULES_OVERRIDE_KEY] = overrides
    _print_batch(batch)

    if save is not None:
        written = batchfile.save(batch, save)
        print(f"\nwrote {written}")

    return 1 if _has_errors(batch) else 0


def _print_preflight(batch: Batch) -> bool:
    """Print what the pre-flight rules found and say whether the run must stop.

    **Only the delivery root stops it** (`qc.must_fix`, user 2026-10-07): a shot with an
    error is held back and the rest render. Warnings about the batch and its turnovers are
    printed too, because they are what the editor reads before a delivery.
    """
    results = list(batch.qc) + [result for turnover in batch.turnovers for result in turnover.qc]
    for result in results:
        if result.severity != "error":
            print(f"  {result.severity.upper():7} {result.rule_id}  {result.message}")
    found = qc.must_fix(batch)
    for where, result in found:
        print(f"error: {where}: {result.rule_id}: {result.message}", file=sys.stderr)
    return bool(found)


def _load_rule_overrides(path: Path | None) -> dict[str, Any]:
    """Read a rule overrides file, or return no overrides at all.

    Kept as a plain dict so the batch stores exactly what the user wrote, rather than
    a full settings object that would bake today's defaults into a saved file.
    """
    if path is None:
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} must hold a JSON object of rule settings")
    qc.RuleSettings.from_dict(data)
    return dict(data)


def _run(
    batch_path: Path,
    delivery_root: Path | None,
    jobs: int,
    dry_run: bool,
    show_pattern: str = naming.DEFAULT_SHOW_PATTERN,
) -> int:
    """Plan a saved batch and render it.

    Planning happens here rather than at scan time because the version depends on what
    is in the delivery folder at the moment the run starts (NAMING_SPEC section 4).

    The cut and the grade were read at scan from the EDL in the turnover folder and are
    on the rows. A delivery root that cannot take the delivery stops the run before anything
    is planned (`qc.must_fix`); a shot with an error is held back by the planner.
    """
    try:
        batch = batchfile.load(batch_path)
    except batchfile.BatchFileError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    root = delivery_root or batch.delivery_root
    if root is None:
        print("error: no delivery root: pass --delivery-root, or set one on the batch", file=sys.stderr)
        return 2

    batch.delivery_root = root
    qc.preflight(batch)
    if _print_preflight(batch):
        return 2

    try:
        planned = planner.plan_batch(batch, root, show_pattern)
    except (ValueError, clf.ClfError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if not planned:
        print("nothing to render: every shot is complete, skipped or waiting for a Re-scan")
        return 0

    for job in planned:
        frames = f"{job.frame_count} frames" if job.frame_count else "copy"
        print(f"  {job.kind:10} {job.name:52} {frames}")
    print(f"\n{len(planned)} deliverables from {len({j.shot_code for j in planned})} shots")

    if dry_run:
        return 0

    print()
    _record_in_flight(batch, batch_path, planned)
    finished = False
    try:
        written = render.execute(planned, workers=jobs, on_progress=_ProgressPrinter())
        finished = True
    except KeyboardInterrupt:
        print("\nstopped: what landed is kept, and the next run renders only the rest", file=sys.stderr)
        return INTERRUPTED_EXIT
    finally:
        if not finished:
            # The plan, saved again however the render ended: what landed reads back as
            # done when the batch is next loaded (`batchfile.reconcile_with_filesystem`).
            _save_quietly(batch, batch_path)

    render.apply_results(batch, written, show_pattern)
    touched = _turnovers_written(batch, written)
    if touched:
        render.make_user_folders(root)
    for turnover in touched:
        # Never raises: a stringout that could not be made is QC-142 on its turnover.
        made = stringout.build(batch, turnover, root, show_pattern, workers=jobs)
        if made is not None:
            print(f"  {made.name:52} done")
        for result in turnover.qc:
            if result.rule_id in stringout.STRINGOUT_RULES:
                print(f"  {result.severity.upper():7} {result.rule_id}  {result.message}")
    # The default column list: the command line reads no app settings, as for the show pattern.
    shots = platecsv.shots_to_write(batch, written, show_pattern)
    for made_csv in platecsv.write(batch, root, shots, [], show_pattern):
        if made_csv.path is not None:
            print(f"  {made_csv.path.name:52} done")
        else:
            print(f"  {'ERROR':7} {platecsv.RULE}  {made_csv.shot_code}: {made_csv.problem}")
    try:
        batchfile.save(batch, batch_path)
    except OSError as exc:
        print(f"error: the run finished but the batch could not be saved: {exc}", file=sys.stderr)
        return 2
    _write_run_reports(batch, root, show_pattern)

    return _report_run(written, batch_path)


def _record_in_flight(batch: Batch, batch_path: Path, planned: list[planner.DeliverableJob]) -> None:
    """The batch file, before any job starts, with what is about to render marked so.

    The CLI's half of the app's `RunController._record_in_flight` (review, 2026-11-11): a
    Ctrl-C or a crash mid run then reopens as what landed, rather than as the batch before
    the plan, whose next run would render the landed shots again at the next version. A
    write that fails is said and the run goes on, as in the app.
    """
    try:
        batchfile.backup(batch_path)
        batchfile.save_in_flight(batch, batch_path, {job.destination for job in planned})
    except OSError as exc:
        print(
            f"warning: the batch could not be saved before the run ({exc}); a crash would lose it",
            file=sys.stderr,
        )


def _save_quietly(batch: Batch, batch_path: Path) -> None:
    try:
        batchfile.save(batch, batch_path)
    except OSError as exc:
        print(f"error: the batch could not be saved: {exc}", file=sys.stderr)


def _turnovers_written(batch: Batch, written: list[Deliverable]) -> list[Turnover]:
    """The turnovers a run delivered something to, in batch order: the ones whose
    stringout the app rebuilds after a run (`ui/run_controller.turnovers_written`)."""
    names = {item.name for item in written if item.status == "done"}
    ids = {row.turnover_id for row in batch.rows if any(item.name in names for item in row.deliverables)}
    return [turnover for turnover in batch.turnovers if turnover.turnover_id in ids]


def _write_run_reports(batch: Batch, root: Path, show_pattern: str) -> None:
    """The QC log and the shot tracker, into the show's `_reports` (FR-10, UI_SPEC section
    7), after the stringouts so the tracker can name them. A batch with no shot code has no
    show to file them under, which is said rather than raised: the delivery is written."""
    try:
        log_path, tracker_path = exports.report_paths(batch, root, show_pattern=show_pattern)
        exports.write_qc_log(batch, log_path)
        exports.write_shot_tracker(batch, tracker_path)
    except (OSError, ValueError) as exc:
        print(f"error: the reports could not be written: {exc}", file=sys.stderr)
        return
    print(f"wrote {log_path}\nwrote {tracker_path}")


def _qc(
    batch_path: Path,
    delivery_root: Path | None,
    out: Path | None,
    show_pattern: str = naming.DEFAULT_SHOW_PATTERN,
) -> int:
    """Re-run the rules over a saved batch and write both spreadsheets.

    The rules are re-run rather than read back off the batch file, because a batch can
    be reopened after an edit and the log has to describe the batch as it is now. Phase
    B is re-applied from what the render recorded; it does not re-read the deliverables.
    """
    try:
        batch = batchfile.load(batch_path)
    except batchfile.BatchFileError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    batch.delivery_root = delivery_root or batch.delivery_root
    qc.apply_batch_rules(batch, qc.settings_for(batch))
    qc.preflight(batch)
    qc.apply_phase_b(batch, show_pattern)

    try:
        log_path, tracker_path = _report_destinations(batch, out, show_pattern)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    exports.write_qc_log(batch, log_path)
    exports.write_shot_tracker(batch, tracker_path)

    counts = exports.severity_counts(batch)
    rows = sum(1 for row in batch.rows if not row.skipped)
    print(f"{log_path}")
    print(f"{tracker_path}")
    print(
        f"\n{rows} rows, {sum(len(r.deliverables) for r in batch.rows)} deliverables, "
        f"{counts['error']} errors, {counts['warning']} warnings"
    )
    return 1 if counts["error"] else 0


def _report_destinations(batch: Batch, out: Path | None, show_pattern: str) -> tuple[Path, Path]:
    """Where the two files go: `--out`, or the show's `_reports` folder."""
    if out is None:
        if batch.delivery_root is None:
            raise ValueError("the batch has no delivery root; pass --delivery-root or --out")
        return exports.report_paths(batch, batch.delivery_root, show_pattern=show_pattern)
    log_name, tracker_name = exports.report_names(batch)
    return out / log_name, out / tracker_name


class _ProgressPrinter:
    """Per-deliverable result lines, plus one aggregate line while frames land.

    Jobs from several workers interleave, so a per-job line redrawn in place turns
    into a wall of text the moment two are running. The running total is one line
    that means something no matter how many workers are going, and it is only drawn
    on a tty: redirected output gets the result lines alone, which is what a log
    wants anyway.
    """

    def __init__(self, interval: float = 0.2) -> None:
        self._done: dict[str, int] = {}
        self._total: dict[str, int] = {}
        self._finished = 0
        self._jobs = 0
        self._last_draw = 0.0
        self._interval = interval
        self._live = sys.stdout.isatty()
        self._width = 0

    def __call__(self, message: render.Progress) -> None:
        if message.state == "started":
            self._jobs += 1
            self._total[message.name] = message.frames_total
            return
        if message.state == "frame":
            self._done[message.name] = message.frames_done
            self._draw()
            return

        self._finished += 1
        self._done[message.name] = self._total.get(message.name, 0)
        self._clear()
        if message.state == "done":
            print(f"  {message.name:52} done")
        elif message.state == "failed":
            print(f"  {message.name:52} FAILED  {message.message}")
        else:
            print(f"  {message.name:52} cancelled")

    def _draw(self) -> None:
        now = time.monotonic()
        if not self._live or now - self._last_draw < self._interval:
            return
        self._last_draw = now
        total = sum(self._total.values())
        done = sum(self._done.values())
        percent = int(100 * done / total) if total else 0
        line = f"  {self._finished}/{self._jobs} deliverables, {done}/{total} frames, {percent}%"
        self._width = max(self._width, len(line))
        print(line.ljust(self._width), end="\r", flush=True)

    def _clear(self) -> None:
        """Wipe the aggregate line so a result line does not land on top of it."""
        if self._live and self._width:
            print(" " * self._width, end="\r")


def _report_run(written: list[Deliverable], batch_path: Path) -> int:
    done = [d for d in written if d.status == "done"]
    failed = [d for d in written if d.status == "failed"]
    skipped = [d for d in written if d.status == "skipped"]

    print(f"\n{len(done)} written, {len(failed)} failed, {len(skipped)} skipped")
    # Every deliverable that has anything to say, not only the failed ones: phase B
    # warnings such as QC-107 and QC-114 land on a deliverable that is still done.
    for deliverable in written:
        for result in deliverable.qc:
            print(f"  {result.severity.upper():7} {result.rule_id}  {result.message}")
    print(f"wrote {batchfile.batch_path(batch_path)}")
    return 1 if failed else 0


def _has_errors(batch: Batch) -> bool:
    turnover_errors = any(r.severity == "error" for t in batch.turnovers for r in t.qc)
    return turnover_errors or any(planner.holding_errors(row) for row in batch.rows)


def _print_batch(batch: Batch) -> None:
    for turnover in batch.turnovers:
        rows = batch.rows_for(turnover.turnover_id)
        warnings = sum(len(row.warnings()) for row in rows)
        errors = sum(len(row.errors()) for row in rows)
        label = _turnover_label(turnover)
        print(f"\n{label}  {len(rows)} shots  {warnings} warn  {errors} err")

        for result in turnover.qc:
            print(f"  {result.severity.upper():7} {result.rule_id}  {result.message}")

        if rows:
            _print_table(rows)

    total_rows = len(batch.rows)
    total_errors = sum(len(row.errors()) for row in batch.rows)
    total_warnings = sum(len(row.warnings()) for row in batch.rows)
    print(f"\n{total_rows} rows, {total_errors} errors, {total_warnings} warnings")


def _turnover_label(turnover: Turnover) -> str:
    """Prefer the parsed turnover fields; fall back to the folder when QC-005 fired."""
    if turnover.number is None or turnover.year is None:
        return str(turnover.folder)
    return (
        f"turnover{turnover.number:03d}  "
        f"{turnover.month:02d}_{turnover.day:02d}_{turnover.year % 100:02d}  {turnover.shooter}"
    )


def _print_table(rows: list[ShotRow]) -> None:
    table = [COLUMNS, *(_row_cells(row) for row in rows)]
    widths = [max(len(row[index]) for row in table) for index in range(len(COLUMNS))]
    for position, cells in enumerate(table):
        line = "  ".join(cell.ljust(width) for cell, width in zip(cells, widths, strict=True))
        print(f"  {line.rstrip()}")
        if position == 0:
            print(f"  {'  '.join('-' * width for width in widths)}")

    for row in rows:
        for result in row.qc:
            code = row.shot_code or row.clip_name
            print(f"    {result.severity.upper():7} {result.rule_id}  {code}: {result.message}")


def _row_cells(row: ShotRow) -> tuple[str, ...]:
    media = row.media
    identity = row.identity
    return (
        _status(row),
        row.shot_code or row.clip_name,
        identity.elem if identity else "-",
        media.path.name if media else "-",
        f"{media.width}x{media.height}" if media else "-",
        str(media.rate) if media else "-",
        str(row.current.in_frame) if row.current else "-",
        str(row.current.out_frame) if row.current else "-",
        str(row.duration) if row.duration is not None else "-",
        str(row.max_available_out) if row.max_available_out is not None else "-",
        "yes" if row.audio_path else "no",
    )


def _status(row: ShotRow) -> str:
    if row.errors():
        return "ERROR"
    if row.warnings():
        return "warn"
    return "ok"


if __name__ == "__main__":
    sys.exit(main())
