# -*- coding: utf-8 -*-
"""按省抓 OSM 景点（tourism=attraction/museum/zoo/theme_park/viewpoint/gallery，必须有 name）
输出 构建/poiraw/{adcode}.json 原始结果，供 build_poi.py 清洗。
镜像只有 maps.mail.ru 稳定，串行请求 + 失败重试，已抓过的省跳过（可断点续跑）。
"""
import json, os, time, urllib.parse, urllib.request, concurrent.futures as cf

D = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(D, 'poiraw')
os.makedirs(RAW, exist_ok=True)
MIRROR = 'https://maps.mail.ru/osm/tools/overpass/api/interpreter'

root = json.load(open(os.path.join(D, 'cn_full.json'), encoding='utf-8'))
provs = []
for f in root['features']:
    p = f.get('properties') or {}
    ad = str(p.get('adcode') or '')
    if len(ad) != 6 or ad.endswith('0000') is False:
        pass
    if not ad or ad[-4:] != '0000':
        continue
    geom = f.get('geometry') or {}
    xs, ys = [], []
    def walk(c):
        if isinstance(c[0], (int, float)):
            xs.append(c[0]); ys.append(c[1])
        else:
            for k in c: walk(k)
    if geom.get('coordinates'):
        walk(geom['coordinates'])
    if not xs:
        continue
    provs.append((ad, p.get('name') or ad, min(ys), min(xs), max(ys), max(xs)))

Q = ('[out:json][timeout:280];\n(\n'
     ' node["tourism"~"^(attraction|museum|zoo|theme_park|viewpoint|gallery)$"]["name"]({s},{w},{n},{e});\n'
     ' way["tourism"~"^(attraction|museum|zoo|theme_park|viewpoint|gallery)$"]["name"]({s},{w},{n},{e});\n'
     ');\nout center tags;\n')


def fetch(item):
    ad, name, s, w, n, e = item
    out = os.path.join(RAW, ad + '.json')
    if os.path.exists(out) and os.path.getsize(out) > 200:
        try:
            d = json.load(open(out, encoding='utf-8'))
            return '%s %s 已有 %d' % (ad, name, len(d.get('elements', [])))
        except Exception:
            pass
    q = Q.format(s=s, w=w, n=n, e=e)
    for attempt in range(5):
        try:
            req = urllib.request.Request(MIRROR, data=urllib.parse.urlencode({'data': q}).encode(),
                                         headers={'User-Agent': 'ChinaMapBuilder/1.0'})
            op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with op.open(req, timeout=300) as r:
                body = r.read()
            d = json.loads(body.decode('utf-8'))
            open(out, 'wb').write(body)
            return '%s %s ok %d' % (ad, name, len(d.get('elements', [])))
        except Exception as ex:
            time.sleep(8 * (attempt + 1))
    return '%s %s FAIL' % (ad, name)


if __name__ == '__main__':
    print('省级 %d 个' % len(provs), flush=True)
    with cf.ThreadPoolExecutor(max_workers=3) as ex:
        for i, r in enumerate(ex.map(fetch, provs), 1):
            print('[%d/%d] %s' % (i, len(provs), r), flush=True)
    print('done', flush=True)
