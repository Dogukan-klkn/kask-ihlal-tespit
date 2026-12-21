"""Per-frame hierarchical association: vehicle <- riders, heads, plate (PROJE.md 6.3).

Pure geometry on detection lists; no model or image access. Every head and plate is
assigned to at most one vehicle so that two vehicles side by side never share a head.
A plate that could belong to two vehicles is given to neither (decision 98).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .config import AssociationConfig

Box = tuple[float, float, float, float]  # x1, y1, x2, y2 in pixels

VEHICLE_CLASSES = ("motorcycle", "bicycle")
RIDER_CLASS = "rider"
HEAD_CLASSES = ("helmet", "no_helmet")
PLATE_CLASS = "plate"


@dataclass(frozen=True)
class Detection:
    cls: str
    conf: float
    box: Box
    track_id: int | None = None


@dataclass
class VehicleGroup:
    vehicle: Detection
    riders: list[Detection] = field(default_factory=list)
    heads: list[Detection] = field(default_factory=list)
    plates: list[Detection] = field(default_factory=list)
    shared_plates: list[Detection] = field(default_factory=list)  # seen, but also inside another vehicle's box


def area(b: Box) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def intersection(a: Box, b: Box) -> float:
    return area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))


def iou(a: Box, b: Box) -> float:
    inter = intersection(a, b)
    union = area(a) + area(b) - inter
    return inter / union if union > 0 else 0.0


def coverage(inner: Box, outer: Box) -> float:
    """Share of `outer` that is covered by `inner` (0 when `outer` is empty)."""
    a = area(outer)
    return intersection(inner, outer) / a if a > 0 else 0.0


def center(b: Box) -> tuple[float, float]:
    return (b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0


def contains_point(b: Box, x: float, y: float) -> bool:
    return b[0] <= x <= b[2] and b[1] <= y <= b[3]


def _distance(p: tuple[float, float], q: tuple[float, float]) -> float:
    return ((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2) ** 0.5


def head_region_of_rider(rider: Box, top_ratio: float) -> Box:
    """Upper part of the rider box where a head centre may lie (6.3 rule 2)."""
    return rider[0], rider[1], rider[2], rider[1] + top_ratio * (rider[3] - rider[1])


def head_region_of_vehicle(vehicle: Box, expand_ratio: float) -> Box:
    """Fallback when no rider is found: the vehicle box extended upward by ratio x height."""
    return vehicle[0], vehicle[1] - expand_ratio * (vehicle[3] - vehicle[1]), vehicle[2], vehicle[3]


def _pick(candidates: list[tuple[int, Box]], obj: Box) -> int | None:
    """Unique assignment: largest overlap with the object box, then the nearest region centre."""
    if not candidates:
        return None
    c = center(obj)
    best = max(candidates, key=lambda kb: (intersection(obj, kb[1]), -_distance(c, center(kb[1]))))
    return best[0]


def associate(detections: list[Detection], cfg: AssociationConfig) -> dict[int, VehicleGroup]:
    """Group one frame's detections by vehicle track id. Vehicles without a track id are ignored."""
    groups: dict[int, VehicleGroup] = {}
    for d in detections:
        if d.cls in VEHICLE_CLASSES and d.track_id is not None:
            # Keep the most confident box if the tracker ever reports a duplicate id.
            if d.track_id not in groups or d.conf > groups[d.track_id].vehicle.conf:
                groups[d.track_id] = VehicleGroup(vehicle=d)
    if not groups:
        return groups

    # Rule 1: rider -> vehicle. Gate on vehicle coverage, choose the best IoU among the gated.
    rider_owner: list[tuple[Detection, int]] = []
    for r in (d for d in detections if d.cls == RIDER_CLASS):
        gated = [(tid, g.vehicle.box) for tid, g in groups.items()
                 if coverage(r.box, g.vehicle.box) >= cfg.rider_motor_overlap_min]
        if gated:
            tid = max(gated, key=lambda kb: (iou(r.box, kb[1]), coverage(r.box, kb[1])))[0]
            groups[tid].riders.append(r)
            rider_owner.append((r, tid))

    # Rule 2 + 3: head -> vehicle through an associated rider, else through the fallback region.
    for h in (d for d in detections if d.cls in HEAD_CLASSES):
        hx, hy = center(h.box)
        via_rider = [(tid, head_region_of_rider(r.box, cfg.head_rider_top_ratio))
                     for r, tid in rider_owner]
        via_rider = [(tid, reg) for tid, reg in via_rider if contains_point(reg, hx, hy)]
        if via_rider:
            tid = _pick(via_rider, h.box)
        else:
            # Head-level fallback: a head that no associated rider can take goes to a vehicle
            # whose upward-expanded region contains it, even if that vehicle has other riders.
            # Covers passengers whose rider box could not be linked to the vehicle.
            fallback = [(tid, head_region_of_vehicle(g.vehicle.box, cfg.head_up_expand_ratio))
                        for tid, g in groups.items()]
            tid = _pick([(t, reg) for t, reg in fallback if contains_point(reg, hx, hy)], h.box)
        if tid is not None:
            groups[tid].heads.append(h)

    # Rule 4: plate -> the only vehicle whose box contains the plate centre. When boxes overlap and
    # several contain it, the owner is unknown in this frame: the plate is never read for any of them,
    # so that an innocent rider's plate cannot end up on a neighbour's violation (decision 98).
    for p in (d for d in detections if d.cls == PLATE_CLASS):
        px, py = center(p.box)
        owners = [g for g in groups.values() if contains_point(g.vehicle.box, px, py)]
        for g in owners:
            (g.plates if len(owners) == 1 else g.shared_plates).append(p)
    return groups
