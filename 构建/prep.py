# -*- coding: utf-8 -*-
"""把 DataV 官方省级 GeoJSON 整理成地图页面用的紧凑数据。
只用标准库：道格拉斯-普克抽稀 + 标签锚点（不可达极点近似）+ 面积。
"""
import json, math, os, sys

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cn_full.json')
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data.js')

R = 6378137.0

def merc(lng, lat):
    x = math.radians(lng) * R
    lat = max(-85.0, min(85.0, lat))
    y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * R
    return x, y

def inv_merc(x, y):
    lng = math.degrees(x / R)
    lat = math.degrees(2 * math.atan(math.exp(y / R)) - math.pi / 2)
    return lng, lat

def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)
    t = 0.0 if t < 0 else (1.0 if t > 1 else t)
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))

def dp(pts, tol):
    """道格拉斯-普克，pts 为 (x,y) 列表（投影平面）。"""
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        ax, ay = pts[i]
        bx, by = pts[j]
        dmax, idx = -1.0, -1
        dx, dy = bx - ax, by - ay
        norm = math.hypot(dx, dy)
        for k in range(i + 1, j):
            px, py = pts[k]
            if norm == 0:
                d = math.hypot(px - ax, py - ay)
            else:
                d = abs(dy * px - dx * py + bx * ay - by * ax) / norm
            if d > dmax:
                dmax, idx = d, k
        if dmax > tol:
            keep[idx] = True
            stack.append((i, idx))
            stack.append((idx, j))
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
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside

def geom_centroid(ring):
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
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
    return (cx / (6 * a), cy / (6 * a))


def label_anchor(ring):
    """面积质心在内就用质心，否则退化为不可达极点（离边界最远点）。"""
    gx, gy = geom_centroid(ring)
    if pip(gx, gy, ring):
        return gx, gy
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    w, h = x1 - x0, y1 - y0
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    best, bestd = None, -1.0
    step = max(w, h) / 34.0
    if step <= 0:
        return cx, cy
    segs = [(ring[i], ring[(i + 1) % len(ring)]) for i in range(len(ring))]
    nx = int(w / step) + 1
    ny = int(h / step) + 1
    for gx in range(nx + 1):
        px = x0 + gx * step
        for gy in range(ny + 1):
            py = y0 + gy * step
            if not pip(px, py, ring):
                continue
            d = min(seg_dist(px, py, a[0], a[1], b[0], b[1]) for a, b in segs)
            # 轻微偏向几何中心，避免标签贴在海角
            d -= math.hypot(px - cx, py - cy) * 0.0015
            if d > bestd:
                bestd, best = d, (px, py)
    return best if best else (cx, cy)

CAPITALS = {
    '北京市': '北京', '天津市': '天津', '河北省': '石家庄', '山西省': '太原',
    '内蒙古自治区': '呼和浩特', '辽宁省': '沈阳', '吉林省': '长春', '黑龙江省': '哈尔滨',
    '上海市': '上海', '江苏省': '南京', '浙江省': '杭州', '安徽省': '合肥',
    '福建省': '福州', '江西省': '南昌', '山东省': '济南', '河南省': '郑州',
    '湖北省': '武汉', '湖南省': '长沙', '广东省': '广州', '广西壮族自治区': '南宁',
    '海南省': '海口', '重庆市': '重庆', '四川省': '成都', '贵州省': '贵阳',
    '云南省': '昆明', '西藏自治区': '拉萨', '陕西省': '西安', '甘肃省': '兰州',
    '青海省': '西宁', '宁夏回族自治区': '银川', '新疆维吾尔自治区': '乌鲁木齐',
    '台湾省': '台北', '香港特别行政区': '香港', '澳门特别行政区': '澳门',
}

SHORT = {
    '内蒙古自治区': '内蒙古', '广西壮族自治区': '广西', '西藏自治区': '西藏',
    '宁夏回族自治区': '宁夏', '新疆维吾尔自治区': '新疆', '香港特别行政区': '香港',
    '澳门特别行政区': '澳门',
}

# 少数狭长/凹陷省区，几何质心落在不理想位置，按地图制图惯例指定标注点（仍在省内）
ANCHOR_OVERRIDE = {
    '甘肃省': [100.55, 38.25],   # 河西走廊中段
    '内蒙古自治区': [113.2, 44.1],
}

def short(name):
    if name in SHORT:
        return SHORT[name]
    for suf in ('维吾尔自治区', '壮族自治区', '回族自治区', '自治区', '特别行政区', '省', '市'):
        if name.endswith(suf):
            return name[:-len(suf)]
    return name

src = json.load(open(SRC, encoding='utf-8'))
out = []
TOL = 12.0  # 米，约等于 z=10 时 0.4 像素，避免无谓顶点

for f in src['features']:
    p = f['properties']
    name = p.get('name') or ''
    g = f['geometry']
    if g['type'] == 'Polygon':
        polys = [g['coordinates']]
    else:
        polys = g['coordinates']
    rings_out, main_ring, main_a = [], None, -1.0
    for poly in polys:
        ring = poly[0]
        mpts = [merc(c[0], c[1]) for c in ring]
        s = dp(mpts, TOL)
        if len(s) < 4:
            continue
        a = abs(ring_area([q[0] for q in s], [q[1] for q in s]))
        if a > main_a:
            main_a, main_ring = a, s
        rings_out.append([[round(inv_merc(q[0], q[1])[0], 4), round(inv_merc(q[0], q[1])[1], 4)] for q in s])
    if not rings_out:
        continue

    anchor = label_anchor(main_ring)
    lng, lat = inv_merc(anchor[0], anchor[1])
    if name in ANCHOR_OVERRIDE:
        lng, lat = ANCHOR_OVERRIDE[name]
    rec = {
        'n': name,
        'sn': short(name) if name else '',
        'cap': CAPITALS.get(name, ''),
        'ad': p.get('adcode'),
        'c': [round(p['center'][0], 4), round(p['center'][1], 4)] if p.get('center') else None,
        'cn': p.get('childrenNum'),
        'a': [round(lng, 4), round(lat, 4)],
        'p': rings_out,
    }
    if not name:
        rec['cx'] = True  # 南海诸岛/九段线
    out.append(rec)

# ---------- 相邻关系 + 相邻省份不同色 ----------
def cells(rec, nd):
    s = set()
    for ring in rec['p']:
        for lng, lat in ring:
            s.add((round(lng, nd), round(lat, nd)))
    return s

named = [r for r in out if r['n']]
cells3 = {r['n']: cells(r, 3) for r in named}
cells2 = {r['n']: cells(r, 2) for r in named}
adj = {r['n']: set() for r in named}
names = [r['n'] for r in named]
for i in range(len(names)):
    for j in range(i + 1, len(names)):
        a, b = names[i], names[j]
        if (cells3[a] & cells3[b]) or (cells2[a] & cells2[b]):
            adj[a].add(b)
            adj[b].add(a)

# 只用 4 个色相相距很远的基色（地图四色定理够用），保证相邻省一眼可分
PALETTE = ['#4f83ea', '#e0934a', '#37b58a', '#b472e8',
           '#e8709b', '#8fd35f', '#2fd0d8', '#e8c65b']
order = sorted(named, key=lambda r: -len(adj[r['n']]))
color_of = {}
for r in order:
    used = {color_of[n] for n in adj[r['n']] if n in color_of}
    pick = next(i for i in range(len(PALETTE)) if i not in used)
    color_of[r['n']] = pick
import colorsys

def jitter(hexcolor, i):
    r0, g0, b0 = (int(hexcolor[k:k + 2], 16) / 255.0 for k in (1, 3, 5))
    h, l, s = colorsys.rgb_to_hls(r0, g0, b0)
    h = (h + ((i % 5) - 2) * 0.012) % 1.0         # ±4° 色相微调
    l = min(0.72, max(0.42, l + ((i % 3) - 1) * 0.03))
    r1, g1, b1 = colorsys.hls_to_rgb(h, l, s)
    return '#%02x%02x%02x' % (round(r1 * 255), round(g1 * 255), round(b1 * 255))

for i, r in enumerate(named):
    r['col'] = color_of[r['n']]
    r['fill'] = jitter(PALETTE[r['col']], i)

out.sort(key=lambda r: (r['n'] != '', r['ad'] or 0))
body = json.dumps(out, ensure_ascii=False, separators=(',', ':'))
with open(OUT, 'w', encoding='utf-8') as fp:
    fp.write('window.CN_GEO = ')
    fp.write(body)
    fp.write(';\n')

print('features:', len(out), 'bytes:', len(body.encode('utf-8')))
print('用色数:', len(set(color_of.values())))
for r in named:
    print(r['n'], 'col=%d' % r['col'], '邻:', ' '.join(sorted(adj[r['n']])))
