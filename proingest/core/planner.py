"""What each shot row owes, and where it goes.

The type table in docs/NAMING_SPEC.md section 2 decides which deliverables a row
produces, section 3 names them, and section 5 places them under the delivery root.
Nothing here writes a file: a plan is a list of jobs a worker process can execute.

Version is resolved here rather than at scan time, because the answer depends on what is
in the delivery folder at the moment the run starts. All deliverables of one shot in one
run share a version (section 4), so a shot never ends up with a partial version set.

Job kinds use the same vocabulary `naming.parse_output_name` reads back, so QC-151 is a
direct comparison between what was planned and what the written filename says.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal

from proingest.core import batchfile, clf, color, frames, media, naming, resize
from proingest.core.models import (
    TURNOVER_STOPPING_RULES,
    Batch,
    Deliverable,
    FrameRate,
    InOut,
    MediaInfo,
    QCResult,
    ShotRow,
)
from proingest.core.naming import Resolution, ShotIdentity

TEMP_SUFFIX = ".part"
"""FR-7: every job writes to `<final>.part`, file or folder alike, and renames on success."""

RESOLUTIONS: dict[Resolution, tuple[int, int]] = {"4k": (3840, 2160), "HD": (1920, 1080)}
"""Exact target sizes, docs/COLOR_AND_FORMAT.md section 4. Never derived from the source."""

JobKind = Literal["raw_dir", "ref_mp4", "audio", "aux_still", "hdri_ref", "avidref"]
"""What a job produces. A saved batch may also record an `hdri`, which nothing plans any more
(`OBSOLETE_KINDS`)."""

PICTURE_DELIVERABLES: tuple[tuple[JobKind, Resolution], ...] = (
    ("raw_dir", "4k"),
    ("raw_dir", "HD"),
    ("ref_mp4", "4k"),
    ("ref_mp4", "HD"),
)
"""The four every element type owes. NAMING_SPEC section 2."""

TYPE_TABLE: dict[str, tuple[tuple[JobKind, Resolution], ...]] = {
    elem_type: PICTURE_DELIVERABLES for elem_type in naming.ELEMENT_TYPES
}
"""Type table, picture half. Audio is the only difference between the rows of the table,
and it also depends on there being audio at all, so it is added separately."""

AUDIO_TYPES = ("pl",)
"""Only the main plate delivers audio."""

FREEZE_HOLD_SECONDS = 5
"""How long a reference shows a frozen frame (user, 2026-09-23). The EXR is the one frame."""

OWNED_RULES = frozenset({"QC-060", "QC-061"})
"""Rule IDs this module raises. Cleared before it raises them again, as qc.py does."""


@dataclass(frozen=True)
class DeliverableJob:
    """One output to produce.

    Self-contained on purpose: a job is handed to a worker process, so it carries the
    paths and the frame range that worker needs rather than a reference to the batch.
    """

    kind: JobKind
    source: Path
    destination: Path
    version: int
    shot_code: str
    elem: str
    res: Resolution | None = None
    in_frame: int | None = None
    out_frame: int | None = None
    source_is_sequence: bool = False
    audio_source: Path | None = None
    """The audio to mux into a reference mp4, when the row has any."""

    source_size: tuple[int, int] | None = None
    """The media's own resolution, which is what sizes the raw decode."""

    rate: FrameRate | None = None
    """The effective rate, so a worker converts timecode without reopening the source.

    Always the project's 24 for a container: every deliverable is written at 24, frame for
    frame, whatever the file states (user, 2026-09-23)."""

    source_rate: FrameRate | None = None
    """The rate the source's own frames and sound run at: 24000/1001 for the shooters'
    conformed files. Only audio timing reads it, because sound is time and not frames: an
    In frame is `in / source_rate` seconds into the clip, and the sound is retimed by
    `rate / source_rate` so it follows the picture played at 24."""

    show_pattern: str = naming.DEFAULT_SHOW_PATTERN
    """The show code pattern the name was built with, so it is read back with the same."""

    source_color_space: str = ""
    source_color_range: str = ""
    """The media's own matrix and range tags, which the decode states explicitly (D17)."""

    audio_start_frame: int | None = None
    """Where a separate sound file starts, as a picture frame: the cut's In (`_Shot.audio_start`).
    None for the picture's own track, which starts with the file."""

    source_start_frame: int = 0
    """First frame index of the media: the first sequence number, or 0 for a container.

    These are the last things a worker would otherwise have to reprobe. A job is self
    contained on purpose, and reprobing in the worker would also mean the render could
    disagree with the scan about the source. The start timecode used to be one of them;
    since deliverables carry their own frame numbers as timecode (2026-09-25) it is not.
    """

    shot_color: clf.ShotColor = clf.DEFAULT_SHOT_COLOR
    """The chain this deliverable is rendered through. COLOR_AND_FORMAT section 1.

    On the job for the same reason the source facts are: a worker is handed a job and
    nothing else. It holds a CLF path rather than a transform because a job crosses a
    spawn boundary and an OCIO object does not pickle.

    A copy job carries the default and ignores it; bytes are bytes. So does an **aux
    still**, deliberately: the aux names are `colorChart`, `mirrorBall`, `greyBall` and
    `sizeRef`, and a grade applied to a color chart destroys the one thing the chart is
    delivered for. It still gets the input transform, so it lands in ACEScg like every
    other EXR the tool writes, but never the shot's grade.
    """

    hold_frames: int = 0
    """Frames a reference shows its range for when the row is a freeze: the one frame,
    repeated. Zero for everything else. `written_frames` is what the encode must write."""

    display_name: str | None = None
    """The name to report, when `destination` is not where the job will end up: phase B
    checks a deliverable under its `.part` name and reports it under its own (F11)."""

    @property
    def name(self) -> str:
        return self.display_name or self.destination.name

    @property
    def temp(self) -> Path:
        """Where the job actually writes. Renamed onto `destination` once it verifies."""
        return self.destination.with_name(self.destination.name + TEMP_SUFFIX)

    @property
    def target_size(self) -> tuple[int, int] | None:
        return RESOLUTIONS[self.res] if self.res else None

    @property
    def fitted_size(self) -> tuple[int, int] | None:
        """The picture's size inside `target_size`: the target, unless the source has
        another shape, which is letterboxed rather than stretched (F9)."""
        if self.target_size is None or self.source_size is None:
            return self.target_size
        return resize.fit_inside(self.source_size, self.target_size)

    @property
    def frame_count(self) -> int:
        """Frames this job writes. Zero for a copy, which has no frame range."""
        if self.in_frame is None or self.out_frame is None:
            return 0
        return frames.duration(self.in_frame, self.out_frame)

    @property
    def written_frames(self) -> int:
        """Frames the deliverable holds: the range, or the hold for a frozen reference."""
        return max(self.frame_count, self.hold_frames)

    def source_frame(self, output_frame: int) -> int:
        """The source frame an output frame comes from. COLOR_AND_FORMAT section 6."""
        if self.in_frame is None:
            raise ValueError(f"{self.name} has no frame range")
        return frames.source_frame_for(self.in_frame, output_frame)

    def timecode_for(self, output_frame: int) -> int:
        """The timecode an output frame carries, in frames: its own number, so frame 1001 is
        `00:00:41:17` at 24. The camera's timecode stays behind (user, 2026-09-25); the
        tool still reads it to match the EDL, and the QC log still reports it."""
        return output_frame

    def output_frames(self) -> range:
        """The output frame numbers this job writes, 1001 first."""
        return range(naming.FIRST_OUTPUT_FRAME, naming.FIRST_OUTPUT_FRAME + self.frame_count)

    def frame_path(self, output_frame: int, temp: bool = False) -> Path:
        """One frame inside a raw EXR sequence folder."""
        if self.kind != "raw_dir":
            raise ValueError(f"{self.name} is not a sequence")
        directory = self.temp if temp else self.destination
        return directory / naming.frame_in_sequence(self.name, output_frame)

    def to_deliverable(self) -> Deliverable:
        """The batch file's record of this job, before anything has been rendered."""
        return Deliverable(
            kind=self.kind,
            name=self.name,
            path=self.destination,
            version=self.version,
            res=self.res,
            frame_count=self.frame_count,
        )


@dataclass
class RowPlan:
    """What one row owes, plus anything planning it uncovered."""

    jobs: list[DeliverableJob] = field(default_factory=list)
    qc: list[QCResult] = field(default_factory=list)


@dataclass(frozen=True)
class _Shot:
    """Everything the job builders need from one row, narrowed and resolved once."""

    identity: ShotIdentity
    media: MediaInfo
    current: InOut
    directory: Path
    version: int
    audio: Path | None
    color: clf.ShotColor
    freeze: bool = False
    audio_start: int | None = None
    """The picture frame a separate sound file starts at: the cut's In on Ben's timeline,
    since the wav covers only the cut (user, 2026-11-11). None when the sound is the
    picture's own track, which covers the whole file."""


def effective_identity(row: ShotRow, show_pattern: str = naming.DEFAULT_SHOW_PATTERN) -> ShotIdentity | None:
    """The identity every name for this row is built from.

    A shot code the editor corrected replaces the one the CSV gave (NAMING_SPEC section
    6); the clip type and its index always come from `Shot Type`, which the editor does
    not correct here. Returns None when the row never had an identity, or when the
    correction does not parse either, because then no name can be built at all.
    """
    if row.identity is None:
        return None
    if not row.shot_code_override:
        return row.identity
    if naming.parse_shot_code(row.shot_code_override, show_pattern) is None:
        return None
    return replace(row.identity, shot_code=row.shot_code_override)


def holding_errors(row: ShotRow) -> list[QCResult]:
    """The errors that keep this row from rendering: every error but a red warning (QC-089).

    **An error holds one shot and nothing else** (user, 2026-10-07: "nothing prevents
    rendering an entire batch or turnover"). What is an error is what leaves the tool
    nothing to render or no way to recreate the color: missing or unreadable media, no
    name to give it, no cut, or a grade it cannot rebuild (QC_RULES). Everything else is a
    warning or a note in the report and renders.

    **Phase B (QC-1xx) holds nothing** (review, 2026-11-08), as the QC log already reads it:
    it reports on what the last run left, and QC-150 on a stopped run's row held back the
    very resume D11 plans. A row whose check failed waits through `_prior_state`.
    """
    return [result for result in row.errors() if result.holds and not result.rule_id.startswith("QC-1")]


def held_turnovers(batch: Batch) -> set[str]:
    """Turnovers whose every row waits: the folder is not where the batch last found it
    (QC-069), so their media is missing, or a re-scan found nothing to deliver
    (`TURNOVER_STOPPING_RULES`) and the rows kept from before wait for a good one."""
    return {
        turnover.turnover_id
        for turnover in batch.turnovers
        if any(_holds_turnover(result) for result in turnover.qc)
    }


def _holds_turnover(result: QCResult) -> bool:
    if result.rule_id == "QC-069":
        return result.severity == "error"
    return result.holds and result.rule_id in TURNOVER_STOPPING_RULES


def plannable_identity(row: ShotRow, show_pattern: str = naming.DEFAULT_SHOW_PATTERN) -> ShotIdentity | None:
    """The identity to plan this row under, or None when the row owes nothing.

    A row is not planned when the editor skipped it, when it carries an error, which
    FR-6 says blocks the row but not the batch, or when it has no media and no chosen
    range, because then there is nothing to read. An HDRI or LDRI reads only its pre-render
    (user, 2026-10-30), so it owes something exactly when the pre-render is there.
    """
    if row.skipped or holding_errors(row):
        return None
    identity = effective_identity(row, show_pattern)
    if identity is not None and identity.is_hdri:
        return identity if row.hdri_render is not None else None
    if row.media is None or row.current is None:
        return None
    # A style frame is only ever on the stringout (QC-085).
    if identity is not None and identity.is_style_frame:
        return None
    return identity


def resolve_version(directory: Path, show_pattern: str = naming.DEFAULT_SHOW_PATTERN) -> int:
    """The highest version already delivered here, plus one. NAMING_SPEC section 4.

    Only names this tool writes are counted, so a stray file cannot inflate the version
    and a `.part` leftover can never be mistaken for a finished delivery.
    """
    if not directory.is_dir():
        return 1
    return naming.next_version([entry.name for entry in directory.iterdir()], show_pattern)


def plan_row(
    row: ShotRow,
    delivery_root: Path,
    version: int,
    show_pattern: str = naming.DEFAULT_SHOW_PATTERN,
    shot_color: clf.ShotColor = clf.DEFAULT_SHOT_COLOR,
) -> RowPlan:
    """The deliverables one row owes at `version`. Pure: it touches no filesystem."""
    shot = _shot(row, plannable_identity(row, show_pattern), delivery_root, version, shot_color)
    if shot is None:
        return RowPlan()
    identity = shot.identity
    if identity.is_hdri:
        plan = _hdri_plan(shot)
    elif identity.is_still:
        plan = _aux_plan(shot)
    elif identity.is_as_is:
        plan = _avidref_plan(shot)
    else:
        plan = RowPlan(jobs=[_picture_job(shot, kind, res) for kind, res in TYPE_TABLE[identity.kind]])
        audio = _audio_job(shot)
        if audio is not None:
            plan.jobs.append(audio)
    # The pattern goes with the job, because a worker verifying what it wrote reads the
    # names back (QC-102) and was reading them with the default (F23).
    plan.jobs = [replace(job, show_pattern=show_pattern) for job in plan.jobs]
    return plan


def plan_batch(
    batch: Batch,
    delivery_root: Path | None = None,
    show_pattern: str = naming.DEFAULT_SHOW_PATTERN,
) -> list[DeliverableJob]:
    """Plan every row of a batch and record the plan on the rows.

    One version is resolved per shot, from a single listing of that shot's delivery
    folder, and every row of that shot uses it, so the elements of one shot cannot
    disagree about their version. That holds for a stopped run's rows too
    (`_resumed_versions`).

    This replaces each row's deliverable list, which is why it runs immediately before a
    run rather than when a batch is opened: the state recorded against a row belongs to
    the version that produced it, not to the one about to be written.

    **The color session is not a parameter here.** The scan put it on the rows: the
    approved In/Out off the EDL and the grade off each event's AMF, so planning reads them
    off the model like every other field. A row with an error is held here and nowhere
    else; only a batch scope error refuses the run (`qc.must_fix`).
    """
    root = delivery_root or batch.delivery_root
    if root is None:
        raise ValueError("no delivery root: pass one, or set batch.delivery_root")

    held = held_turnovers(batch)
    planned: list[tuple[ShotRow, ShotIdentity, PriorState]] = []
    for row in batch.rows:
        identity = None if row.turnover_id in held else plannable_identity(row, show_pattern)
        if identity is None:
            _hold(row)
            continue
        _drop_obsolete(row)
        planned.append((row, identity, _prior_state(row)))

    resumed = _resumed_versions(planned)
    versions: dict[str, int] = {}
    jobs: list[DeliverableJob] = []
    for row, identity, state in planned:
        code = identity.shot_code
        if state == "failed":
            # Waiting for the editor to fix the cause and Re-scan the row (D11). What landed
            # stays recorded and QC-150 already names the output that did not.
            continue
        if state == "complete":
            _keep(row, _complete(row))
            continue
        if state == "pending" and code in resumed:
            # A stopped run: the rest of the row at the version it has (D11).
            plan = plan_row(row, root, resumed[code], show_pattern, clf.shot_color(row))
            waiting = {item.path for item in row.deliverables if item.status not in LANDED}
            plan.jobs = [job for job in plan.jobs if job.destination in waiting]
            _resume(row, plan)
            jobs.extend(plan.jobs)
            continue

        if code not in versions:
            versions[code] = resolve_version(naming.shot_dir(root, identity), show_pattern)
        version = versions[code]
        row.rerun = False

        plan = plan_row(row, root, version, show_pattern, clf.shot_color(row))
        if version > 1:
            plan.qc.append(
                QCResult(
                    "QC-060",
                    "warning",
                    "row",
                    f"{code} already has deliverables at v{version - 1:02d}; this run writes v{version:02d}",
                )
            )
        _record(row, plan)
        jobs.extend(plan.jobs)
    return jobs


def _resumed_versions(planned: list[tuple[ShotRow, ShotIdentity, PriorState]]) -> dict[str, int]:
    """The shots whose stopped rows finish at the version they have, and that version.

    **One shot folder writes one version per run** (NAMING_SPEC section 4: "a shot's
    deliverables never disagree"). A stopped row resumes at its own version only when
    nothing else of its shot needs a new one: no row of it is new or Re-scanned, and every
    stopped row of it stopped at the same version. Otherwise the whole shot, the stopped
    rows included, is planned at the next version the folder allows, and what the stopped
    run left at the old version stays where it is, as anything delivered before does
    (review, 2026-11-08; OQ-95).
    """
    pending: dict[str, set[int]] = {}
    fresh: set[str] = set()
    for row, identity, state in planned:
        if state == "pending":
            pending.setdefault(identity.shot_code, set()).add(row.deliverables[0].version)
        elif state == "new":
            fresh.add(identity.shot_code)
    return {code: found.pop() for code, found in pending.items() if code not in fresh and len(found) == 1}


OBSOLETE_KINDS = frozenset({"hdri"})
"""Deliverable kinds a saved batch may record and nothing plans any more.

`hdri` is an HDRI's EXR, or an LDRI's image, copied byte for byte until 0.5.53 (user,
2026-10-30: "Those exr files are delivered manually by Ben"). One that landed stays on the
row, because the tracker still names it (`exports`); one that never landed would wait for a
job no plan makes, and its row would never finish."""


def _drop_obsolete(row: ShotRow) -> None:
    """Forget what a saved batch planned that nothing plans now, unless it landed and is
    still there. One stat per landed obsolete deliverable, which only an old batch has."""
    row.deliverables = [
        item
        for item in row.deliverables
        if item.kind not in OBSOLETE_KINDS or (item.status in LANDED and item.path.exists())
    ]


LANDED = frozenset({"done", "exists"})
"""A deliverable that is on disk, verified, under its final name."""

PriorState = Literal["new", "complete", "pending", "failed"]


def _prior_state(row: ShotRow) -> PriorState:
    """What the last run left this row as, which decides what the next one does (D11, D12).

    **new**: nothing planned yet, or the editor Re-scanned it (user, 2026-09-25): plan it
    whole at the next version the delivery folder allows. **complete**: everything landed
    and is still there: skip it. **failed**: a check failed: wait for the editor's
    Re-scan. **pending**: some of it never ran, from a stopped run: finish it at the same
    version.

    One stat per deliverable, so a file deleted since is rendered again rather than
    reported as delivered, and one that landed after the batch was last saved is not
    rendered again (review, 2026-11-08): the version is then not free and the render
    refused it (QC-100), the row stuck until a Re-scan.
    """
    if row.rerun or not row.deliverables:
        return "new"
    for item in row.deliverables:
        if item.status in LANDED:
            if not item.path.exists():
                item.status = "planned"
        elif item.status != "failed":
            batchfile.landed_unrecorded(item)
    statuses = {item.status for item in row.deliverables}
    if "failed" in statuses:
        return "failed"
    if statuses <= LANDED:
        return "complete"
    return "pending"


def _complete(row: ShotRow) -> RowPlan:
    version = row.deliverables[0].version
    return RowPlan(
        qc=[
            QCResult(
                "QC-061",
                "info",
                "row",
                f"complete at v{version:02d}, so this run leaves it alone; right-click Re-scan "
                f"to write v{version + 1:02d}",
            )
        ]
    )


def _keep(row: ShotRow, plan: RowPlan) -> None:
    """Record a plan's QC on a row without touching what it already delivered."""
    row.qc = [result for result in row.qc if result.rule_id not in OWNED_RULES]
    row.qc.extend(plan.qc)


def _resume(row: ShotRow, plan: RowPlan) -> None:
    """Replace only the deliverables this plan re-renders, in their places in the list."""
    fresh = {job.destination: job.to_deliverable() for job in plan.jobs}
    row.deliverables = [fresh.get(item.path, item) for item in row.deliverables]
    _keep(row, plan)


def _hold(row: ShotRow) -> None:
    """A row that owes nothing this Run. **What landed stays recorded** (review, 2026-11-11):
    a delivered shot skipped, held by an error, or in a turnover held back for one Run is
    still delivered, and clearing its record made the Run after it write v02. A plan that
    never landed anything is dropped, so a skipped row lists nothing it will not write."""
    if any(item.status in LANDED for item in row.deliverables):
        _keep(row, RowPlan())
    else:
        _record(row, RowPlan())


def _record(row: ShotRow, plan: RowPlan) -> None:
    """Attach a plan to its row, replacing the results this module owns."""
    row.deliverables = [job.to_deliverable() for job in plan.jobs]
    row.delivered_range = row.current if plan.jobs else None
    row.qc = [result for result in row.qc if result.rule_id not in OWNED_RULES]
    row.qc.extend(plan.qc)


def _picture_job(shot: _Shot, kind: JobKind, res: Resolution) -> DeliverableJob:
    """A raw EXR sequence or a reference mp4. Both read the same source range."""
    name = (
        naming.raw_sequence_dir(shot.identity, res, shot.version)
        if kind == "raw_dir"
        else naming.ref_mp4(shot.identity, res, shot.version)
    )
    return DeliverableJob(
        kind=kind,
        source=shot.media.path,
        destination=shot.directory / name,
        version=shot.version,
        shot_code=shot.identity.shot_code,
        elem=shot.identity.elem,
        res=res,
        in_frame=shot.current.in_frame,
        out_frame=shot.current.out_frame,
        source_is_sequence=shot.media.is_sequence,
        audio_source=shot.audio if kind == "ref_mp4" else None,
        audio_start_frame=shot.audio_start if kind == "ref_mp4" else None,
        source_size=shot.media.resolution,
        rate=shot.media.rate,
        source_rate=shot.media.stated_rate or shot.media.rate,
        source_color_space=shot.media.color_space,
        source_color_range=shot.media.color_range,
        source_start_frame=shot.media.start_frame,
        shot_color=shot.color,
        hold_frames=_hold_frames(shot) if kind == "ref_mp4" else 0,
    )


def _hold_frames(shot: _Shot) -> int:
    """A frozen reference runs `FREEZE_HOLD_SECONDS` at the delivered rate; else nothing."""
    if not shot.freeze:
        return 0
    return FREEZE_HOLD_SECONDS * shot.media.rate.numerator // shot.media.rate.denominator


def _audio_source(row: ShotRow) -> Path | None:
    """The audio to deliver: the associated clip, or the picture's own track.

    COLOR_AND_FORMAT section 3 accepts both. A clip on the timeline's audio track wins,
    because that is the one the editor synced.

    **Only a plate has any** (user, 2026-09-23): a cp or el that carries sound anyway is
    delivered without it, so its reference mp4 is silent.
    """
    if row.identity is None or row.identity.kind not in AUDIO_TYPES or row.freeze:
        return None
    if row.audio_path is not None:
        return row.audio_path
    if row.media is not None and row.media.has_audio:
        return row.media.path
    return None


def _audio_job(shot: _Shot) -> DeliverableJob | None:
    """The wav a plate owes, when it has audio at all.

    A plate with none is QC-040, raised by the rule registry rather than here, because a
    missing deliverable is a fact about the row and not about the plan.
    """
    if shot.identity.kind not in AUDIO_TYPES or shot.audio is None:
        return None
    # The same range as the picture: the wav is cut to the EDL event and follows the
    # video's duration (user, 2026-09-23).
    return DeliverableJob(
        kind="audio",
        source=shot.audio,
        destination=shot.directory / naming.audio_wav(shot.identity, shot.version),
        version=shot.version,
        shot_code=shot.identity.shot_code,
        elem=shot.identity.elem,
        in_frame=shot.current.in_frame,
        out_frame=shot.current.out_frame,
        rate=shot.media.rate,
        source_rate=shot.media.stated_rate or shot.media.rate,
        source_start_frame=shot.media.start_frame,
        audio_start_frame=shot.audio_start,
    )


def _shot(
    row: ShotRow,
    identity: ShotIdentity | None,
    delivery_root: Path,
    version: int,
    shot_color: clf.ShotColor,
) -> _Shot | None:
    """The row narrowed to what the job builders read, or None when it owes nothing.

    **An HDRI or LDRI is its pre-render** (user, 2026-10-30): the render is its media, the
    render's whole length its range, and its color the one the stringout shows it in
    (`prerender_color`, user, 2026-10-27), or the display alone, which labels an ungraded one
    with no input transform and no cube. Everything else is its own media over its range.
    """
    if identity is None:
        return None
    if identity.is_hdri:
        render = row.hdri_render
        if render is None:
            return None
        media, current = render, InOut(render.start_frame, render.max_available_out)
        shot_color = prerender_color(row, shot_color) or clf.ShotColor(display=shot_color.display)
    else:
        if row.media is None or row.current is None:
            return None
        media, current = row.media, row.current
    return _Shot(
        identity=identity,
        media=media,
        current=current,
        directory=naming.shot_dir(delivery_root, identity),
        version=version,
        audio=_audio_source(row),
        color=shot_color,
        freeze=row.freeze,
        audio_start=row.approved.in_frame if row.audio_path is not None and row.approved else None,
    )


def _hdri_plan(shot: _Shot) -> RowPlan:
    """An HDRI or LDRI delivers its pre-render as an mp4, and only that (user, 2026-10-30:
    "Those exr files are delivered manually by Ben ... The scan should only check for the
    existance of the render files it needs to build the stringout and other mp4s"). The
    EXR, JPG or PNG is Ben's to deliver, before the tool runs or after. With no pre-render
    in the folder (QC-083) there is nothing to deliver, and `_shot` says so."""
    render = shot.media
    job = DeliverableJob(
        kind="hdri_ref",
        source=render.path,
        destination=shot.directory / naming.hdri_prerender_mp4(shot.identity, shot.version),
        version=shot.version,
        shot_code=shot.identity.shot_code,
        elem=naming.HDRI_ELEMENT,
        in_frame=shot.current.in_frame,
        out_frame=shot.current.out_frame,
        source_is_sequence=render.is_sequence,
        source_size=render.resolution,
        rate=render.rate,
        source_color_space=render.color_space,
        source_color_range=render.color_range,
        source_start_frame=render.start_frame,
        shot_color=shot.color,
    )
    return RowPlan(jobs=[job])


def prerender_color(row: ShotRow, shot_color: clf.ShotColor) -> clf.ShotColor | None:
    """How an HDRI's pre-render is seen, on the stringout and delivered: the HDRI's grade over
    linear Rec.709 (QC-083). None, the pre-render as it is, for an LDRI (user, 2026-10-08) or
    when the pre-render is on the timeline and its AMF carries no grade (QC-009)."""
    ldri = naming.hdri_kind(row.csv_shot_type) == naming.LDRI_KIND
    on_timeline = Path(row.clip_name).suffix.lower() in media.VIDEO_EXTENSIONS
    if ldri or (on_timeline and not clf.has_grade(row)):
        return None
    return replace(shot_color, source_encoding=color.HDRI_RENDER_ENCODING)


def _avidref_plan(shot: _Shot) -> RowPlan:
    """An Avid reference, never an EXR (user, 2026-10-22), and a measurement or a recon the
    same way (user, 2026-10-27). Its color is baked in, or it is never color corrected, so
    nothing is graded. A movie (an mp4, a `.mov` pre-render, or an image sequence) is encoded to an
    mp4 over its cut at 24, the size it is; a held still, one image file, is copied byte for
    byte when it is a JPG or PNG and otherwise becomes a JPG. No audio: only a plate
    delivers any."""
    source = shot.media
    extension = source.path.suffix.lower()
    movie = source.is_sequence or extension in media.VIDEO_EXTENSIONS
    if movie:
        suffix = ".mp4"
    elif extension in naming.AS_IS_STILL_EXTENSIONS:
        suffix = source.path.suffix
    else:
        suffix = ".jpg"
    first = shot.current.in_frame
    return RowPlan(
        jobs=[
            DeliverableJob(
                kind="avidref",
                source=source.path,
                destination=shot.directory / naming.as_is_file(shot.identity, shot.version, suffix),
                version=shot.version,
                shot_code=shot.identity.shot_code,
                elem=shot.identity.elem,
                in_frame=first,
                out_frame=shot.current.out_frame if movie else first,
                source_is_sequence=source.is_sequence,
                source_size=source.resolution,
                rate=source.rate,
                source_color_space=source.color_space,
                source_color_range=source.color_range,
                source_start_frame=source.start_frame,
                # The display only, which labels the mp4; no grade and no input transform.
                shot_color=clf.ShotColor(display=shot.color.display),
            )
        ]
    )


def _aux_plan(shot: _Shot) -> RowPlan:
    """A reference still delivers one 4k EXR and nothing else. NAMING_SPEC section 2.

    Only the clip's In frame is used, which is what QC-055 reports when the clip holds
    more than one. That is now the normal case rather than an oddity: in the real sample
    a reference still is one timeline frame inside a 49-frame file.

    A graded still carries its whole color and is delivered like a plate, graded and display
    referred (user, 2026-12-01: "If the stills have been graded, yes"). An ungraded one
    carries its input transform alone and stays linear ACEScg.
    """
    first = shot.current.in_frame
    still_color = (
        shot.color
        if shot.color.graded
        else clf.ShotColor(
            source_encoding=shot.color.source_encoding,
            source_encoding_origin=shot.color.source_encoding_origin,
            csv_input_color_space=shot.color.csv_input_color_space,
        )
    )
    return RowPlan(
        jobs=[
            DeliverableJob(
                kind="aux_still",
                source=shot.media.path,
                destination=shot.directory / naming.aux_still_exr(shot.identity, shot.version),
                version=shot.version,
                shot_code=shot.identity.shot_code,
                elem=shot.identity.elem,
                res="4k",
                in_frame=first,
                out_frame=first,
                source_is_sequence=shot.media.is_sequence,
                source_size=shot.media.resolution,
                rate=shot.media.rate,
                source_color_space=shot.media.color_space,
                source_color_range=shot.media.color_range,
                source_start_frame=shot.media.start_frame,
                shot_color=still_color,
            )
        ]
    )
