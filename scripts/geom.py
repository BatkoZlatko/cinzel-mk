"""Small outline toolkit: quadratic contours, affine transforms, exact
axis-aligned half-plane clipping, scanline measurement."""
import math
from fontTools.pens.basePen import BasePen
from fontTools.pens.ttGlyphPen import TTGlyphPen

# A contour is a list of segments: ('L', p0, p1) or ('Q', p0, c, p1); points are (x, y) floats.


class CollectPen(BasePen):
    def __init__(self, glyphSet=None):
        super().__init__(glyphSet)
        self.contours = []
        self.cur = None
        self.start = None
        self.segs = None

    def _moveTo(self, p):
        self.segs = []
        self.start = self.cur = p

    def _lineTo(self, p):
        if p != self.cur:
            self.segs.append(('L', self.cur, p))
        self.cur = p

    def _qCurveToOne(self, c, p):
        self.segs.append(('Q', self.cur, c, p))
        self.cur = p

    def _curveToOne(self, c1, c2, p):
        raise ValueError('cubic not expected')

    def _closePath(self):
        if self.cur != self.start:
            self.segs.append(('L', self.cur, self.start))
        if self.segs:
            self.contours.append(self.segs)
        self.segs = None

    _endPath = _closePath


def get_contours(font, name):
    gs = font.getGlyphSet()
    pen = CollectPen(gs)
    gs[name].draw(pen)
    return pen.contours


def pts(seg):
    return seg[1:]


def transform(contours, a=1, b=0, c=0, d=1, e=0, f=0):
    """x' = a x + c y + e ; y' = b x + d y + f"""
    def T(p):
        return (a * p[0] + c * p[1] + e, b * p[0] + d * p[1] + f)
    out = []
    for con in contours:
        out.append([(s[0],) + tuple(T(p) for p in s[1:]) for s in con])
    if a * d - b * c < 0:
        out = reverse(out)
    return out


def map_points(contours, fn):
    return [[(s[0],) + tuple(fn(p) for p in s[1:]) for s in con] for con in contours]


def reverse(contours):
    out = []
    for con in contours:
        r = []
        for s in reversed(con):
            r.append((s[0],) + tuple(reversed(s[1:])))
        out.append(r)
    return out


def translate(contours, dx, dy):
    return transform(contours, e=dx, f=dy)


def scale(contours, sx, sy, cx=0, cy=0):
    return transform(contours, a=sx, d=sy, e=cx - sx * cx, f=cy - sy * cy)


def mirror_x(contours, cx):
    return transform(contours, a=-1, e=2 * cx)


def mirror_y(contours, cy):
    return transform(contours, d=-1, f=2 * cy)


# ---------- clipping ----------

def _evalq(p0, c, p1, t):
    mt = 1 - t
    return (mt * mt * p0[0] + 2 * mt * t * c[0] + t * t * p1[0],
            mt * mt * p0[1] + 2 * mt * t * c[1] + t * t * p1[1])


def _splitq(p0, c, p1, t):
    a = (p0[0] + (c[0] - p0[0]) * t, p0[1] + (c[1] - p0[1]) * t)
    b = (c[0] + (p1[0] - c[0]) * t, c[1] + (p1[1] - c[1]) * t)
    m = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
    return ('Q', p0, a, m), ('Q', m, b, p1)


def _roots(seg, axis, v):
    eps = 1e-9
    if seg[0] == 'L':
        a, b = seg[1][axis], seg[2][axis]
        if abs(b - a) < eps:
            return []
        t = (v - a) / (b - a)
        return [t] if eps < t < 1 - eps else []
    p0, c, p1 = seg[1][axis], seg[2][axis], seg[3][axis]
    A = p0 - 2 * c + p1
    B = 2 * (c - p0)
    C = p0 - v
    ts = []
    if abs(A) < 1e-12:
        if abs(B) > 1e-12:
            ts = [-C / B]
    else:
        disc = B * B - 4 * A * C
        if disc >= 0:
            r = math.sqrt(disc)
            ts = [(-B - r) / (2 * A), (-B + r) / (2 * A)]
    return sorted(t for t in ts if eps < t < 1 - eps)


def _split_at(seg, ts):
    if not ts:
        return [seg]
    out = []
    if seg[0] == 'L':
        p0, p1 = seg[1], seg[2]
        prev = p0
        for t in ts:
            m = (p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t)
            out.append(('L', prev, m))
            prev = m
        out.append(('L', prev, p1))
        return out
    rest = seg
    tprev = 0.0
    for t in ts:
        tl = (t - tprev) / (1 - tprev)
        a, rest = _splitq(rest[1], rest[2], rest[3], tl)
        out.append(a)
        tprev = t
    out.append(rest)
    return out


def _snap(seg, axis, v, tol=1e-6):
    """Snap endpoints that should lie on the clip line exactly."""
    def s(p):
        if abs(p[axis] - v) < 1e-4:
            q = list(p)
            q[axis] = v
            return tuple(q)
        return p
    return (seg[0],) + tuple([s(seg[1])] + list(seg[2:-1]) + [s(seg[-1])])


def clip_half(contours, axis, v, keep_less):
    """Keep the part where coord[axis] <= v (keep_less) or >= v."""
    def inside(p):
        return p[axis] <= v + 1e-7 if keep_less else p[axis] >= v - 1e-7
    out = []
    for con in contours:
        pieces = []
        for seg in con:
            for sub in _split_at(seg, _roots(seg, axis, v)):
                sub = _snap(sub, axis, v)
                if sub[0] == 'L':
                    mid = ((sub[1][0] + sub[2][0]) / 2, (sub[1][1] + sub[2][1]) / 2)
                else:
                    mid = _evalq(sub[1], sub[2], sub[3], 0.5)
                pieces.append((inside(mid), sub))
        kept = [s for ok, s in pieces if ok]
        if not kept:
            continue
        if len(kept) == len(pieces):
            out.append(con)
            continue
        # rotate so we start at the first kept piece following a dropped one
        n = len(pieces)
        start = next(i for i in range(n) if pieces[i][0] and not pieces[i - 1][0])
        order = [pieces[(start + k) % n] for k in range(n)]
        res = []
        last_end = None
        for ok, s in order:
            if not ok:
                continue
            if last_end is not None and _dist(last_end, s[1]) > 1e-6:
                res.append(('L', last_end, s[1]))
            res.append(s)
            last_end = s[-1]
        if _dist(last_end, res[0][1]) > 1e-6:
            res.append(('L', last_end, res[0][1]))
        if _area(res) != 0:
            out.append(res)
    return out


def clip_rect(contours, x0=-1e9, x1=1e9, y0=-1e9, y1=1e9):
    c = contours
    if x0 > -1e8:
        c = clip_half(c, 0, x0, False)
    if x1 < 1e8:
        c = clip_half(c, 0, x1, True)
    if y0 > -1e8:
        c = clip_half(c, 1, y0, False)
    if y1 < 1e8:
        c = clip_half(c, 1, y1, True)
    return c


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


# ---------- geometry helpers ----------

def _flatten(con, n=16):
    poly = []
    for s in con:
        if s[0] == 'L':
            poly.append(s[1])
        else:
            for i in range(n):
                poly.append(_evalq(s[1], s[2], s[3], i / n))
    return poly


def _area(con):
    poly = _flatten(con)
    a = 0
    for i in range(len(poly)):
        x0, y0 = poly[i - 1]
        x1, y1 = poly[i]
        a += x0 * y1 - x1 * y0
    return a / 2


def area(con):
    return _area(con)


def bounds(contours):
    xs, ys = [], []
    for con in contours:
        for p in _flatten(con, 32):
            xs.append(p[0])
            ys.append(p[1])
    return min(xs), min(ys), max(xs), max(ys)


def rect(x0, y0, x1, y1, cw=True):
    """Rectangle contour; TrueType outer contours are clockwise."""
    p = [(x0, y0), (x0, y1), (x1, y1), (x1, y0)]
    if not cw:
        p = p[::-1]
    return [('L', p[i], p[(i + 1) % 4]) for i in range(4)]


def poly(points, cw=True):
    con = [('L', points[i], points[(i + 1) % len(points)]) for i in range(len(points))]
    if (_area(con) < 0) != cw:  # negative signed area == clockwise (y up)
        con = reverse([con])[0]
    return con


def scan_y(contours, y):
    """Filled x-intervals along the horizontal line at y (nonzero rule)."""
    cross = []
    for con in contours:
        P = _flatten(con, 64)
        for i in range(len(P)):
            (x0, y0), (x1, y1) = P[i - 1], P[i]
            if (y0 <= y < y1) or (y1 <= y < y0):
                x = x0 + (y - y0) * (x1 - x0) / (y1 - y0)
                cross.append((x, 1 if y1 > y0 else -1))
    cross.sort()
    out, w, start = [], 0, None
    for x, d in cross:
        nw = w + d
        if w == 0 and nw != 0:
            start = x
        elif w != 0 and nw == 0:
            out.append((start, x))
        w = nw
    return out


def scan_x(contours, x):
    sw = transform(contours, a=0, b=1, c=1, d=0)  # swap axes
    return scan_y(sw, x)


# ---------- writing ----------

def to_glyph(contours, overlap=True):
    pen = TTGlyphPen(None)
    for con in contours:
        segs = []
        for s in con:
            r = (s[0],) + tuple((round(p[0]), round(p[1])) for p in s[1:])
            if r[1] == r[-1] and (r[0] == 'L' or r[2] == r[1]):
                continue
            segs.append(r)
        if len(segs) < 2:
            continue
        pen.moveTo(segs[0][1])
        for s in segs:
            if s[0] == 'L':
                if s[2] != segs[0][1] or s is not segs[-1]:
                    pen.lineTo(s[2])
            else:
                pen.qCurveTo(s[2], s[3])
        pen.closePath()
    g = pen.glyph()
    if overlap and g.numberOfContours > 0:
        g.flags[0] |= 0x40  # OVERLAP_SIMPLE
    return g
