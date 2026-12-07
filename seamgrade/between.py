"""Compatibility entry point for between-grade trial samples.

The implementation lives in :mod:`seamgrade.grade.between`; the proof and
true-scale sheet builder live in :mod:`seamgrade.handoff.patterns`.
"""

from .grade.between import *  # noqa: F401,F403
from .grade.between import (  # noqa: F401
    Placement,
    STATUS_AMBIGUOUS,
    STATUS_AT_HIGH,
    STATUS_AT_LOW,
    STATUS_BETWEEN,
    STATUS_OUTSIDE_HIGH,
    STATUS_OUTSIDE_LOW,
    adjacent_pairs,
    evaluate_placement,
    is_adjacent_pair,
    make_sample,
    next_sample_id,
    provenance_line,
    resolve_between,
    sample_placement,
)
from .handoff.patterns import prepare_between  # noqa: F401
from .design.model import BetweenSample, SizeMeasure  # noqa: F401
