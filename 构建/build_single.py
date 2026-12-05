# -*- coding: utf-8 -*-
"""把 index.html + leaflet + data 打包成一个可单独拷走的 HTML 文件。"""
import os, re

D = os.path.dirname(os.path.abspath(__file__))
html = open(os.path.join(D, 'index.html'), encoding='utf-8').read()
css = open(os.path.join(D, 'leaflet.css'), encoding='utf-8').read()
lib = open(os.path.join(D, 'leaflet.js'), encoding='utf-8').read()
data = open(os.path.join(D, 'data.js'), encoding='utf-8').read()

# leaflet.css 里指向 images/ 的两条规则在本项目用不到（没有默认 marker / 图层控件），直接去掉，避免离线 404
css = re.sub(r'\.leaflet-control-layers-toggle\s*\{[^}]*\}', '', css)
css = re.sub(r'\.leaflet-default-icon-path\s*\{[^}]*\}', '', css)

html = html.replace('<link rel="stylesheet" href="leaflet.css">',
                    '<style>\n' + css + '\n</style>')
html = html.replace('<script src="leaflet.js"></script>',
                    '<script>\n' + lib + '\n</script>')
html = html.replace('<script src="data.js"></script>',
                    '<script>\n' + data + '\n</script>')

out = os.path.join(D, '中国地图.html')
open(out, 'w', encoding='utf-8').write(html)
print(out, os.path.getsize(out), 'bytes')
