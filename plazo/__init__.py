"""plazo — turn deadline text from Spanish or English terms and conditions into exact timestamps.

Zero dependencies. Time zones covered without tzdata: Spain mainland and Balearics
(CET/CEST, "hora peninsular"), Canary Islands (WET/WEST), UTC/GMT and explicit offsets.
"""
from .core import parse, Deadline, to_ics, PlazoError

__all__ = ["parse", "Deadline", "to_ics", "PlazoError"]
__version__ = "0.1.0"
