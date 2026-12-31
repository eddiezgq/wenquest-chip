# -*- coding: utf-8 -*-
"""图标：和问渠 CAD、问渠电子一家的深底、米白线、黄点；这颗是带引脚的芯片。python installer/icon.py → icon.ico"""

import os

from PIL import Image, ImageDraw

N = 1024
im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
d = ImageDraw.Draw(im)
u = N / 34
d.rounded_rectangle([0, 0, N - 1, N - 1], 7 * u, fill="#14212b")
for k in (12, 17, 22):  # 每边三个引脚
    for a, b in (((k, 5), (k, 9)), ((k, 25), (k, 29)), ((5, k), (9, k)), ((25, k), (29, k))):
        d.line([a[0] * u, a[1] * u, b[0] * u, b[1] * u], fill="#eef1f0", width=round(2.2 * u))
        for x, y in (a, b):
            d.ellipse([(x - 1.1) * u, (y - 1.1) * u, (x + 1.1) * u, (y + 1.1) * u], fill="#eef1f0")
d.rounded_rectangle([8.5 * u, 8.5 * u, 25.5 * u, 25.5 * u], 2 * u, fill="#14212b", outline="#eef1f0", width=round(2.4 * u))
d.rounded_rectangle([13.6 * u, 13.6 * u, 20.4 * u, 20.4 * u], 1 * u, fill="#f2b705")
here = os.path.dirname(os.path.abspath(__file__))
im.resize((256, 256), Image.LANCZOS).save(os.path.join(here, "icon.ico"), sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
im.resize((256, 256), Image.LANCZOS).save("/tmp/icon.png")
