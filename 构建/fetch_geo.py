# -*- coding: utf-8 -*-
"""下载地级市 / 区县两级边界，简化后输出成按需加载的 geo/*.js 分块。

- geo/c{省adcode}.js   -> window.CITY['{省adcode}'] = [市...]
- geo/d{市adcode}.js   -> window.DIST['{市adcode}'] = [区县...]
每个要素: {n:名称, ad:adcode, c:[lng,lat]中心, a:[lng,lat]标签锚点, p:[环...]}
"""
import json, os, sys, time, math, urllib.request, urllib.error

D = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(D, 'cache')
GEO = os.path.join(D, 'geo')
os.makedirs(CACHE, exist_ok=True)
os.makedirs(GEO, exist_ok=True)

R = 6378137.0
TOL_CITY = 30.0    # m
TOL_DIST = 40.0

def merc(lng, lat):
    x = math.radians(lng) * R
    y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * R
    return x, y

def inv_merc(x, y):
    return (math.degrees(x / R),
            math.degrees(2 * math.atan(math.exp(y / R)) - math.pi / 2))

def dp(pts, tol):
    if len(pts) < 4:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        ax, ay = pts[i]; bx, by = pts[j]
        dx, dy = bx - ax, by - ay
        norm = math.hypot(dx, dy)
        dmax, idx = -1.0, -1
        for k in range(i + 1, j):
            px, py = pts[k]
            d = math.hypot(px - ax, py - ay) if norm == 0 else abs(dy * px - dx * py + bx * ay - by * ax) / norm
            if d > dmax:
                dmax, idx = d, k
        if dmax > tol:
            keep[idx] = True
            stack.append((i, idx)); stack.append((idx, j))
    return [p for p, k in zip(pts, keep) if k]

def ring_area(xs, ys):
    s = 0.0
    n = len(xs)
    for i in range(n):
        j = (i + 1) % n
        s += xs[i] * ys[j] - xs[j] * ys[i]
    return s / 2.0

def pip(x, y, ring):
    inside = False
    n = len(ring); j = n - 1
    for i in range(n):
        xi, yi = ring[i]; xj, yj = ring[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside

def anchor_of(ring):
    xs = [p[0] for p in ring]; ys = [p[1] for p in ring]
    a = ring_area(xs, ys)
    if abs(a) < 1e-9:
        return (sum(xs) / len(xs), sum(ys) / len(ys))
    cx = cy = 0.0
    n = len(ring)
    for i in range(n):
        j = (i + 1) % n
        f = xs[i] * ys[j] - xs[j] * ys[i]
        cx += (xs[i] + xs[j]) * f
        cy += (ys[i] + ys[j]) * f
    cx, cy = cx / (6 * a), cy / (6 * a)
    if pip(cx, cy, ring):
        return cx, cy
    return (cx, cy)

def fetch(adcode):
    p = os.path.join(CACHE, f'{adcode}_full.json')
    if os.path.exists(p) and os.path.getsize(p) > 200:
        return json.load(open(p, encoding='utf-8'))
    url = f'https://geo.datav.aliyun.com/areas_v3/bound/{adcode}_full.json'
    for attempt in range(6):
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            req = urllib.request.Request(url, headers={'User-Agent': 'ChinaMapBuilder/1.0'})
            with opener.open(req, timeout=60) as r:
                data = r.read()
            json.loads(data.decode('utf-8'))
            open(p, 'wb').write(data)
            time.sleep(0.7)                     # 阿里云对连续请求有连接级限流
            return json.loads(data.decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                open(p, 'wb').write(b'{"type":"FeatureCollection","features":[]}')  # 叶子节点：无下级
                return {'features': []}
            print('   retry', adcode, e, file=sys.stderr)
            time.sleep(4.0 * (attempt + 1))
        except Exception as e:
            print('   retry', adcode, e, file=sys.stderr)
            time.sleep(4.0 * (attempt + 1))
    return None

def convert(src, tol):
    out = []
    for f in src.get('features', []):
        pr = f.get('properties') or {}
        name = pr.get('name') or ''
        if not name:
            continue
        g = f.get('geometry') or {}
        if not g.get('coordinates'):
            continue
        polys = [g['coordinates']] if g['type'] == 'Polygon' else g['coordinates']
        rings, main, main_a = [], None, -1.0
        for poly in polys:
            r0 = poly[0]
            m = [merc(c[0], c[1]) for c in r0]
            s = dp(m, tol)
            if len(s) < 4:
                continue
            a = abs(ring_area([q[0] for q in s], [q[1] for q in s]))
            if a > main_a:
                main_a, main = a, s
            rings.append([[round(inv_merc(q[0], q[1])[0], 4), round(inv_merc(q[0], q[1])[1], 4)] for q in s])
        if not rings:
            continue
        anc = anchor_of(main)
        rec = {
            'n': name,
            'ad': pr.get('adcode'),
            'c': [round(pr['center'][0], 4), round(pr['center'][1], 4)] if pr.get('center') else None,
            'a': [round(inv_merc(anc[0], anc[1])[0], 4), round(inv_merc(anc[0], anc[1])[1], 4)],
            'p': rings,
        }
        out.append(rec)
    return out

def write_chunk(path, varname, key, data):
    with open(path, 'w', encoding='utf-8') as fp:
        fp.write(f"window.{varname}=window.{varname}||{{}};window.{varname}['{key}']=")
        fp.write(json.dumps(data, ensure_ascii=False, separators=(',', ':')))
        fp.write(';\n')

def main():
    root = json.load(open(os.path.join(D, 'cn_full.json'), encoding='utf-8'))
    provs = []
    for f in root['features']:
        pr = f['properties']
        if pr.get('name'):
            provs.append((pr['name'], pr['adcode']))
    print('省级', len(provs))
    cities = []
    for i, (name, ad) in enumerate(provs):
        src = fetch(ad)
        if not src:
            print('  fail', name); continue
        data = convert(src, TOL_CITY)
        write_chunk(os.path.join(GEO, f'c{ad}.js'), 'CITY', str(ad), data)
        print(f'[{i+1}/{len(provs)}] {name} 市/区 {len(data)}')
        for c in data:
            cities.append((ad, c['n'], c['ad']))
    print('地级单元', len(cities))
    todo = [c for c in cities]
    for i, (pad, cn, cad) in enumerate(todo):
        if not cad:
            continue
        src = fetch(cad)
        if not src:
            continue
        data = convert(src, TOL_DIST)
        if not data:
            continue
        write_chunk(os.path.join(GEO, f'd{cad}.js'), 'DIST', str(cad), data)
        if (i + 1) % 20 == 0:
            print(f'  [{i+1}/{len(todo)}] {cad} {cn} 区县 {len(data)}', flush=True)
    print('done', len(os.listdir(GEO)), 'chunks')

if __name__ == '__main__':
    main()
