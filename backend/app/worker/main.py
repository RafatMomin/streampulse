"""Background worker entrypoint: session processor, timeout closer, and alert evaluator."""

import asyncio
import contextlib
import logging
import signal
import time
from datetime import UTC, datetime, timedelta

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import dispose_engine, get_session_factory
from app.services.alerts.evaluator import evaluate_all_rules
from app.worker.session_processor import close_idle_sessions, process_dirty_sessions

logger = logging.getLogger("worker")


async def run_worker() -> None:
    """Run the background worker loop until shutdown signal."""
    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info("StreamPulse worker starting")

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, stop_event.set)

    session_factory = get_session_factory()
    watermark = datetime.now(UTC) - timedelta(hours=1)
    last_alert_eval = 0.0

    try:
        while not stop_event.is_set():
            cycle_start = datetime.now(UTC)
            try:
                async with session_factory() as db:
                    processed = await process_dirty_sessions(db, since=watermark, settings=settings)
                    closed = await close_idle_sessions(db, settings=settings)
                    if processed or closed:
                        logger.info(
                            "Worker cycle: processed_sessions=%d closed_timeouts=%d",
                            processed,
                            closed,
                        )
                    watermark = cycle_start - timedelta(seconds=10)
            except Exception:
                logger.exception("Error in session processor cycle")

            now_mono = time.monotonic()
            if now_mono - last_alert_eval >= settings.alert_eval_interval_seconds:
                last_alert_eval = now_mono
                try:
                    async with session_factory() as db:
                        await evaluate_all_rules(db)
                except Exception:
                    logger.exception("Error in alert evaluator cycle")

            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(
                    stop_event.wait(),
                    timeout=float(settings.worker_poll_interval_seconds),
                )
    finally:
        await dispose_engine()
        logger.info("StreamPulse worker stopped")


def main() -> None:
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()
