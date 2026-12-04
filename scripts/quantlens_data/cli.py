"""Shared CLI setup, logs and explicit failure exit codes."""

import argparse
import logging

from .config import DEFAULT_CONFIG, load_config
from .errors import W1Error


def parser(description, offline=False):
    result = argparse.ArgumentParser(description=description)
    result.add_argument("--config", default=DEFAULT_CONFIG)
    result.add_argument("--verbose", action="store_true")
    if offline:
        result.add_argument("--offline", action="store_true")
    return result


def setup(args):
    config = load_config(args.config)
    directory = config.resolve("outputs/w1/logs")
    directory.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler(directory / "w1.log", encoding="utf-8")], force=True)
    # requests/urllib3 debug output is intentionally suppressed (headers/URLs may be sensitive).
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    return config


def execute(action):
    try:
        return action() or 0
    except W1Error as exc:
        logging.error("%s (exit %d)", exc, exc.code)
        return exc.code
    except KeyboardInterrupt:
        logging.error("Interrupted; formal publication stopped")
        return 1
    except Exception:
        logging.exception("Unexpected W1 failure")
        return 1
