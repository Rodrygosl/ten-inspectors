"""Ten Inspectors: a pre-publish QC gate for short-form and AI video."""

__version__ = "0.1.0"

from .core import Finding, Report, inspect_video

__all__ = ["Finding", "Report", "inspect_video", "__version__"]
