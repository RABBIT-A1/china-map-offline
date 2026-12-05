# -*- coding: utf-8 -*-
"""从 Wikidata 结果生成 transport.js：
- 火车站：用 12306 官方站名表校对，只留真正的铁路客运站
- 机场：保留名称与 IATA 码
- 全部点都做一次「在中国省级行政区内」判定，剔掉边境外的
"""
import json, os, re

D = os.path.dirname(os.path.abspath(__file__))

def load(p):
    s = open(p, encoding='utf-8').read()
    if '=' in s[:40]:
        s = s.split('=', 1)[1].rstrip(';\n')
    return json.loads(s)

DATA = os.path.join(D, 'data.js')
if not os.path.exists(DATA):
    DATA = os.path.join(os.path.dirname(D), 'data.js')
prov = [r for r in load(DATA) if r.get('n')]

def pip(lng, lat, ring):
    ins = False
    n = len(ring); j = n - 1
    for i in range(n):
        xi, yi = ring[i]; xj, yj = ring[j]
        if ((yi > lat) != (yj > lat)) and (lng < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi):
            ins = not ins
        j = i
    return ins

boxes = []
for r in prov:
    xs = [p[0] for ring in r['p'] for p in ring]
    ys = [p[1] for ring in r['p'] for p in ring]
    boxes.append((min(xs), min(ys), max(xs), max(ys), r['p']))

def in_china(lng, lat):
    for x0, y0, x1, y1, rings in boxes:
        if not (x0 <= lng <= x1 and y0 <= lat <= y1):
            continue
        for ring in rings:
            if pip(lng, lat, ring):
                return True
    return False

def parse_point(v):
    m = re.search(r'Point\(([-\d.]+)\s+([-\d.]+)\)', v or '')
    return (float(m.group(1)), float(m.group(2))) if m else (None, None)

txt = open(os.path.join(D, 'station_name.js'), encoding='utf-8', errors='replace').read()
official = set()
for m in re.finditer(r'@[^|]*\|([^|]+)\|', txt):
    nm = re.sub(r'\s+|站$', '', m.group(1).strip())
    if nm:
        official.add(nm)
print('12306 站名', len(official))

KEY = lambda s: re.sub(r'\s+|站$', '', s or '')

def rows(path):
    d = json.load(open(path, encoding='utf-8'))
    for b in d['results']['bindings']:
        name = (b.get('sLabel') or {}).get('value')
        lng, lat = parse_point((b.get('coord') or {}).get('value'))
        if not name or lng is None:
            continue
        yield name, lng, lat, (b.get('iata') or {}).get('value') or ''

# 地级市名（用于判定「这个站是不是某个市的主站」）
import glob
city_names = set()
GEO = os.path.join(D, 'geo')
if not os.path.isdir(GEO):
    GEO = os.path.join(os.path.dirname(D), 'geo')
for fp in glob.glob(os.path.join(GEO, 'c*.js')):
    s = open(fp, encoding='utf-8').read()
    for m in re.finditer(r'"n":"([^"]+)"', s):
        nm = m.group(1)
        nm = re.sub(r'族.*$', '', nm)
        nm = re.sub(r'(自治州|地区|盟|市|县|区|旗)$', '', nm)
        if nm:
            city_names.add(nm)
print('地级市名', len(city_names))

rail, air, outside = [], [], 0
seen_st = set()
for name, lng, lat, _ in rows(os.path.join(D, 'wd_station.json')):
    if not in_china(lng, lat):
        outside += 1; continue
    n = KEY(name)
    if n not in official:
        continue
    # 同名站 30 km 内视为重复（Wikidata 里有同一车站被两个条目描述的情况）
    dup = False
    for (pn, plat, plng) in seen_st:
        if pn == n and abs(plat - lat) < 0.3 and abs(plng - lng) < 0.3:
            dup = True; break
    if dup:
        continue
    seen_st.add((n, lat, lng))
    rail.append({'n': n, 'lat': round(lat, 5), 'lng': round(lng, 5), 't': 's',
                 'm': 1 if n in city_names else 0})

seen_air = set()
for name, lng, lat, iata in rows(os.path.join(D, 'wd_air.json')):
    if not in_china(lng, lat):
        outside += 1; continue
    k = (KEY(name), round(lng, 1), round(lat, 1))
    if k in seen_air:
        continue
    seen_air.add(k)
    air.append({'n': name, 'lat': round(lat, 5), 'lng': round(lng, 5), 't': 'a', 'iata': iata})

print('境外剔除', outside)
print('火车站', len(rail), '其中市名主站', sum(1 for r in rail if r['m']),
      '机场', len(air), '其中带 IATA', sum(1 for a in air if a['iata']))

out = rail + air
with open(os.path.join(D, 'transport.js'), 'w', encoding='utf-8') as fp:
    fp.write('window.TRANSPORT=')
    fp.write(json.dumps(out, ensure_ascii=False, separators=(',', ':')))
    fp.write(';\n')
print('写出', len(out), '点', os.path.getsize(os.path.join(D, 'transport.js')), 'bytes')
