"""Run the persistent feed worker against the configured deployment database."""

import argparse
import signal
from threading import Event
from types import FrameType

from sqlalchemy.exc import SQLAlchemyError

from app.core.dependencies import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.session import dispose_engine
from app.services.ingestion import ingest_next_source


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="Process one due source and exit.")
    args = parser.parse_args()
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format, settings.app_name, settings.app_env)
    logger = get_logger(__name__)
    stopping = Event()

    def stop(_: int, __: FrameType | None) -> None:
        stopping.set()

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    try:
        while not stopping.is_set():
            try:
                processed = ingest_next_source(settings)
            except SQLAlchemyError as exc:
                logger.error(
                    "Feed worker database operation failed.",
                    extra={"error_type": type(exc).__name__},
                )
                if args.once:
                    raise SystemExit(1) from None
                stopping.wait(5)
                continue
            if args.once:
                return
            if not processed:
                stopping.wait(2)
    finally:
        dispose_engine()


if __name__ == "__main__":
    main()
