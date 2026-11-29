"""Small geo helpers: distances, polyline projection, bearings. No dependencies."""
import math
from typing import Sequence

LatLng = tuple[float, float]
R = 6371000.0


def haversine(a: LatLng, b: LatLng) -> float:
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def bearing(a: LatLng, b: LatLng) -> float:
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dl = math.radians(b[1] - a[1])
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def cumulative(points: Sequence[LatLng]) -> list[float]:
    cum = [0.0]
    for i in range(1, len(points)):
        cum.append(cum[-1] + haversine(points[i - 1], points[i]))
    return cum


def _xy(p: LatLng, ref: LatLng) -> tuple[float, float]:
    """Local equirectangular projection in metres around ref."""
    x = math.radians(p[1] - ref[1]) * R * math.cos(math.radians(ref[0]))
    y = math.radians(p[0] - ref[0]) * R
    return x, y


def project(p: LatLng, points: Sequence[LatLng], cum: Sequence[float]) -> tuple[float, float, int]:
    """Snap p onto the polyline. Returns (offset_m along line, distance_m from line, segment index)."""
    best = (float("inf"), 0.0, 0)
    for i in range(len(points) - 1):
        a, b = points[i], points[i + 1]
        ax, ay = _xy(a, p)
        bx, by = _xy(b, p)
        dx, dy = bx - ax, by - ay
        seg2 = dx * dx + dy * dy
        t = 0.0 if seg2 == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / seg2))
        px, py = ax + t * dx, ay + t * dy
        d = math.hypot(px, py)
        if d < best[0]:
            best = (d, cum[i] + t * (cum[i + 1] - cum[i]), i)
    return best[1], best[0], best[2]


def point_at(offset: float, points: Sequence[LatLng], cum: Sequence[float]) -> LatLng:
    if offset <= 0:
        return points[0]
    for i in range(1, len(points)):
        if cum[i] >= offset:
            seg = cum[i] - cum[i - 1]
            t = 0 if seg == 0 else (offset - cum[i - 1]) / seg
            a, b = points[i - 1], points[i]
            return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
    return points[-1]


def destination(p: LatLng, bearing_deg: float, dist_m: float) -> LatLng:
    br = math.radians(bearing_deg)
    lat1, lng1 = math.radians(p[0]), math.radians(p[1])
    d = dist_m / R
    lat2 = math.asin(math.sin(lat1) * math.cos(d) + math.cos(lat1) * math.sin(d) * math.cos(br))
    lng2 = lng1 + math.atan2(math.sin(br) * math.sin(d) * math.cos(lat1),
                             math.cos(d) - math.sin(lat1) * math.sin(lat2))
    return (math.degrees(lat2), math.degrees(lng2))


def side_of(route_bearing: float, to_target_bearing: float) -> str:
    diff = (to_target_bearing - route_bearing + 360) % 360
    return "right" if diff < 180 else "left"
