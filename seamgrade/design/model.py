"""Versioned project documents and source edits. All coordinates use millimetres."""

from dataclasses import dataclass, replace
import json
from pathlib import Path
import tempfile

Point = tuple[float, float]


@dataclass(frozen=True)
class Edge:
    id: str
    start: str
    end: str
    control: str | None = None


@dataclass(frozen=True)
class Notch:
    name: str
    edge: str
    fraction: float


@dataclass(frozen=True)
class Piece:
    id: str
    name: str
    points: dict[str, Point]
    edges: tuple[Edge, ...]
    notches: tuple[Notch, ...]
    allowance: float


@dataclass(frozen=True)
class Side:
    piece: str
    edge: str


@dataclass(frozen=True)
class Match:
    id: str
    name: str
    left: Side
    right: Side
    reverse: bool
    tolerance: float


@dataclass(frozen=True)
class SizeMeasure:
    """One row of the size chart: the same body measurement at every grade."""

    id: str
    name: str
    values: dict[str, float]


@dataclass(frozen=True)
class BetweenSample:
    """A trial cut taken from two adjacent grades of one measurement.

    ``low``/``high`` are adjacent size ids in ``Project.sizes`` order.  The
    actor's ``body_mm`` is placed between the two chart readings
    (``low_mm``/``high_mm``) to obtain the blend factor; the resolved shape
    is always recomputed from the live grade layers, so editing either
    source grade's handles reshapes this trial immediately.
    """

    id: str
    name: str
    measure: str
    measure_name: str
    low: str
    high: str
    body_mm: float
    low_mm: float
    high_mm: float
    note: str = ""

    @property
    def token(self) -> str:
        """Machine-readable size token used in proofs and SVG data attrs."""
        return f"{self.low}+{self.high}"

    @property
    def range_label(self) -> str:
        return f"{self.low}–{self.high}"

    @property
    def factor(self) -> float | None:
        span = self.high_mm - self.low_mm
        if span == 0:
            return None
        return (self.body_mm - self.low_mm) / span


@dataclass(frozen=True)
class Project:
    name: str
    base: str
    sizes: tuple[str, ...]
    pieces: dict[str, Piece]
    deltas: dict[str, dict[str, dict[str, Point]]]
    matches: tuple[Match, ...]
    measures: tuple[SizeMeasure, ...] = ()
    samples: tuple[BetweenSample, ...] = ()

    def offset(self, size: str, piece: str, point: str) -> Point:
        if size not in self.sizes:
            raise ValueError(f"Unknown size {size!r}")
        return self.deltas.get(size, {}).get(piece, {}).get(point, (0.0, 0.0))

    def edit_point(self, size: str, piece: str, point: str, value: Point) -> "Project":
        original = self.pieces[piece]
        if point not in original.points or size not in self.sizes:
            raise ValueError("Select an existing point and size")
        value = vector(value, "point")
        if size == self.base:
            updated = replace(original, points={**original.points, point: value})
            return replace(self, pieces={**self.pieces, piece: updated})
        layer = self.deltas.get(size, {})
        points = layer.get(piece, {})
        return replace(self, deltas={**self.deltas, size: {
            **layer, piece: {**points, point: value}
        }})

    def edit_match(self, entry: Match) -> "Project":
        validate_match(entry, self.pieces)
        rows = tuple(row for row in self.matches if row.id != entry.id)
        return replace(self, matches=(*rows, entry))

    def add_sample(self, sample: BetweenSample) -> "Project":
        if any(row.id == sample.id for row in self.samples):
            raise ValueError(f"Repeated between-sample id {sample.id!r}")
        return replace(self, samples=(*self.samples, sample))

    def remove_sample(self, sample_id: str) -> "Project":
        return replace(self, samples=tuple(row for row in self.samples if row.id != sample_id))

    def measure_row(self, measure_id: str) -> SizeMeasure | None:
        return next((row for row in self.measures if row.id == measure_id), None)


def number(value, label, low=-1_000_000, high=1_000_000):
    if type(value) not in (float, int) or not low <= value <= high:
        raise ValueError(f"Invalid {label}: expected finite value in [{low}, {high}]")
    return float(value)


def vector(value, label):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"Invalid {label}: expected an x/y pair")
    return tuple(number(component, label) for component in value)


def label(value):
    if not isinstance(value, str) or not value.strip() or any(
        not (code in (9, 10, 13) or 32 <= code <= 0xD7FF
             or 0xE000 <= code <= 0xFFFD or 0x10000 <= code <= 0x10FFFF)
        for code in map(ord, value)
    ):
        raise ValueError("Expected a nonempty text label")
    return value.strip()


def unique(items):
    if len(set(items)) != len(items):
        raise ValueError("Repeated identifier")
    return items


def read_piece(raw):
    points = {label(key): vector(value, "coordinate") for key, value in raw["points"].items()}
    edges = tuple(Edge(label(item["id"]), label(item["start"]), label(item["end"]),
                       label(item["control"]) if "control" in item else None)
                  for item in raw["edges"])
    edge_ids = set(unique([edge.id for edge in edges]))
    if len(edges) < 3:
        raise ValueError("A piece needs at least three edges")
    for index, edge in enumerate(edges):
        if edge.start == edge.end or edge.end != edges[(index + 1) % len(edges)].start:
            raise ValueError("Piece edges must be a directed closed ring")
        if edge.start not in points or edge.end not in points or (
            edge.control and edge.control not in points
        ):
            raise ValueError("An edge refers to an unknown point")
    notches = tuple(Notch(label(item["name"]), label(item["edge"]),
                          number(item["fraction"], "notch fraction", 0.0001, 0.9999))
                     for item in raw.get("notches", []))
    unique([(item.edge, item.name) for item in notches])
    if any(n.edge not in edge_ids for n in notches):
        raise ValueError("A notch refers to an unknown edge")
    return Piece(label(raw["id"]), label(raw["name"]), points, edges, notches,
                 number(raw["allowance"], "allowance", 0, 60))


def validate_match(entry, pieces):
    if entry.left.piece == entry.right.piece:
        raise ValueError("Choose edges on different pieces")
    for side in (entry.left, entry.right):
        if side.piece not in pieces or not any(
            edge.id == side.edge for edge in pieces[side.piece].edges
        ):
            raise ValueError(f"Unknown match side {side.piece}/{side.edge}")
    if type(entry.reverse) is not bool:
        raise ValueError("Match direction must be a boolean")
    number(entry.tolerance, "tolerance", 0, 100)


def optional_label(value, label_text, maximum=120):
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > maximum or any(ord(c) < 32 for c in value):
        raise ValueError(f"Invalid {label_text}")
    return value.strip()


def read_measure(raw, sizes):
    if not isinstance(raw, dict):
        raise ValueError("A size-chart row must be an object")
    code = label(raw["id"])
    name = label(raw["name"])
    values_raw = raw["values"]
    if not isinstance(values_raw, dict) or not values_raw:
        raise ValueError("A size-chart row needs per-size millimetre values")
    values = {}
    for size in sizes:
        if size not in values_raw:
            raise ValueError(f"Size-chart row {code!r} lacks value for size {size!r}")
        values[size] = number(values_raw[size], f"{code} {size} measurement", 0, 10_000)
    for key, value in values_raw.items():
        if key not in sizes:
            raise ValueError(f"Size-chart row {code!r} refers to unknown size {key!r}")
        number(value, f"{code} {key} measurement", 0, 10_000)
    return SizeMeasure(code, name, values)


def read_sample(raw, sizes):
    if not isinstance(raw, dict):
        raise ValueError("A between-grade sample must be an object")
    code = label(raw["id"])
    name = label(raw["name"])
    measure = optional_label(raw.get("measure", ""), "sample measurement id", 40)
    measure_name = optional_label(raw.get("measure_name", measure), "sample measurement name", 80)
    if not measure_name:
        raise ValueError("A between-grade sample needs the same measurement label")
    low = label(raw["low"])
    high = label(raw["high"])
    if low not in sizes or high not in sizes:
        raise ValueError(f"Between-sample {code!r} refers to an unknown size")
    if low == high:
        raise ValueError(f"Between-sample {code!r} needs two different grades")
    body = number(raw["body_mm"], "actor measurement", 0, 10_000)
    low_mm = number(raw["low_mm"], "lower grade measurement", 0, 10_000)
    high_mm = number(raw["high_mm"], "upper grade measurement", 0, 10_000)
    note = optional_label(raw.get("note", ""), "sample note")
    return BetweenSample(code, name, measure, measure_name, low, high, body, low_mm, high_mm, note)


def decode(raw):
    if type(raw["version"]) is not int or raw["version"] != 1:
        raise ValueError("Unsupported SeamGrade document version")
    sizes = tuple(unique([label(size) for size in raw["sizes"]]))
    base = label(raw["base"])
    if base not in sizes:
        raise ValueError("Base size must exist")
    items = [read_piece(item) for item in raw["pieces"]]
    unique([item.id for item in items])
    pieces = {item.id: item for item in items}
    if not pieces:
        raise ValueError("Project must contain at least one piece")
    deltas = {}
    for size, layer in raw.get("deltas", {}).items():
        if size not in sizes or size == base:
            raise ValueError("Deltas must refer to a non-base size")
        deltas[size] = {}
        for key, points in layer.items():
            if key not in pieces or not points.keys() <= pieces[key].points.keys():
                raise ValueError("Delta refers to an unknown piece or point")
            deltas[size][key] = {k: vector(v, "delta") for k, v in points.items()}
    matches = tuple(
        Match(label(row["id"]), label(row["name"]),
              Side(*map(label, row["left"])), Side(*map(label, row["right"])),
              row["reverse"], row["tolerance"]) for row in raw.get("matches", [])
    )
    unique([item.id for item in matches])
    for item in matches:
        validate_match(item, pieces)
    measures = tuple(read_measure(row, sizes) for row in raw.get("measures", []))
    unique([item.id for item in measures])
    samples = tuple(read_sample(row, sizes) for row in raw.get("samples", []))
    unique([item.id for item in samples])
    for sample in samples:
        if sample.measure and not any(row.id == sample.measure for row in measures):
            raise ValueError(f"Between-sample {sample.id!r} refers to unknown measurement {sample.measure!r}")
    return Project(label(raw["name"]), base, sizes, pieces, deltas, matches, measures, samples)


def load(path: Path) -> Project:
    try:
        return decode(json.loads(path.read_text(encoding="utf-8")))
    except (KeyError, AttributeError, TypeError, OverflowError) as exc:
        raise ValueError("Malformed SeamGrade project") from exc


def encode(project: Project):
    pieces = []
    for piece in project.pieces.values():
        edges = []
        for edge in piece.edges:
            row = {"id": edge.id, "start": edge.start, "end": edge.end}
            if edge.control is not None:
                row["control"] = edge.control
            edges.append(row)
        pieces.append({"id": piece.id, "name": piece.name, "points": piece.points,
                       "allowance": piece.allowance, "edges": edges,
                       "notches": [vars(item) for item in piece.notches]})
    matches = [dict(id=row.id, name=row.name, left=[row.left.piece, row.left.edge],
                    right=[row.right.piece, row.right.edge], reverse=row.reverse,
                    tolerance=row.tolerance) for row in project.matches]
    measures = [dict(id=row.id, name=row.name, values=dict(row.values))
                for row in project.measures]
    samples = [dict(id=row.id, name=row.name, measure=row.measure,
                    measure_name=row.measure_name, low=row.low, high=row.high,
                    body_mm=row.body_mm, low_mm=row.low_mm, high_mm=row.high_mm,
                    note=row.note) for row in project.samples]
    return dict(version=1, name=project.name, base=project.base, sizes=project.sizes,
                pieces=pieces, deltas=project.deltas, matches=matches,
                measures=measures, samples=samples)


def write_text(path: Path, content: str):
    """Finish writing beside the destination before replacing it."""
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                     dir=path.parent, delete=False) as stream:
        staged = Path(stream.name)
        try:
            stream.write(content)
            stream.flush()
            stream.close()
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)


def save(project: Project, path: Path):
    write_text(path, json.dumps(encode(project), ensure_ascii=False, indent=2, allow_nan=False) + "\n")
