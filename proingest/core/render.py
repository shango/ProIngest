"""Producing one deliverable from one job.

Nothing here decides what to write or what to call it: the planner settled both. This
module is the execution half, and its one invariant is that a deliverable either
exists complete and verified, or does not exist at all.

**Every job writes to `job.temp`, is verified there, and is renamed onto
`job.destination` only when it passes** (D11, F11). That is the `.part` path the job
already carries, a folder for a sequence and a file for everything else. A crash, a full
disk, a killed worker or a failed check therefore leaves a `.part` or nothing, and never
a file that looks finished. `resolve_version` in the planner ignores
`.part` names for the same reason, so a leftover cannot inflate the next version
either.

The per-frame xxhash64 recorded here is what QC-106 checks a delivered sequence
against. It is a digest of the written file, not of the pixels: DWAA is lossy, so a
frame does not read back byte-identical to what went in, but the encoder is
deterministic, which makes the file hash stable across a re-render of the same pixels.

The reference mp4 is the one deliverable this module does not build frame by frame.
It hands the source to ffmpeg and lets x264 read it directly, so there is no progress
between its start and its finish, and a cancelled run waits for an encode already in
flight rather than stopping it. The stringout is not here at all; it is M6.

**Color is where the two split.** COLOR_AND_FORMAT section 1 branches after the shot's
CLF, and so does this module: the plate branch builds one OCIO processor per job and
applies it to every frame on its way to an EXR, and the view branch bakes the same chain
plus the ACES output transform into a `.cube` that ffmpeg applies as it encodes. Neither
branch decides anything about color. What to apply arrives on the job as a
`clf.ShotColor`, which is a color space name, the AMF's looks as names and CLF paths,
and a display and view, because that is what survives the pickle into a worker process.
"""

from __future__ import annotations

import logging
import multiprocessing
import os
import shutil
import signal
import sys
import tempfile
import threading
from collections.abc import Callable, Generator, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass, replace
from multiprocessing.queues import Queue as MPQueue
from multiprocessing.synchronize import Event as EventType
from pathlib import Path
from typing import Any, Literal

import numpy as np
import numpy.typing as npt
import PyOpenColorIO as ocio

from proingest.core import atomic, color, colorfacts, exr, ffmpeg, frames, logsetup, media, naming, qc, resize
from proingest.core.models import DEFAULT_WORKERS, Batch, Deliverable, QCResult
from proingest.core.planner import DeliverableJob

log = logging.getLogger(__name__)

"""Byte copies under a delivery name. NAMING_SPEC section 2."""

WAV_SUFFIX = qc.WAV_SUFFIX

EXR_SUFFIX = qc.EXR_SUFFIX

file_digest = qc.file_digest
"""Moved to `qc.py` with the phase B checks that compare against it. Same function."""


class RenderError(RuntimeError):
    """The job could not be produced. Nothing is left at the destination."""


class RenderCancelled(RuntimeError):
    """The run was cancelled while this job was in flight.

    Deliberately not a RenderError: a cancelled job did not fail, it was never
    finished, and it should not be reported as a defect in the source or the plan.
    """


def render_job(
    job: DeliverableJob,
    on_frame: Callable[[int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
    landed_ok: bool = False,
) -> Deliverable:
    """Produce one deliverable and return the record of what was written.

    The color chain comes off `job.shot_color`, which the planner resolved from the
    color session. A job with no session carries the default, which renders the same
    plate ungraded rather than refusing: QC-008 is what stops a run that needs a grade
    and has none, and it is a rule about the batch rather than about this frame.

    `on_frame` is called with the running frame count, and `cancelled` is checked
    between frames. Both are plain callables rather than a queue and an event, so
    this stays free of multiprocessing and both hooks are testable synchronously;
    `execute` is what wraps the real queue and event around them.

    On any failure the temp is discarded and the exception propagates, so the caller
    sees the real reason and the destination stays absent. That includes the checks and
    the rename: a rename refused while Drive syncs (Windows' "Access is denied") is a
    failure like any other, not a multi-gigabyte `.part` left behind (review, 2026-11-08).

    `landed_ok` is for a job run again after its worker died (`execute`): a destination
    already there may be this job's own, renamed before the worker was killed and its
    result lost with it. It is accepted when it passes the same checks, and refused as
    before when it does not (`_accept_landed`).
    """
    deliverable = job.to_deliverable()
    if cancelled is not None and cancelled():
        raise RenderCancelled(f"{job.name} was cancelled before it started")
    if landed_ok and job.destination.exists():
        return _accept_landed(job, deliverable)
    # A retried job's `.part` may still be held by the ffmpeg of the worker that died.
    _prepare(job, atomic.LONG_PATIENCE if landed_ok else None)
    try:
        _produce(job, deliverable, on_frame, cancelled)
        # Verified where it was written, under the name it will have: a deliverable that
        # fails a check never takes its final name, even for the moment between the rename
        # and the check (F11).
        at_temp = replace(job, destination=job.temp, display_name=job.name)
        deliverable.qc.extend(qc.run_phase_b(at_temp, deliverable))
        if any(result.severity == "error" for result in deliverable.qc):
            _discard_quietly(job.temp)
            deliverable.status = "failed"
            log.warning("%s failed post-render QC and was not delivered", job.name)
            return deliverable
        _patiently(lambda: job.temp.replace(job.destination))
    except ffmpeg.FFmpegError as exc:
        # One exception type out of here, so a worker pool has one thing to catch.
        _discard_quietly(job.temp)
        raise RenderError(f"{job.name}: {exc}") from exc
    except BaseException:
        # BaseException, not Exception: a cancelled worker must still clean up.
        _discard_quietly(job.temp)
        raise

    deliverable.status = "done"
    log.info("wrote %s", job.destination)
    return deliverable


def _produce(
    job: DeliverableJob,
    deliverable: Deliverable,
    on_frame: Callable[[int], None] | None,
    cancelled: Callable[[], bool] | None,
) -> None:
    """Write the job to its temp, by kind."""
    if job.kind == "raw_dir":
        _render_sequence(job, deliverable, on_frame, cancelled)
    elif job.kind == "aux_still":
        _render_still(job, deliverable)
    elif job.kind == "audio":
        _render_audio(job, deliverable)
    elif job.kind in ("ref_mp4", "hdri_ref"):
        _render_reference(job, deliverable)
    elif job.kind == "avidref":
        _deliver_avidref(job, deliverable)
    else:
        raise RenderError(f"no renderer for a {job.kind} job")


# --- The atomic envelope every kind shares. ---


def _prepare(job: DeliverableJob, patience: tuple[float, ...] | None = None) -> None:
    """Make the shot folder, refuse an occupied destination, clear a stale temp.

    A destination that already exists means the version the planner resolved is not
    actually free, which is a bug or a concurrent run rather than something to
    overwrite: a delivered frame is not ours to replace.

    A stale temp that will not go (a file Drive or a virus scanner holds open) is a
    failure that says so, rather than the bare `FileExistsError` the sequence's `mkdir`
    would raise over the leftover.
    """
    job.destination.parent.mkdir(parents=True, exist_ok=True)
    if job.destination.exists():
        raise RenderError(f"{job.destination} already exists; the planned version is not free")
    try:
        _discard(job.temp, patience)
    except OSError as exc:
        raise RenderError(f"{job.temp} is left from an earlier run and could not be removed: {exc}") from exc


def _accept_landed(job: DeliverableJob, deliverable: Deliverable) -> Deliverable:
    """A destination this job's first attempt may have renamed into place before its worker
    died. Recorded from the file and put through the checks a fresh render would get; one
    that fails them is not ours to take, nor to delete, and is refused as `_prepare` would."""
    if job.kind == "raw_dir":
        frames_on_disk = sorted(job.destination.glob(f"*{EXR_SUFFIX}"))
        deliverable.frame_checksums = [file_digest(path) for path in frames_on_disk]
        deliverable.size = sum(path.stat().st_size for path in frames_on_disk)
        deliverable.frame_count = len(frames_on_disk)
    else:
        _record_file(deliverable, job.destination)
        still = job.kind == "aux_still" or (
            job.kind == "avidref" and job.destination.suffix.lower() != ".mp4"
        )
        deliverable.frame_count = 1 if still else job.written_frames
    deliverable.qc.extend(qc.run_phase_b(job, deliverable))
    if any(result.severity == "error" for result in deliverable.qc):
        raise RenderError(f"{job.destination} already exists and is not this job's finished delivery")
    deliverable.status = "done"
    log.info("%s was already delivered before its worker stopped; kept", job.destination)
    return deliverable


_patiently = atomic.patiently
"""Rename or remove, waiting out a Windows hold (`core/atomic.py`)."""


def _discard(temp: Path, patience: tuple[float, ...] | None = None) -> None:
    """Remove a temp, file or folder, whether it is finished or half written. Raises
    `OSError` when it cannot, so a leftover is never mistaken for a clean slate."""
    if temp.is_dir():
        _patiently(lambda: shutil.rmtree(temp), patience)
    elif temp.exists():
        _patiently(lambda: temp.unlink(missing_ok=True), patience)


def _discard_quietly(temp: Path) -> None:
    """`_discard` on the way out of a failure, which must not hide the failure's own reason.
    What it cannot remove is logged, and the next attempt's `_prepare` tries again."""
    try:
        _discard(temp)
    except OSError as exc:
        log.warning("could not remove %s: %s", temp, exc)


def _record_file(deliverable: Deliverable, path: Path) -> None:
    deliverable.checksum = file_digest(path)
    deliverable.size = path.stat().st_size


def _copy_file(job: DeliverableJob, deliverable: Deliverable) -> None:
    """An Avid reference's JPG or PNG as it is, byte for byte, to the temp the envelope renames
    (user, 2026-10-22)."""
    shutil.copyfile(job.source, job.temp)
    _record_file(deliverable, job.temp)
    deliverable.frame_count = 1


def _deliver_avidref(job: DeliverableJob, deliverable: Deliverable) -> None:
    """An Avid reference as it is, never an EXR (user, 2026-10-22): an mp4 encoded with no
    color transform, a JPG or PNG copied, or another still written as a JPG."""
    suffix = job.destination.suffix.lower()
    if suffix == ".mp4":
        _render_reference(job, deliverable)
    elif suffix == job.source.suffix.lower():
        _copy_file(job, deliverable)
    else:
        source = media.printf_pattern_for(job.source) if job.source_is_sequence else str(job.source)
        frame = job.in_frame if job.in_frame is not None else job.source_start_frame
        ffmpeg.write_still_jpg(source, job.temp, frame, job.source_is_sequence)
        _record_file(deliverable, job.temp)
        deliverable.frame_count = 1


# --- Raw EXR delivery. COLOR_AND_FORMAT sections 3 and 7. ---


@dataclass(frozen=True)
class _PlateBranch:
    """The shot's plate chain, built once per job and applied to every frame.

    Building a processor is expensive and applying it is not, which is why this is
    resolved at the top of a job rather than inside the frame loop.
    """

    cpu: ocio.CPUProcessor

    def apply(self, pixels: npt.NDArray[np.float32]) -> npt.NDArray[np.float32]:
        """One decoded frame, transformed through the job's chain.

        In place when the frame is already contiguous float32 RGB, which is what both
        sources yield: a 4k frame is 95 MB and the branch holds one at a time.

        **Alpha does not go through the chain.** It is coverage rather than color, and
        a transform applied to it would make an edge that was already correct wrong in
        a way that only shows up over a comp.
        """
        rgb = np.ascontiguousarray(pixels[..., :3], dtype=np.float32)
        color.apply(rgb, self.cpu)
        if pixels.shape[2] == 3:
            return rgb
        alpha = np.asarray(pixels[..., 3:], dtype=np.float32)
        return np.concatenate((rgb, alpha), axis=-1)


def _display_referred(job: DeliverableJob) -> bool:
    """Whether the job's EXR ends at the AMF's display: a plate (user, 2026-11-06) and a
    graded reference still (user, 2026-12-01). An ungraded still stays linear ACEScg."""
    return job.kind == "raw_dir" or (job.kind == "aux_still" and job.shot_color.graded)


def _plate_branch(job: DeliverableJob) -> _PlateBranch:
    """Resolve the job's color: compose the chain and build the processor."""
    shot_color = job.shot_color
    chain = shot_color.view_transforms() if _display_referred(job) else shot_color.plate_transforms()
    return _PlateBranch(cpu=color.processor(*chain))


def _render_sequence(
    job: DeliverableJob,
    deliverable: Deliverable,
    on_frame: Callable[[int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> None:
    """Write every frame of the range into the temp folder, hashing as it goes.

    The frame boundary is where a run is interrupted. Checking between frames rather
    than mid-frame means a cancelled job never leaves a half written EXR, and the
    temp is discarded anyway on the way out.
    """
    job.temp.mkdir(parents=True)
    written = 0
    graded = _plate_branch(job)
    stream = _source_pixels(job)
    try:
        # The stream is first so that it is asked for one frame past the plan and gets
        # to finish: a decode that ends on its own checks ffmpeg's exit code, one that
        # is closed part way through is killed and its exit code is never read.
        for pixels, output_frame in zip(stream, job.output_frames(), strict=False):
            path = job.frame_path(output_frame, temp=True)
            delivered = graded.apply(pixels)
            if written == 0:
                _describe(job, deliverable, delivered, output_frame)
            _write_frame(job, path, _letterbox(job, delivered), output_frame)
            deliverable.frame_checksums.append(file_digest(path))
            deliverable.size += path.stat().st_size
            written += 1
            if on_frame is not None:
                on_frame(written)
            if cancelled is not None and cancelled():
                raise RenderCancelled(f"{job.name} cancelled after {written} frames")
    finally:
        # Closing rather than letting it fall out of scope: the decode owns an ffmpeg
        # process, and a short read must not leave it running until the next collection.
        stream.close()

    if written != job.frame_count:
        raise RenderError(f"{job.name} wanted {job.frame_count} frames and the source gave {written}")
    deliverable.frame_count = written


def _render_still(job: DeliverableJob, deliverable: Deliverable) -> None:
    """One EXR from one source frame. An aux still is a file, not a folder."""
    graded = _plate_branch(job)
    stream = _source_pixels(job)
    try:
        pixels = next(stream, None)
    finally:
        stream.close()
    if pixels is None:
        raise RenderError(f"{job.name}: the source gave no frame at {job.in_frame}")
    output_frame = next(iter(job.output_frames()))
    delivered = graded.apply(pixels)
    _describe(job, deliverable, delivered, output_frame)
    _write_frame(job, job.temp, _letterbox(job, delivered), output_frame)
    _record_file(deliverable, job.temp)
    deliverable.frame_count = 1


def _describe(
    job: DeliverableJob, deliverable: Deliverable, delivered: npt.NDArray[np.float32], frame: int
) -> None:
    """The first delivered frame of a plate or a graded still, described for Ask
    (ASSISTANT_PLAN 6.8): display code values, so only a job that ends at the display."""
    if _display_referred(job):
        deliverable.picture = colorfacts.picture_facts(frame, colorfacts.sample(delivered))


def _letterbox(job: DeliverableJob, pixels: npt.NDArray[np.float32]) -> npt.NDArray[np.float32]:
    """The graded frame on the target canvas. After the chain, so the bars are black."""
    target = job.target_size
    return pixels if target is None else resize.letterbox(pixels, target)


def _write_frame(
    job: DeliverableJob,
    path: Path,
    pixels: npt.NDArray[Any],
    output_frame: int,
) -> None:
    exr.write_frame(
        path,
        pixels,
        timecode_frames=job.timecode_for(output_frame),
        fps=job.rate.as_float() if job.rate else 24.0,
        shot_color=job.shot_color,
        display_referred=_display_referred(job),
    )


def source_frame(job: DeliverableJob, output_frame: int) -> npt.NDArray[np.float32]:
    """One output frame's source pixels, decoded as the render decodes them, before any color:
    what `inspect_frame` measures a grade against (ASSISTANT_PLAN 6.8)."""
    at = job.source_frame(output_frame)
    stream = _source_pixels(replace(job, in_frame=at, out_frame=at))
    try:
        pixels = next(stream, None)
    finally:
        stream.close()
    if pixels is None:
        raise RenderError(f"{job.name}: the source gave no frame at {at}")
    return pixels


def _source_pixels(job: DeliverableJob) -> Generator[npt.NDArray[np.float32], None, None]:
    """The job's source frames, at the target size, in output order.

    Two branches, which COLOR_AND_FORMAT section 7 keeps apart deliberately. An EXR
    sequence is read with the OpenEXR bindings and resampled in numpy, because
    ffmpeg's scaler clamps float to 0-1 and would flatten a scene linear highlight.
    Everything else decodes through ffmpeg, which scales with the same Lanczos filter
    (OQ-7 measured the two against each other).
    """
    if job.in_frame is None or job.out_frame is None:
        raise RenderError(f"{job.name} has no frame range")

    if not job.source_is_sequence and job.source.suffix.lower() == EXR_SUFFIX:
        # A single EXR (a mirror ball, a grey ball) is read as a sequence's frames are:
        # through ffmpeg its values above 1.0 came out clamped, or zero when it was not
        # resized (review, 2026-11-11, ffmpeg 6.1).
        still = _fit(exr.read_pixels(job.source), job.fitted_size)
        for _ in job.output_frames():
            yield still
        return

    if job.source_is_sequence and job.source.suffix.lower() == EXR_SUFFIX:
        for output_frame in job.output_frames():
            frame_path = media.frame_path_for(job.source, job.source_frame(output_frame))
            if not frame_path.is_file():
                raise RenderError(f"{job.name}: source frame {frame_path} is missing")
            yield _fit(exr.read_pixels(frame_path), job.fitted_size)
        return

    if job.source_size is None:
        raise RenderError(f"{job.name} has no source resolution, so the decode cannot be sized")
    source = media.printf_pattern_for(job.source) if job.source_is_sequence else str(job.source)
    # Only ask ffmpeg to scale when the size actually changes: a 4k pass from a 4k
    # source should not run the source through a resampler at all.
    scale = job.fitted_size if job.fitted_size != job.source_size else None
    yield from ffmpeg.decode_frames(
        source,
        job.source_size,
        job.in_frame,
        job.out_frame,
        is_sequence=job.source_is_sequence,
        target_size=scale,
        color_space=job.source_color_space,
        color_range=job.source_color_range,
    )


def _fit(pixels: npt.NDArray[np.float32], target: tuple[int, int] | None) -> npt.NDArray[np.float32]:
    """Resample to the target, or pass the frame through when it is already there."""
    if target is None or pixels.shape[:2] == (target[1], target[0]):
        return pixels
    return resize.lanczos_resize(pixels, target[0], target[1])


# --- Reference mp4. COLOR_AND_FORMAT sections 1 and 3. ---

LUT_SUFFIX = ".cube"

LUT_TEMP_PREFIX = "proingest-lut-"
"""The viewing LUT's folder, on the system temp volume rather than the delivery root."""


def _render_reference(job: DeliverableJob, deliverable: Deliverable) -> None:
    """Encode the delivered range to a reference mp4, audio included when there is any.

    One ffmpeg pass reading the source itself, rather than the decode-and-write loop
    the raw path uses. x264 needs every frame anyway, so pulling them into this process
    first would copy 95 MB a frame across a pipe to hand straight back.

    The consequence is that this is the only job kind with no per-frame progress and no
    mid-job cancellation: ffmpeg is running, and the job is over when it returns.

    **The whole view branch goes in as one baked cube**, because ffmpeg has no OCIO
    filter and the encode has to stay a single pass. The cube is written for this job
    alone and deleted with the temp folder: it is not a deliverable, and the two
    reference jobs of one shot each bake their own rather than sharing one, which costs
    35937 samples through a processor and saves a lifetime nobody would own.
    """
    if job.in_frame is None or job.out_frame is None:
        raise RenderError(f"{job.name} has no frame range")
    if job.rate is None:
        raise RenderError(f"{job.name} has no frame rate, so the reference would play wrong")

    source = media.printf_pattern_for(job.source) if job.source_is_sequence else str(job.source)
    # Same rule as the raw path: only scale when the size actually changes, so a 4k
    # reference off a 4k source never touches a resampler.
    scale = job.fitted_size if job.fitted_size != job.source_size else None
    with tempfile.TemporaryDirectory(prefix=LUT_TEMP_PREFIX) as folder:
        ffmpeg.encode_reference(
            source,
            job.temp,
            job.in_frame,
            job.out_frame,
            is_sequence=job.source_is_sequence,
            rate=f"{job.rate.numerator}/{job.rate.denominator}",
            target_size=scale,
            # An Avid reference's color is baked in (user, 2026-10-22): no cube at all. A
            # linear source, a pre-render or a CG plate, has its cube behind a shaper.
            lut=_view_lut(job, Path(folder)) if _graded(job) else None,
            shaper=color.shaper_lut(Path(folder) / f"shaper{LUT_SUFFIX}") if _shaped(job) else None,
            audio=job.audio_source,
            audio_skip=_audio_skip(job),
            audio_tempo=_audio_tempo(job),
            timecode=_start_timecode(job),
            color_space=job.source_color_space,
            color_range=job.source_color_range,
            canvas=_canvas(job),
            hold=job.hold_frames,
            display=job.shot_color.display or ffmpeg.DEFAULT_DISPLAY,
        )
    if not job.temp.is_file():
        raise RenderError(f"{job.name}: the encode reported success and wrote nothing")

    # ffmpeg exits 0 when the source runs out before the range does: asked for 100
    # frames of a 4 frame plate it writes 4 and says nothing. The raw path catches the
    # same case by counting what it wrote, and a short reference recorded as done is
    # exactly the delivery this module exists to prevent.
    written = ffmpeg.container_frame_count(job.temp)
    if written != job.written_frames:
        raise RenderError(f"{job.name} wanted {job.written_frames} frames and the encode wrote {written}")
    _record_file(deliverable, job.temp)
    deliverable.frame_count = written


def _canvas(job: DeliverableJob) -> tuple[int, int] | None:
    """The size the picture is padded onto, or None when it already fills the frame.

    A deliverable size letterboxes a source of another shape (F9). A reference kept at its
    source's size, an Avid reference or a pre-render, is padded to the next even size, one
    black column or row on the right or bottom: x264 refuses an odd 4:2:0 frame, and a
    1919x1080 screen recording is an Avid reference that failed (review, 2026-11-08).
    Padded rather than cropped, because no picture is ever cropped (section 4).
    """
    if job.target_size is not None:
        return job.target_size if job.fitted_size != job.target_size else None
    if job.source_size is None:
        return None
    width, height = job.source_size
    even = (width + width % 2, height + height % 2)
    return even if even != job.source_size else None


def _graded(job: DeliverableJob) -> bool:
    """A reference, or a pre-render the HDRI's grade is seen through (`planner.prerender_color`)."""
    return job.kind == "ref_mp4" or (job.kind == "hdri_ref" and job.shot_color.source_encoding is not None)


def _shaped(job: DeliverableJob) -> bool:
    """A graded reference from a scene linear source: a pre-render, or a plate whose AMF reads
    it as ACES2065-1, ACEScg or Linear Rec.709. A 33 point cube spread over linear 0..1 puts one
    sample in the darkest 3%, so its cube goes behind the shaper (review, 2026-11-08)."""
    encoding = job.shot_color.source_encoding
    return _graded(job) and encoding is not None and color.is_scene_linear(encoding)


def _view_lut(job: DeliverableJob, folder: Path) -> Path:
    """Bake this job's view branch into `folder`, named after the deliverable.

    **Not under `job.temp`**, which is the one place the atomic envelope guarantees is
    cleaned but also sits in the delivery folder: that folder is a Google Drive mount
    (OQ-25), and a megabyte of LUT written there is a megabyte synced up and back for a
    file whose life is one encode. The name still carries the deliverable's, so the
    ffmpeg command this module logs verbatim says which shot the cube belonged to.
    """
    shot_color = job.shot_color
    transforms = shot_color.view_transforms()
    return color.view_lut(folder / f"{job.destination.stem}{LUT_SUFFIX}", *transforms, shaped=_shaped(job))


def _audio_skip(job: DeliverableJob) -> float:
    """Seconds of audio to drop so the sound stays with the picture.

    The wav covers the whole clip and the picture may be a trimmed range of it, so
    without this a shot the editor trimmed in delivers a reference whose sound runs
    ahead of it by the length of the trim. Computed from integer frames and converted
    only here, at the ffmpeg boundary.

    The audio starts where the picture starts and ends where it ends, cut point to cut
    point, confirmed by the user 2026-09-11. OQ-27. That also means the wav does not
    extend past the delivered range, so a shot extended into the handles outruns it; see
    the `apad` note in `ffmpeg.encode_command` for why that does not truncate the picture.

    **A separate wav covers only the cut** (user, 2026-11-11: "Only the cut on the
    timeline"), so it is counted from the cut's In (`audio_start_frame`), not the file's
    first frame: a picture trimmed in skips the trim, and one extended before the cut is
    negative, the sound starting that much late (leading silence). The picture's own track
    covers the whole file and is counted from its first frame, as before.
    """
    if job.in_frame is None or (job.kind == "ref_mp4" and job.audio_source is None):
        return 0.0
    rate = job.source_rate or job.rate
    if rate is None:
        return 0.0
    start = job.audio_start_frame if job.audio_start_frame is not None else job.source_start_frame
    offset = job.in_frame - start
    if job.audio_start_frame is None:
        offset = max(0, offset)
    # At the source's own rate, because that is the rate its sound was recorded against.
    return offset * rate.denominator / rate.numerator


def _audio_tempo(job: DeliverableJob) -> float:
    """How much faster the sound plays so it follows the picture played at 24.

    1.001 for the shooters' 24000/1001 files, 1.0 for a file already at 24. D2 of
    `docs/REVIEW_2026-09-23.md`: the picture is delivered frame for frame at 24, so it
    runs 0.1% faster than it was shot, and the sound does too or it drifts off it.
    """
    if job.rate is None or job.source_rate is None:
        return 1.0
    return (job.rate.numerator * job.source_rate.denominator) / (
        job.rate.denominator * job.source_rate.numerator
    )


def _start_timecode(job: DeliverableJob) -> str | None:
    """The reference's own timecode: its first frame's number, 1001, as the EXRs carry.

    So a reference starts at `00:00:41:17` at 24, and Resolve reads its first frame as
    frame 1001, whatever the camera said (user, 2026-09-25).
    """
    if job.rate is None:
        return None
    return frames.frames_to_timecode(job.timecode_for(naming.FIRST_OUTPUT_FRAME), job.rate.as_float())


# --- Audio and byte copies. ---


def _render_audio(job: DeliverableJob, deliverable: Deliverable) -> None:
    """A wav is copied byte for byte; audio inside a container is extracted.

    Copying rather than re-encoding is the point: a delivered wav that came in as a
    wav has the same checksum as the source, which is what QC-120 compares.
    """
    if job.in_frame is None or job.rate is None:
        if job.source.suffix.lower() == WAV_SUFFIX:
            shutil.copyfile(job.source, job.temp)
        else:
            ffmpeg.extract_audio(job.source, job.temp)
    else:
        ffmpeg.extract_audio(
            job.source,
            job.temp,
            skip=_audio_skip(job),
            tempo=_audio_tempo(job),
            duration=job.frame_count * job.rate.denominator / job.rate.numerator,
        )
    if not job.temp.is_file():
        raise RenderError(f"{job.name}: no audio was produced from {job.source}")
    _record_file(deliverable, job.temp)


# --- Running a batch of jobs. ARCHITECTURE.md "Concurrency". ---

ProgressState = Literal["started", "frame", "done", "failed", "cancelled"]

RENDER_FAILED = qc.RENDER_FAILED
"""The render did not complete. Every other QC-1xx is NA when this one fails."""


_DRAIN_TIMEOUT = 5.0


@dataclass(frozen=True)
class Progress:
    """One message from a worker. Picklable, because it crosses a process boundary."""

    name: str
    state: ProgressState
    frames_done: int = 0
    frames_total: int = 0
    message: str = ""

    @property
    def fraction(self) -> float:
        """0.0 to 1.0, and 0.0 rather than a division error for a job with no frames."""
        if self.frames_total <= 0:
            return 0.0
        return min(1.0, self.frames_done / self.frames_total)


# Set once per worker process by the pool initializer. A module global rather than an
# argument because a multiprocessing Queue cannot be pickled through a task submission;
# it can only be handed over at process creation, which is what initargs does.
_QUEUE: MPQueue[Progress | None] | None = None
_CANCEL: EventType | None = None

_JOB_SHOT = ""
"""The shot the job in flight belongs to, stamped onto every record this worker makes.

A module global because a worker runs one job at a time and the logging calls it wants
stamped are five modules down, in `ffmpeg.run` and friends, which know about a command
line and nothing else. FR-13's panel filters by row, so a command line that cannot say
which row it was run for is a line the filter has to throw away.
"""


class _ShotFilter(logging.Filter):
    """Stamp `record.shot` on the way out of a worker. Never filters anything out.

    It goes on the **handler** rather than on the root logger. A logger's filters run
    only for records logged through that logger, and every record worth stamping is
    made by `proingest.core.ffmpeg` and merely propagates to the root; a handler's
    filters run for everything the handler is given.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        setattr(record, logsetup.SHOT_FIELD, _JOB_SHOT)
        return True


def _worker_init(
    queue: MPQueue[Progress | None],
    cancel: EventType,
    log_queue: MPQueue[logging.LogRecord | None],
    log_level: int,
    ffmpeg_override: Path | None,
    reference_crf: int,
    exr_compression_level: float,
) -> None:
    global _QUEUE, _CANCEL
    _QUEUE, _CANCEL = queue, cancel
    # Stop reaches the ffmpeg this worker is waiting on, not only the frame loop.
    ffmpeg.set_cancel(cancel.is_set)
    if sys.platform != "win32":
        # A pool that loses one worker terminates the rest, and their ffmpeg children
        # would go on writing the `.part`s the retry clears (review, 2026-11-11). Windows
        # runs no handler on terminate; its children die with their job instead.
        signal.signal(signal.SIGTERM, _on_terminate)
    logsetup.install_worker_handler(log_queue, log_level).addFilter(_ShotFilter())
    ffmpeg.set_override(ffmpeg_override)
    ffmpeg.set_reference_crf(reference_crf)
    exr.set_compression_level(exr_compression_level)


def _on_terminate(signum: int, frame: object) -> None:
    ffmpeg.kill_children()
    os._exit(128 + signum)


def _publish(message: Progress) -> None:
    """Send progress, or do nothing when there is no pool. Never raises."""
    if _QUEUE is not None:
        _QUEUE.put(message)


def _worker(job: DeliverableJob, landed_ok: bool = False) -> Deliverable:
    """Run one job in a worker process. Always returns a record, never raises.

    A failure comes back as a `failed` Deliverable carrying QC-100, so one job going
    wrong is a result the run reports rather than an exception that stops the rest.
    One that failed its own checks is published as failed too, not as done: the row shows
    the message until `apply_results`, and it must not read as written (review, 2026-11-08).
    """

    def on_frame(done: int) -> None:
        _publish(Progress(job.name, "frame", done, job.frame_count))

    def cancelled() -> bool:
        return _CANCEL is not None and _CANCEL.is_set()

    global _JOB_SHOT
    _JOB_SHOT = job.shot_code
    _publish(Progress(job.name, "started", 0, job.frame_count))
    try:
        deliverable = render_job(job, on_frame=on_frame, cancelled=cancelled, landed_ok=landed_ok)
    except Exception as exc:
        if not (isinstance(exc, RenderCancelled) or cancelled()):
            return _failed(job, exc)
        # Stop killed the child it was waiting on, or the frame loop saw it: not a failure.
        skipped = job.to_deliverable()
        skipped.status = "skipped"
        _publish(Progress(job.name, "cancelled", 0, job.frame_count))
        return skipped

    if deliverable.status == "failed":
        reason = next((result.message for result in deliverable.qc if result.severity == "error"), "")
        _publish(Progress(job.name, "failed", 0, job.frame_count, reason))
    else:
        _publish(Progress(job.name, "done", deliverable.frame_count, job.frame_count))
    return deliverable


def _failed(job: DeliverableJob, exc: Exception) -> Deliverable:
    """Broad on purpose: one bad job is a result, not a reason to stop the run."""
    failed = job.to_deliverable()
    failed.status = "failed"
    failed.qc.append(QCResult(RENDER_FAILED, "error", "deliverable", f"{job.name}: {exc}"))
    _publish(Progress(job.name, "failed", 0, job.frame_count, str(exc)))
    return failed


def _run_pool(
    jobs: Sequence[DeliverableJob],
    indices: list[int],
    workers: int,
    context: Any,
    initargs: tuple[Any, ...],
    results: dict[int, Deliverable],
    retry: bool = False,
) -> list[int]:
    """Render the jobs at `indices` in one pool, into `results`. Returns the ones lost to a
    worker that died, each already recorded as failed in case there is no second round.

    On the `retry` round a job whose file is already delivered keeps it once it passes its
    checks: a worker killed with the pool may have renamed it into place and died before
    it could say so (review, 2026-11-08)."""
    lost: list[int] = []
    with ProcessPoolExecutor(
        max_workers=max(1, workers),
        mp_context=context,
        initializer=_worker_init,
        initargs=initargs,
    ) as pool:
        futures = {pool.submit(_worker, jobs[index], retry): index for index in indices}
        for future in as_completed(futures):
            index = futures[future]
            try:
                results[index] = future.result()
            except Exception as exc:
                results[index] = _lost(jobs[index], exc)
                lost.append(index)
    return sorted(lost)


def _lost(job: DeliverableJob, error: BaseException) -> Deliverable:
    """The record of a job whose worker died before it could say how it went."""
    failed = job.to_deliverable()
    failed.status = "failed"
    reason = str(error) or type(error).__name__
    message = f"{job.name}: the worker stopped: {reason}"
    failed.qc.append(QCResult(RENDER_FAILED, "error", "deliverable", message))
    return failed


def _drain(queue: MPQueue[Progress | None], on_progress: Callable[[Progress], None] | None) -> None:
    """Forward progress to the caller until the None sentinel arrives.

    The queue carries `Progress | None` rather than a sentinel Progress value because
    a queue round trip pickles, so an identity check would not survive it.
    """
    while True:
        message = queue.get()
        if message is None:
            return
        if on_progress is not None:
            on_progress(message)


def execute(
    jobs: Sequence[DeliverableJob],
    workers: int = DEFAULT_WORKERS,
    on_progress: Callable[[Progress], None] | None = None,
    cancel: EventType | None = None,
) -> list[Deliverable]:
    """Render every job, in parallel, and return one record per job.

    Every job produces a Deliverable whatever happens: `done`, `failed` with QC-100,
    or `skipped` when the run was cancelled. Results come back in job order rather
    than completion order, so a caller can line them up against what it planned.

    `cancel` is a `multiprocessing.Event` the caller keeps: setting it stops new jobs
    being submitted and makes in-flight jobs stop at their next frame boundary.

    `on_progress` is called on a drain thread in **this** process, not in a worker, so
    a UI callback can marshal to the main thread the way it normally would.

    The pool uses the spawn context on every platform. macOS, the target, spawns by
    default, so using it on the Linux dev machine too means the pickling constraints
    are the same in testing as in the field.
    """
    if not jobs:
        return []

    context = multiprocessing.get_context("spawn")
    cancel = cancel or context.Event()
    queue: MPQueue[Progress | None] = context.Queue()
    drain = threading.Thread(target=_drain, args=(queue, on_progress), daemon=True)
    drain.start()

    # A spawned worker starts with no logging at all, so its ffmpeg command lines go
    # nowhere unless they are sent here to be handled (FR-13, and `core/logsetup.py`).
    # The queue and its listener belong to the run rather than to the process: nothing
    # outside a render has a worker to hear from.
    log_queue: MPQueue[logging.LogRecord | None] = context.Queue()
    listener = logsetup.start_listener(log_queue)
    log_level = logging.getLogger().getEffectiveLevel()

    # Read here rather than taken as an argument, for the reason the log level is: a
    # worker is a fresh interpreter that knows nothing this process was told, and a
    # setting a caller has to remember to forward is a setting that half works.
    ffmpeg_override = ffmpeg.current_override()

    # The Output section's two, on the same channel and for the same reason. A worker
    # that missed them would write a plate at one compression level and a reference at
    # one quality while the page said another, with nothing anywhere to say so.
    reference_crf = ffmpeg.current_reference_crf()
    exr_compression_level = exr.current_compression_level()

    initargs = (
        queue,
        cancel,
        log_queue,
        log_level,
        ffmpeg_override,
        reference_crf,
        exr_compression_level,
    )
    results: dict[int, Deliverable] = {}
    try:
        waiting = list(range(len(jobs)))
        # Two rounds at most. A worker that dies breaks the whole pool, and every job in
        # flight on the others is lost with it, not only the one that died (measured on
        # the real turnover). The lost ones get one more pool; what finished keeps what
        # it wrote (F12). A job that kills its worker twice is failed.
        for round_ in range(2):
            lost = _run_pool(jobs, waiting, workers, context, initargs, results, retry=round_ > 0)
            if not lost or cancel.is_set():
                break
            log.warning("a render worker died; running the %d jobs it took with it again", len(lost))
            waiting = lost
    finally:
        queue.put(None)
        drain.join(timeout=_DRAIN_TIMEOUT)
        # After the pool's own context manager has joined every worker, so nothing is
        # still writing to the queue when the listener stops reading it.
        listener.stop()

    return [results[index] for index in sorted(results)]


def make_user_folders(delivery_root: Path) -> None:
    """`naming.USER_FOLDERS` at the delivery root, after a run that delivered a turnover.

    Left alone when there, contents and all. One that cannot be made is logged and
    nothing more: the deliverables are already written and a run is not failed over it.
    """
    for folder in naming.user_dirs(delivery_root):
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            log.warning("could not make %s: %s", folder, exc)


def apply_results(
    batch: Batch,
    deliverables: Sequence[Deliverable],
    show_pattern: str = naming.DEFAULT_SHOW_PATTERN,
) -> None:
    """Write executed records back onto the rows that planned them, then re-run QC-150.

    Matched on destination path, which is unique across a run because the planner
    resolves one version per shot and never names two deliverables the same.

    QC-150 and QC-151 are the only phase B rules that cannot run in a worker: one asks
    whether a whole row landed and the other reads every name in the batch, and a
    worker sees one job. They run here, where the results have just been collected,
    under the same show pattern the names were planned with.
    """
    executed = {deliverable.path: deliverable for deliverable in deliverables}
    for row in batch.rows:
        row.deliverables = [executed.get(planned.path, planned) for planned in row.deliverables]
    qc.apply_phase_b(batch, show_pattern)
