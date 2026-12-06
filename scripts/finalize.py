import copy, os
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from fontTools.ttLib.tables import otTables as ot
import build

SRC = 'Cinzel[wght].ttf'  # download from https://github.com/NDISCOVER/Cinzel (fonts/variable)
FAM = 'Cinzel MK'
WEIGHTS = [(400, 'Regular'), (500, 'Medium'), (600, 'SemiBold'), (700, 'Bold'), (800, 'ExtraBold'), (900, 'Black')]

# kerning twins (upper): cp -> (left-side twin, right-side twin)
TW = {0x410: 'AA', 0x412: 'HB', 0x415: 'HE', 0x405: 'SS', 0x408: 'JJ', 0x41A: 'HK', 0x41C: 'MM',
      0x41D: 'HH', 0x41E: 'OO', 0x420: 'HP', 0x421: 'CC', 0x422: 'TT', 0x425: 'XX',
      0x413: 'HT', 0x403: 'HT', 0x41F: 'HH', 0x428: 'HH', 0x426: 'HH', 0x40F: 'HH', 0x418: 'HH',
      0x40D: 'HH', 0x400: 'HE', 0x40C: 'HK', 0x41B: 'AH', 0x414: 'AH', 0x409: 'AB', 0x40A: 'HB',
      0x411: 'HB', 0x427: 'UH', 0x416: 'XK', 0x417: 'SB', 0x424: 'OO', 0x423: 'YY'}


def twins():
    left, right = {}, {}
    for u, (l, r) in TW.items():
        left[build.gname(u)] = l
        right[build.gname(u)] = r
        lu = build.lower_cp(u)
        left[build.gname(lu)] = l.lower()
        right[build.gname(lu)] = r.lower()
    return left, right


def kern(font):
    left, right = twins()
    gpos = font['GPOS'].table
    order = {g: i for i, g in enumerate(font.getGlyphOrder())}
    news = sorted(left, key=order.get)
    for lk in gpos.LookupList.Lookup:
        if lk.LookupType != 2:
            continue
        for st in lk.SubTable:
            cov = st.Coverage.glyphs
            if st.Format == 1:
                idx = {g: i for i, g in enumerate(cov)}
                # add new second glyphs to every pair set
                for ps in st.PairSet:
                    by2 = {r.SecondGlyph: r for r in ps.PairValueRecord}
                    for n in news:
                        if left[n] in by2:
                            r = copy.deepcopy(by2[left[n]])
                            r.SecondGlyph = n
                            ps.PairValueRecord.append(r)
                    ps.PairValueRecord.sort(key=lambda r: order[r.SecondGlyph])
                    ps.PairValueCount = len(ps.PairValueRecord)
                for n in news:
                    if right[n] in idx:
                        cov.append(n)
                        st.PairSet.append(copy.deepcopy(st.PairSet[idx[right[n]]]))
                # keep coverage sorted with its parallel array
                pairs = sorted(zip(cov, st.PairSet), key=lambda p: order[p[0]])
                st.Coverage.glyphs = [p[0] for p in pairs]
                st.PairSet = [p[1] for p in pairs]
                st.PairSetCount = len(st.PairSet)
            else:
                c1 = st.ClassDef1.classDefs
                c2 = st.ClassDef2.classDefs
                cset = set(cov)
                for n in news:
                    if right[n] in cset:
                        cov.append(n)
                        if right[n] in c1:
                            c1[n] = c1[right[n]]
                    if left[n] in c2:
                        c2[n] = c2[left[n]]
                st.Coverage.glyphs = sorted(cov, key=order.get)


def scripts(font):
    for tag in ('GSUB', 'GPOS'):
        t = font[tag].table
        recs = t.ScriptList.ScriptRecord
        if any(r.ScriptTag == 'cyrl' for r in recs):
            continue
        src = next(r for r in recs if r.ScriptTag == 'DFLT')
        nr = ot.ScriptRecord()
        nr.ScriptTag = 'cyrl'
        nr.Script = copy.deepcopy(src.Script)
        recs.append(nr)
        recs.sort(key=lambda r: r.ScriptTag)
        t.ScriptList.ScriptCount = len(recs)


def ss02(font):
    """'Lowercase as uppercase' set: map new lowercase to new uppercase."""
    gsub = font['GSUB'].table
    names = set(font.getGlyphOrder())
    for fr in gsub.FeatureList.FeatureRecord:
        if fr.FeatureTag != 'ss02':
            continue
        for li in fr.Feature.LookupListIndex:
            lk = gsub.LookupList.Lookup[li]
            if lk.LookupType != 1:
                continue
            for st in lk.SubTable:
                if st.mapping.get('a') == 'A':
                    for u in list(TW):
                        lo, up = build.gname(build.lower_cp(u)), build.gname(u)
                        if lo in names and up in names:
                            st.mapping[lo] = up


def gdef(font):
    cd = font['GDEF'].table.GlyphClassDef.classDefs
    for g in font.getGlyphOrder():
        if g.startswith('uni04') and g not in cd:
            cd[g] = 1


def names(font, style, wght):
    nm = font['name']
    ribbi = style in ('Regular', 'Bold')
    fam = FAM if ribbi else f'{FAM} {style}'
    sub = style if ribbi else 'Regular'
    ps = f"{FAM.replace(' ', '')}-{style}"
    for rec in list(nm.names):
        if rec.nameID in (1, 2, 3, 4, 6, 16, 17, 25) or rec.nameID >= 256:
            nm.removeNames(nameID=rec.nameID)
    nm.setName(fam, 1, 3, 1, 0x409)
    nm.setName(sub, 2, 3, 1, 0x409)
    nm.setName(f'2.000;MK;{ps}', 3, 3, 1, 0x409)
    nm.setName(f'{FAM} {style}', 4, 3, 1, 0x409)
    nm.setName(ps, 6, 3, 1, 0x409)
    if not ribbi:
        nm.setName(FAM, 16, 3, 1, 0x409)
        nm.setName(style, 17, 3, 1, 0x409)
    old = nm.getDebugName(0)
    nm.setName(old + '. Macedonian Cyrillic extension added (modified version, not the original Cinzel).', 0, 3, 1, 0x409)
    nm.setName('Cinzel with Macedonian Cyrillic (А–Ш, а–ш, Ѐ, Ѝ) built from Cinzel\'s own letterforms.', 10, 3, 1, 0x409)
    # drop Mac-platform names to avoid stale family names
    nm.names = [n for n in nm.names if n.platformID == 3]
    os2 = font['OS/2']
    os2.usWeightClass = wght
    sel = os2.fsSelection & ~0b1100001  # clear italic, bold, regular
    hs = font['head']
    if style == 'Bold':
        sel |= 0x20
        hs.macStyle = 1
    else:
        hs.macStyle = 0
        if style == 'Regular':
            sel |= 0x40
    os2.fsSelection = sel
    os2.ulCodePageRange1 |= 1 << 2  # Cyrillic 1251
    os2.ulUnicodeRange1 |= 1 << 9  # Cyrillic


def main(outdir):
    os.makedirs(outdir, exist_ok=True)
    for wght, style in WEIGHTS:
        vf = TTFont(SRC)
        f = instancer.instantiateVariableFont(vf, {'wght': wght})
        for t in ('STAT',):
            if t in f:
                del f[t]
        build.add_glyphs(f)
        kern(f)
        scripts(f)
        ss02(f)
        gdef(f)
        names(f, style, wght)
        out = os.path.join(outdir, f"{FAM.replace(' ', '')}-{style}.ttf")
        f.save(out)
        print('saved', out)


if __name__ == '__main__':
    main('../fonts/ttf')
