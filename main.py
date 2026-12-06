"""WORKERS HUB: entry point for hosting (python -u main.py)."""
import asyncio
import logging
import sys


def launch():
    print("[WORKERS HUB] launcher 2.2.3 started", flush=True)
    logging.basicConfig(level=logging.INFO, stream=sys.stdout,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s", force=True)
    try:
        from bot import main
        asyncio.run(main())
    except SystemExit as exc:
        logging.error("Configuration/startup: %s", exc)
        raise SystemExit(1) from None
    except KeyboardInterrupt:
        logging.info("Stopped by operator")
    except Exception as exc:
        # Do not expose secrets from HTTP URLs in error messages.
        logging.error("Startup failed: %s", type(exc).__name__)
        raise SystemExit(1) from None


if __name__ == "__main__":
    launch()
