import sys, copy
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import Glyph, GlyphComponent
from geom import *

UP = dict(I='I', H='H', F='F', E='E', B='B', P='P', U='U', V='V', K='K', N='N', O='O', S='S', J='J')
LO = {k: v.lower() for k, v in UP.items()}

# Latin look-alikes: cyrillic codepoint (upper) -> latin upper; lower = +0x20 / lower()
COPIES = {0x410: 'A', 0x412: 'B', 0x415: 'E', 0x405: 'S', 0x408: 'J', 0x41A: 'K', 0x41C: 'M',
          0x41D: 'H', 0x41E: 'O', 0x420: 'P', 0x421: 'C', 0x422: 'T', 0x425: 'X'}


def lower_cp(u):
    if 0x410 <= u <= 0x42F:
        return u + 0x20
    if 0x400 <= u <= 0x40F:
        return u + 0x50
    raise ValueError


class Ctx:
    def __init__(self, font, names, h):
        self.f = font
        self.n = names
        self.h = h
        C = self.C
        I = C('I')
        self.s0, self.s1 = scan_y(I, h / 2)[0]
        self.sw = self.s1 - self.s0
        b = bounds(I)
        self.Ix0, self.Ix1 = b[0], b[2]
        self.Iadv = font['hmtx'][names['I']][0]
        # serif height: where I gets close to stem width
        y = 1
        while True:
            iv = scan_y(I, y)[0]
            if iv[1] - iv[0] < self.sw + 3:
                break
            y += 1
        self.serif_h = y
        E = C('E')
        ivs = scan_y(transform(E, a=0, b=1, c=1, d=0), self.s1 + 60)  # y-intervals at x
        ivs = sorted(scan_x(E, self.s1 + 60))
        self.bot_bar = ivs[0]
        self.mid_bar = ivs[1]
        self.top_bar = ivs[-1]
        self.hb = self.top_bar[1] - self.top_bar[0]
        N = C('N')
        n0 = scan_y(N, h / 2)[0]
        self.tv = n0[1] - n0[0]  # thin vertical
        V = C('V')
        v = scan_y(V, h / 2)
        self.td = v[1][1] - v[1][0]  # thin diagonal, horizontal width
        self.desc = round(0.21 * h)
        hs = scan_y(self.C('H'), 0.25 * h)
        self.DH = hs[1][0] - hs[0][0]

    def C(self, key):
        return get_contours(self.f, self.n.get(key, key))

    def adv(self, key):
        return self.f['hmtx'][self.n.get(key, key)][0]

    def I_at(self, dx):
        return translate(self.C('I'), dx, 0)


# ---------------- constructions -----------------
# each returns (contours, advance)

def remove_band(cons, y0, y1, M):
    low = clip_rect(cons, y1=y0 - M)
    high = clip_rect(cons, y0=y1 + M)
    fill = [rect(a, y0 - M - 1, b, y1 + M + 1) for a, b in scan_y(cons, y0 - M - 3)]
    return low + high + fill


def make_Ge(c):  # Г
    F = c.C('F')
    iv = sorted(scan_x(F, c.s1 + 0.1 * c.h))
    cut = (iv[1][1] + iv[-1][0]) / 2
    sc = (c.s0 + c.s1) / 2
    fs = scan_y(F, cut - 5)[0]
    stem = translate(clip_rect(c.C('I'), y1=cut + 5), (fs[0] + fs[1]) / 2 - sc, 0)
    out = clip_rect(F, y0=cut) + stem
    return out, c.adv('F') - 15


def make_Pe(c, D=None):  # П
    D = D or round(0.93 * c.DH)
    out = c.I_at(0) + c.I_at(D)
    out.append(rect(c.s0, c.h - c.hb, D + c.s1, c.h))
    return out, D + c.Iadv


def make_Sha(c):  # Ш
    D = round(0.77 * c.DH)
    out = c.I_at(0) + c.I_at(D) + c.I_at(2 * D)
    out.append(rect(c.s0, 0, 2 * D + c.s1, c.hb))
    return out, 2 * D + c.Iadv


def make_Tse(c):  # Ц
    D = round(0.89 * c.DH)
    out = c.I_at(0) + c.I_at(D)
    xe = D + c.Ix1
    out.append(rect(c.s0, 0, xe, c.hb))
    dw = round(c.sw * 0.85)
    out.append(poly([(xe - dw, c.hb), (xe, c.hb), (xe, -c.desc), (xe - dw * 0.55, -c.desc)]))
    return out, D + c.Iadv + 10


def make_Dzhe(c):  # Џ
    D = round(0.89 * c.DH)
    out = c.I_at(0) + c.I_at(D)
    out.append(rect(c.s0, 0, D + c.s1, c.hb))
    mid = (c.s0 + D + c.s1) / 2
    dw = c.sw * 0.8
    out.append(rect(mid - dw / 2, -c.desc, mid + dw / 2, c.hb))
    return out, D + c.Iadv


def make_I(c):  # И
    D = c.DH
    out = c.I_at(0) + c.I_at(D)
    tw = c.td * 1.05
    a = c.s1  # inner edge left stem
    b = D + c.s0  # inner edge right stem
    out.append(poly([(a - 0.35 * tw, 0), (a + 0.65 * tw, 0), (b + 0.35 * tw, c.h), (b - 0.65 * tw, c.h)]))
    return out, D + c.Iadv


def foot(c, xc):
    """bottom serif of I centred at xc (stem stub only)"""
    I = clip_rect(c.C('I'), y1=c.serif_h + 15)
    sc = (c.s0 + c.s1) / 2
    return translate(I, xc - sc, 0)


def leg(c, xb, xt, w, y0=0, y1=None):
    y1 = c.h if y1 is None else y1
    return poly([(xb, y0), (xb + w, y0), (xt + w, y1), (xt, y1)])


def make_El(c, D=None, with_stem=True):  # Л
    D = D or round(0.83 * c.DH)
    lw = (c.sw + c.td) / 2 * 1.05
    xb = c.s0 - 0.05 * c.h          # leg bottom-left
    xt = xb + 0.27 * c.h            # leg top-left
    out = [leg(c, xb, xt, lw)]
    out += foot(c, xb + lw / 2 + 2)
    out.append(rect(xt, c.h - c.hb, D + c.s1, c.h))
    if with_stem:
        out += c.I_at(D)
    return out, D + c.Iadv


def make_De(c):  # Д
    h = c.h
    lw = (c.sw + c.td) / 2 * 1.05
    x0 = c.Ix0 - 0.02 * h               # base bar left end
    xb = x0 + 0.08 * h                 # leg bottom-left
    xt = xb + 0.25 * h
    D = round(0.74 * c.DH)
    sx1 = D + c.s1
    xe = sx1 + (c.Ix1 - c.s1) * 0.6     # base right end
    I = clip_rect(c.I_at(D), y0=h * 0.5)
    out = [leg(c, xb, xt, lw)] + I
    out.append(rect(D + c.s0, 0, sx1, h * 0.5 + 2))
    out.append(rect(xt, h - c.hb, sx1, h))
    bb = c.hb * 1.25
    out.append(rect(x0, 0, xe, bb))
    dw = c.sw * 0.8
    out.append(poly([(x0, bb), (x0 + dw, bb), (x0 + dw * 0.55, -c.desc), (x0, -c.desc)]))
    out.append(poly([(xe - dw, bb), (xe, bb), (xe, -c.desc), (xe - dw * 0.55, -c.desc)]))
    return out, xe + (c.Iadv - c.Ix1)


def soft(c):  # Ь  = P flipped vertically
    return mirror_y(c.C('P'), c.h / 2), c.adv('P')


def make_Lje(c):
    D = round(0.66 * c.DH)
    el, _ = make_El(c, D=D, with_stem=False)
    b, adv = soft(c)
    return el + translate(b, D, 0), D + adv - 10


def make_Nje(c):
    D = round(0.89 * c.DH)
    b, adv = soft(c)
    bb = bounds(b)
    y0, y1 = min(scan_x(b, c.s1 + 0.14 * c.h), key=lambda iv: abs((iv[0] + iv[1]) / 2 - 0.52 * c.h))
    out = c.I_at(0) + translate(b, D, 0)
    out.append(rect(c.s1 - 2, y0, D + c.s0 + 2, y1))
    return out, D + adv - 10


def make_Be(c):  # Б
    b, adv = soft(c)
    E = clip_rect(c.C('E'), y0=c.h * 0.72)
    return b + E, max(adv, c.adv('E'))


def make_Che(c):  # Ч
    U = c.C('U')
    h = c.h
    ub = bounds(U)
    l0, l1 = scan_y(U, 0.6 * h)[0]
    r0, r1 = scan_y(U, 0.6 * h)[1]
    # where the left stem starts to curve
    y = 0.6 * h
    while y > 0 and abs(scan_y(U, y)[0][1] - l1) < 0.5:
        y -= 2
    yk = y + 8
    ty = 0.40 * h - ub[1]
    delta = 0.09 * h
    mid = (l0 + r1) / 2
    bowl = clip_rect(U, y1=yk)
    bl = clip_rect(bowl, x1=mid - delta / 2)
    br = translate(clip_rect(bowl, x0=mid + delta / 2), -delta, 0)
    bowl = translate(bl + br, 0, ty)
    upper = clip_rect(U, x1=mid, y0=yk + ty - 2)
    # thick right stem centred on U's (shifted) right stem
    rc = (r0 + r1) / 2 - delta
    stem = c.I_at(rc - (c.s0 + c.s1) / 2)
    return upper + bowl + stem, c.adv('U') - delta


def make_Zhe(c):  # Ж
    K = c.C('K')
    kb = bounds(K)
    sc = (c.s0 + c.s1) / 2
    right = clip_rect(K, x0=sc)
    left = mirror_x(right, sc)
    rsb = c.adv('K') - kb[2]
    shift = (kb[2] - sc) - sc + rsb + (sc - kb[0]) * 0  # left extent -> rsb
    shift = rsb - (2 * sc - kb[2])
    out = translate(right + left, shift, 0)
    return out, kb[2] + shift + rsb


def make_Ze(c):  # З
    B = c.C('B')
    h = c.h
    xc = c.s1 + 0.04 * h
    m = sorted(scan_x(B, c.s1 + 0.15 * h))
    mb = m[1]  # middle bar
    band = (mb[0] - 0.05 * h, mb[1] + 0.05 * h)
    xc2 = xc + 0.08 * h
    a = clip_rect(B, x0=xc, y1=band[0])
    b2 = clip_rect(B, x0=xc, y0=band[1])
    mid = clip_rect(B, x0=xc2, y0=band[0], y1=band[1])
    out = a + b2 + mid
    bw = c.tv * 1.1
    top = sorted(scan_x(B, xc + 5))
    out.append(rect(xc, h - 0.16 * h, xc + bw, top[-1][1]))
    out.append(rect(xc, top[0][0], xc + bw, 0.15 * h))
    lsb = 0.06 * h
    out = translate(out, lsb - xc, 0)
    bb = bounds(out)
    return out, bb[2] + (c.adv('B') - bounds(B)[2])


def make_Ef(c):  # Ф
    O = c.C('O')
    h = c.h
    x0, y0, x1, y1 = bounds(O)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    dx, dy = 0.085 * h, 0.14 * h
    q = []
    q += translate(clip_rect(O, x1=cx - dx, y1=cy - dy), dx, dy)
    q += translate(clip_rect(O, x0=cx + dx, y1=cy - dy), -dx, dy)
    q += translate(clip_rect(O, x1=cx - dx, y0=cy + dy), dx, -dy)
    q += translate(clip_rect(O, x0=cx + dx, y0=cy + dy), -dx, -dy)
    q = translate(q, -dx, 0)
    sc = (c.s0 + c.s1) / 2
    q += c.I_at(cx - dx - sc)
    return q, c.adv('O') - 2 * dx


def make_U(c):  # У
    V = c.C('V')
    h = c.h
    vb = bounds(V)
    ys = 0.8 * h
    v0 = 0.24 * h
    k = (ys - v0) / (ys - vb[1])

    def fn(p):
        if p[1] < ys:
            return (p[0], ys - (ys - p[1]) * k)
        return p
    V2 = map_points(V, fn)
    ya, yb = v0 + 0.36 * h, v0 + 0.5 * h
    A, B = scan_y(V2, ya)[-1], scan_y(V2, yb)[-1]
    sl = lambda y, i: A[i] + (y - ya) * (B[i] - A[i]) / (yb - ya)
    tail = poly([(sl(0, 0), 0), (sl(0, 1), 0), (sl(ya, 1), ya), (sl(ya, 0), ya)])
    xc = (sl(0, 0) + sl(0, 1)) / 2
    out = V2 + [tail] + foot(c, xc)
    bb = bounds(out)
    shift = 0
    if bb[0] < c.Ix0 * 0.3:
        shift = c.Ix0 * 0.3 - bb[0]
    return translate(out, shift, 0), c.adv('V') + shift


BUILDERS = {0x413: make_Ge, 0x41F: make_Pe, 0x428: make_Sha, 0x426: make_Tse, 0x40F: make_Dzhe,
            0x418: make_I, 0x41B: make_El, 0x414: make_De, 0x409: make_Lje, 0x40A: make_Nje,
            0x411: make_Be, 0x427: make_Che, 0x416: make_Zhe, 0x417: make_Ze, 0x424: make_Ef,
            0x423: make_U}
# accented: target -> (base cp, mark)
ACCENTED = {0x403: (0x413, 'acutecomb'), 0x40C: (0x41A, 'acutecomb'),
            0x400: (0x415, 'gravecomb'), 0x40D: (0x418, 'gravecomb')}


def gname(u):
    return 'uni%04X' % u


def add_glyphs(font):
    glyf = font['glyf']
    hmtx = font['hmtx']
    order = font.getGlyphOrder()
    new = {}

    def put(name, glyph, adv):
        glyph.recalcBounds(glyf) if not glyph.isComposite() else None
        glyf[name] = glyph
        if name not in order:
            order.append(name)
        new[name] = adv

    up = Ctx(font, UP, 700)
    lo = Ctx(font, LO, font['glyf']['h'].yMax)
    for u, lat in COPIES.items():
        for cp, src in ((u, lat), (lower_cp(u), lat.lower())):
            g = Glyph()
            g.numberOfContours = -1
            comp = GlyphComponent()
            comp.glyphName = src
            comp.x = comp.y = 0
            comp.flags = 0x4  # ROUND_XY_TO_GRID
            g.components = [comp]
            put(gname(cp), g, hmtx[src][0])
    for u, fn in BUILDERS.items():
        for cp, ctx in ((u, up), (lower_cp(u), lo)):
            cons, adv = fn(ctx)
            put(gname(cp), to_glyph(cons), round(adv))
    font.setGlyphOrder(order)
    glyf.glyphOrder = order
    for name, adv in new.items():
        g = glyf[name]
        if g.isComposite():
            g.recalcBounds(glyf)
        hmtx[name] = (adv, getattr(g, 'xMin', 0))
    # accented composites
    for u, (base, mark) in ACCENTED.items():
        for cp, bcp, ref in ((u, base, 'E'), (lower_cp(u), lower_cp(base), 'e')):
            refname = ref + ('acute' if mark == 'acutecomb' else 'grave')
            dy = [c for c in glyf[refname].components if c.glyphName == mark][0].y
            bg = glyf[gname(bcp)]
            bg.recalcBounds(glyf)
            mg = glyf[mark]
            mg.recalcBounds(glyf)
            bx = (bg.xMin + bg.xMax) / 2
            if u == 0x403:  # Г: centre over the stem + arm, slightly right of the stem
                bx = (bg.xMin + bg.xMax) / 2 + 10
            dx = round(bx - (mg.xMin + mg.xMax) / 2)
            g = Glyph()
            g.numberOfContours = -1
            comps = []
            for gn, x, y in ((gname(bcp), 0, 0), (mark, dx, dy)):
                cc = GlyphComponent()
                cc.glyphName, cc.x, cc.y, cc.flags = gn, x, y, 0x4
                comps.append(cc)
            g.components = comps
            name = gname(cp)
            glyf[name] = g
            if name not in order:
                order.append(name)
            font.setGlyphOrder(order)
            glyf.glyphOrder = order
            g.recalcBounds(glyf)
            hmtx[name] = (hmtx[gname(bcp)][0], g.xMin)
    # cmap
    for t in font['cmap'].tables:
        if t.isUnicode():
            for name in order:
                if name.startswith('uni04') or name.startswith('uni040'):
                    t.cmap[int(name[3:], 16)] = name
    return order


if __name__ == '__main__':
    f = TTFont(sys.argv[1])
    add_glyphs(f)
    f.save(sys.argv[2])
