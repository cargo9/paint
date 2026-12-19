"""Recognise a rough freehand stroke as a clean shape (hold the brush still to trigger)."""
import math


def _length(pts):
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


def _resample(pts, n=96):
    """Points at equal distances along the path, so slow parts do not weigh more."""
    total = _length(pts)
    if total == 0:
        return pts[:1]
    step, out, acc = total / (n - 1), [pts[0]], 0.0
    for a, b in zip(pts, pts[1:]):
        d = math.dist(a, b)
        while d and acc + d >= step:
            t = (step - acc) / d
            a = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
            out.append(a)
            d, acc = math.dist(a, b), 0.0
        acc += d
    return out


def _is_straight(pts, tol):
    a, b = pts[0], pts[-1]
    L = math.dist(a, b)
    if L == 0 or _length(pts) > L * 1.2:
        return False
    dev = max(abs((b[0] - a[0]) * (a[1] - p[1]) - (a[0] - p[0]) * (b[1] - a[1])) / L for p in pts)
    return dev <= L * tol


def straighten(x1, y1, x2, y2, limit=5):
    """Snap a line to the nearest 45 degree step when it is almost there."""
    a = math.atan2(y2 - y1, x2 - x1)
    near = round(a / (math.pi / 4)) * (math.pi / 4)
    if abs(a - near) > math.radians(limit):
        return x2, y2
    d = math.hypot(x2 - x1, y2 - y1)
    return x1 + math.cos(near) * d, y1 + math.sin(near) * d


def recognize(points, min_size=8):
    """Return (kind, x1, y1, x2, y2) or None. kind: line, arrow, rect, ellipse."""
    if len(points) < 3:
        return None
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    x1, x2, y1, y2 = min(xs), max(xs), min(ys), max(ys)
    if math.hypot(x2 - x1, y2 - y1) < min_size:
        return None
    pts = _resample(points)

    # Line and arrow: a straight shaft from the start to the farthest point,
    # then either nothing or a short zigzag near the tip.
    start = pts[0]
    far = max(math.dist(start, q) for q in pts)
    # The first visit: while drawing an arrow head the pen passes the tip again.
    tip = next(i for i, q in enumerate(pts) if math.dist(start, q) >= far * 0.96)
    tip = max(range(tip, min(tip + 5, len(pts))), key=lambda i: math.dist(start, pts[i]))
    shaft = pts[:tip + 1]
    L = math.dist(start, pts[tip])
    if len(shaft) > 2 and _is_straight(shaft, 0.09):
        tail = pts[tip:]
        tail_len = _length(tail)
        kind = None
        if tail_len < L * 0.1:
            kind = "line"
        elif tail_len < L * 1.6 and all(math.dist(pts[tip], p) < L * 0.5 for p in tail):
            kind = "arrow"
        if kind:
            ex, ey = straighten(*start, *pts[tip])
            return kind, *start, ex, ey

    # Closed shapes: compare the stroke with the ellipse and the box of the same bounds.
    w, h = x2 - x1, y2 - y1
    if min(w, h) < min_size or math.dist(pts[0], pts[-1]) > 0.3 * math.hypot(w, h):
        return None
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    norm = [((p[0] - cx) / (w / 2), (p[1] - cy) / (h / 2)) for p in pts]
    e_err = sum(abs(math.hypot(x, y) - 1) for x, y in norm) / len(norm)
    r_err = sum(1 - max(abs(x), abs(y)) for x, y in norm) / len(norm)
    if min(e_err, r_err) > 0.13:
        return None
    if abs(w - h) < 0.12 * max(w, h):            # almost equal sides: circle or square
        s = (w + h) / 4
        x1, x2, y1, y2 = cx - s, cx + s, cy - s, cy + s
    return ("ellipse" if e_err < r_err else "rect"), x1, y1, x2, y2
