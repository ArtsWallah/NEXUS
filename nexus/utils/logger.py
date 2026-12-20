"""Logging isolated from the scanner and JSON output."""
import logging


def diagnostic_logger(verbose: bool) -> logging.Logger:
    """Create a CLI logger that writes diagnostics to stderr."""
    logger = logging.Logger("nexus", logging.INFO if verbose else logging.WARNING)
    logger.addHandler(logging.StreamHandler())
    return logger
