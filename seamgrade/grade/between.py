"""Between-grade trial samples.

A workshop actor's measurement often sits between two adjacent size grades.
This module derives one trial shape by blending the *absolute resolved*
geometry of those two grades with the factor that places the actor's
measurement on the shared size-chart interval.

The blend is resolved afresh from the live :class:`~seamgrade.model.Project`
on every call, so an edit to either source grade's curve control handle is
immediately visible in the trial's walking tape and cutting sheet.  The two
source sizes remain ordinary, independently editable project sizes.
"""

from dataclasses import dataclass
import math

from seamgrade.model import BetweenSample, Project, number
from seamgrade.grade.geometry import GradedPiece, Trace, flatten, lerp, resolve


STATUS_BETWEEN = "between"
STATUS_AT_LOW = "at-low"
STATUS_AT_HIGH = "at-high"
STATUS_OUTSIDE_LOW = "outside-low"
STATUS_OUTSIDE_HIGH = "outside-high"
STATUS_AMBIGUOUS = "ambiguous"

#: Statuses that cannot place a measurement at one unique interior grade gap.
PROMPT_STATUSES = frozenset({STATUS_OUTSIDE_LOW, STATUS_OUTSIDE_HIGH, STATUS_AMBIGUOUS})


@dataclass(frozen=True)
class Placement:
    """Where one body measurement lands relative to two grade chart values."""

    status: str
    factor: float | None
    message: str

    @property
    def is_between(self) -> bool:
        return self.status == STATUS_BETWEEN

    @property
    def is_endpoint(self) -> bool:
        return self.status in (STATUS_AT_LOW, STATUS_AT_HIGH)

    @property
    def needs_prompt(self) -> bool:
        """True when the measurement has no unique position inside the gap."""
        return self.status in PROMPT_STATUSES

    @property
    def accepted(self) -> bool:
        """A trial may be shown for interior and exact-grade placements."""
        return not self.needs_prompt


def adjacent_pairs(sizes) -> tuple[tuple[str, str], ...]:
    """Ordered adjacent size pairs following the project's size order."""
    return tuple((sizes[i], sizes[i + 1]) for i in range(len(sizes) - 1))


def is_adjacent_pair(project: Project, low: str, high: str) -> bool:
    try:
        first = project.sizes.index(low)
        second = project.sizes.index(high)
    except ValueError:
        return False
    return second == first + 1


def evaluate_placement(body_mm, low_mm, high_mm, low_name="low", high_name="high",
                       measure_name="measurement") -> Placement:
    """Compute the blend factor and a human-readable placement verdict.

    The factor maps ``low_mm`` (factor 0) to ``high_mm`` (factor 1).  A zero
    chart span makes the interpolation non-unique; a value outside the
    interval cannot land in the between-grade gap.
    """
    body = number(body_mm, "actor measurement", 0, 10_000)
    low_value = number(low_mm, "lower grade measurement", 0, 10_000)
    high_value = number(high_mm, "upper grade measurement", 0, 10_000)
    span = high_value - low_value
    label = str(measure_name or "measurement")
    if abs(span) <= 1e-9:
        message = (f"「{label}」在 {low_name} 与 {high_name} 两档的档值相同"
                   f"（{low_value:g} mm），量体 {body:g} mm 落不到唯一的档间位置。")
        return Placement(STATUS_AMBIGUOUS, None, message)
    factor = (body - low_value) / span
    if factor < -1e-9:
        message = (f"量体 {body:g} mm 小于 {low_name} 档「{label}」值 {low_value:g} mm，"
                   f"不落在 {low_name}–{high_name} 档间，无法取唯一档间形。")
        return Placement(STATUS_OUTSIDE_LOW, factor, message)
    if factor > 1 + 1e-9:
        message = (f"量体 {body:g} mm 大于 {high_name} 档「{label}」值 {high_value:g} mm，"
                   f"不落在 {low_name}–{high_name} 档间，无法取唯一档间形。")
        return Placement(STATUS_OUTSIDE_HIGH, factor, message)
    factor = min(1.0, max(0.0, factor))
    if factor <= 1e-9:
        message = (f"量体 {body:g} mm 与 {low_name} 档「{label}」值 {low_value:g} mm 一致，"
                   f"试样即 {low_name} 档（t=0）；仍可按两档取形并随档修改。")
        return Placement(STATUS_AT_LOW, 0.0, message)
    if factor >= 1 - 1e-9:
        message = (f"量体 {body:g} mm 与 {high_name} 档「{label}」值 {high_value:g} mm 一致，"
                   f"试样即 {high_name} 档（t=1）；仍可按两档取形并随档修改。")
        return Placement(STATUS_AT_HIGH, 1.0, message)
    percent = factor * 100
    message = (f"「{label}」量体 {body:g} mm 位于 {low_name}（{low_value:g} mm）与 "
               f"{high_name}（{high_value:g} mm）相邻两档之间，唯一取形比例 t={factor:.3f}"
               f"（自 {low_name} 向 {high_name} {percent:.1f}%）。")
    return Placement(STATUS_BETWEEN, factor, message)


def sample_placement(sample: BetweenSample) -> Placement:
    return evaluate_placement(sample.body_mm, sample.low_mm, sample.high_mm,
                              sample.low, sample.high, sample.measure_name)


def next_sample_id(samples) -> str:
    used = {row.id for row in samples}
    order = 1
    while f"between-{order}" in used:
        order += 1
    return f"between-{order}"


def make_sample(project: Project, *, name: str, low: str, high: str, body_mm,
                measure_name: str = "Measurement", measure: str = "",
                low_mm=None, high_mm=None, note: str = "",
                sample_id: str | None = None) -> BetweenSample:
    """Validate and construct a between-grade sample record.

    Chart readings may be supplied explicitly or resolved from a project
    size-chart row referenced by ``measure``.  Structural problems (unknown
    or non-adjacent sizes, missing chart values, equal grade values) raise
    ``ValueError``; out-of-range actor values are kept as a placement verdict
    so callers can show the required prompt instead of silently dropping them.
    """
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Give the trial sample a name.")
    if low not in project.sizes or high not in project.sizes:
        raise ValueError("Choose two existing sizes for the trial.")
    if low == high or not is_adjacent_pair(project, low, high):
        pairs = "、".join(f"{a}/{b}" for a, b in adjacent_pairs(project.sizes))
        raise ValueError(f"Choose two adjacent sizes (available pairs: {pairs}).")
    measure_id = measure if isinstance(measure, str) else ""
    row = project.measure_row(measure_id) if measure_id else None
    if low_mm is None:
        if row is None:
            raise ValueError("Enter the lower grade's value for this measurement.")
        low_mm = row.values[low]
    if high_mm is None:
        if row is None:
            raise ValueError("Enter the upper grade's value for this measurement.")
        high_mm = row.values[high]
    low_value = number(low_mm, f"{low} measurement", 0, 10_000)
    high_value = number(high_mm, f"{high} measurement", 0, 10_000)
    body_value = number(body_mm, "actor measurement", 0, 10_000)
    if abs(high_value - low_value) <= 1e-9:
        raise ValueError("The two grades share one value for this measurement; no unique between position.")
    label = measure_name.strip() if isinstance(measure_name, str) and measure_name.strip() else (
        row.name if row is not None else "Measurement")
    code = sample_id or next_sample_id(project.samples)
    return BetweenSample(code, name.strip(), measure_id, label, low, high,
                         body_value, low_value, high_value, note.strip() if isinstance(note, str) else "")


def resolve_between(project: Project, sample: BetweenSample) -> dict[str, GradedPiece]:
    """Resolve every piece at the blended factor of the two source grades."""
    factor = sample.factor
    if factor is None or not math.isfinite(factor):
        raise ValueError(f"Sample {sample.id!r} has no unique blend factor.")
    lower = resolve(project, sample.low)
    upper = resolve(project, sample.high)
    result = {}
    for key, piece in project.pieces.items():
        lower_points = lower[key].points
        upper_points = upper[key].points
        points = {name: lerp(lower_points[name], upper_points[name], factor)
                  for name in piece.points}
        traces = {}
        for edge in piece.edges:
            start, end = points[edge.start], points[edge.end]
            polyline = flatten(start, points[edge.control], end) if edge.control else (start, end)
            traces[edge.id] = Trace.measure(polyline)
        result[key] = GradedPiece(piece, sample.token, points, traces)
    return result


def provenance_line(sample: BetweenSample, placement: Placement | None = None) -> str:
    """One-line paper annotation naming the measurement and both grades."""
    verdict = placement or sample_placement(sample)
    factor = verdict.factor if verdict.factor is not None else sample.factor
    factor_text = "n/a" if factor is None else f"t={factor:.3f}"
    warning = "  ⚠ 档间位置不唯一" if verdict.needs_prompt else ""
    return (f"档间试样 {sample.name} · 同一种量体「{sample.measure_name}」"
            f" {sample.body_mm:g} mm · {sample.low} {sample.low_mm:g} mm ↔ "
            f"{sample.high} {sample.high_mm:g} mm · {factor_text}{warning}")


# Convenience aliases for callers that prefer the verbs used in the request.
def blend_factor(body_mm, low_mm, high_mm) -> float | None:
    """Linear placement factor; ``None`` when the two grade values coincide."""
    verdict = evaluate_placement(body_mm, low_mm, high_mm)
    return verdict.factor


placement_for = evaluate_placement
create_sample = make_sample
new_between_sample = make_sample
resolve_trial = resolve_between
BetweenTrial = BetweenSample
TrialSample = BetweenSample
