# -*- coding: utf-8 -*-
"""把 构建/poiraw/{adcode}.json 清洗成 poi/c{adcode}.js
结构：window.POI['510000'] = [{n:名称, la:纬度, ln:经度, k:类型}, ...]
只保留有名字、有坐标、名字不是万能词的条目；不改写、不补造任何条目。
"""
import glob, json, os, re

D = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(D, 'poiraw')
OUT = os.path.join(os.path.dirname(D), 'poi')

KIND = {'attraction': '景点', 'museum': '博物馆', 'zoo': '动物园',
        'theme_park': '游乐园', 'viewpoint': '观景台', 'gallery': '美术馆'}
# 这些名字是 OSM 里的通用填充词，当标签没有信息量
DUMMY = {'观景点', '景点', '观景台', '景区', '博物馆', '公园', '广场', '庙', '寺', '塔',
         '纪念馆', '旅游区', '风景名胜区', '游客中心'}

os.makedirs(OUT, exist_ok=True)

total = 0
for fp in sorted(glob.glob(os.path.join(RAW, '*.json'))):
    ad = os.path.basename(fp)[:-5]
    try:
        d = json.load(open(fp, encoding='utf-8'))
    except Exception as e:
        print(ad, '解析失败', e); continue
    out, seen = [], set()
    for e in d.get('elements', []):
        t = e.get('tags') or {}
        nm = re.sub(r'\s+', ' ', (t.get('name') or '')).strip()
        if not nm or nm in DUMMY or len(nm) < 2:
            continue
        if e.get('type') == 'node':
            la, ln = e.get('lat'), e.get('lon')
        else:
            c = e.get('center') or {}
            la, ln = c.get('lat'), c.get('lon')
        if la is None or ln is None:
            continue
        k = KIND.get(t.get('tourism'), '景点')
        key = (nm, round(la, 3), round(ln, 3))
        if key in seen:
            continue
        seen.add(key)
        out.append({'n': nm, 'la': round(la, 5), 'ln': round(ln, 5), 'k': k})
    out.sort(key=lambda x: (x['k'], x['n']))
    path = os.path.join(OUT, 'c%s.js' % ad)
    with open(path, 'w', encoding='utf-8') as fp2:
        fp2.write("window.POI=window.POI||{};window.POI['%s']=%s;\n" %
                  (ad, json.dumps(out, ensure_ascii=False, separators=(',', ':'))))
    total += len(out)
    print('%s %5d 条  %6dB' % (ad, len(out), os.path.getsize(path)))
print('合计 %d 条' % total)
