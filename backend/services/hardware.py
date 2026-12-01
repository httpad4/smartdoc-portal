"""Paper-feeder controller.

SIMULATED: behaves like the Arduino feeder (feed, fault, resume, stop) so the whole
kiosk UI works without hardware. For the real machine, replace the body of these
functions with a pyserial implementation that keeps the same names and return values:

    start(batch_id, expected)  -> begin feeding; call pipeline.process_page after each sheet
    status(batch_id)           -> {"state", "index", "expected", "fault"} or None
    halt(batch_id)             -> cut motor power immediately
    resume(batch_id)           -> only after both sensors read clear, else raise ValueError
    inject_fault(batch_id, kind) -> simulation only
States: feeding | fault | done | aborted.   Fault codes: MULTI_FEED_DETECTED,
PAPER_JAM_ERROR, TRAY_EMPTY.
"""
import asyncio
from dataclasses import dataclass, field

from ..config import settings
from . import pipeline

FAULT_CODES = {"jam": "PAPER_JAM_ERROR", "multi_feed": "MULTI_FEED_DETECTED", "tray_empty": "TRAY_EMPTY"}


@dataclass
class Run:
    batch_id: int
    expected: int
    index: int = 0
    state: str = "feeding"
    fault: str | None = None
    pending_fault: str | None = None
    unblock: asyncio.Event = field(default_factory=asyncio.Event)


_runs: dict[int, Run] = {}
_tasks: dict[int, asyncio.Task] = {}     # strong references: asyncio only keeps weak ones


async def _simulate(run: Run) -> None:
    while run.state in ("feeding", "fault") and run.index < run.expected:
        if run.state == "fault":
            run.unblock.clear()
            await run.unblock.wait()
            continue
        await asyncio.sleep(settings.SIM_SHEET_SECONDS)
        if run.state != "feeding":
            continue
        if run.pending_fault:
            run.fault, run.pending_fault, run.state = run.pending_fault, None, "fault"
            continue
        run.index += 1
        await asyncio.to_thread(pipeline.process_page, run.batch_id, run.index)
    if run.state == "feeding":
        run.state = "done"


def start(batch_id: int, expected: int) -> None:
    if not settings.SIMULATE_HARDWARE:
        raise RuntimeError("No hardware controller installed. See README: 'Connecting the real scanner'.")
    run = _runs.get(batch_id)
    if run and run.state in ("feeding", "fault"):
        return
    run = _runs[batch_id] = Run(batch_id, expected)
    task = asyncio.get_running_loop().create_task(_simulate(run))
    _tasks[batch_id] = task
    task.add_done_callback(lambda _task, bid=batch_id: _tasks.pop(bid, None))


def status(batch_id: int) -> dict | None:
    run = _runs.get(batch_id)
    if not run:
        return None
    return {"state": run.state, "index": run.index, "expected": run.expected, "fault": run.fault}


def halt(batch_id: int) -> None:
    run = _runs.get(batch_id)
    if run and run.state in ("feeding", "fault"):
        run.state = "aborted"
        run.unblock.set()


def resume(batch_id: int) -> None:
    run = _runs.get(batch_id)
    if not run or run.state != "fault":
        raise ValueError("There is no fault to clear.")
    run.state, run.fault = "feeding", None
    run.unblock.set()


def inject_fault(batch_id: int, kind: str) -> None:
    run = _runs.get(batch_id)
    if not run or run.state != "feeding" or kind not in FAULT_CODES:
        raise ValueError("Cannot inject a fault right now.")
    run.pending_fault = FAULT_CODES[kind]


def forget(batch_id: int) -> None:
    """Drop a finished run once its batch is closed, freeing per-batch memory."""
    run = _runs.get(batch_id)
    if run and run.state not in ("feeding", "fault"):
        _runs.pop(batch_id, None)
        _tasks.pop(batch_id, None)
