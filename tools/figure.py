"""Draw each prompt's two-run mean. A fixed scale and common origin for all languages."""

import json
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1] / "results"
rows = json.loads((ROOT / "rtx4060-paired.json").read_text(encoding="utf8"))["rows"]
data = {}
for key in sorted({r["id"] for r in rows}):
    data[key] = [
        mean(r["onset"] for r in rows if r["id"] == key and r["mode"] == mode)
        for mode in ("baseline", "fast")
    ]


def x(v):
    return 105 + v * 1.5


out = [
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 594" role="img" aria-labelledby="title desc">',
    '<title id="title">每句预计起音时间的配对比较</title>',
    '<desc id="desc">横轴以毫秒为单位。中文、英语和日语各十二句。空心圆为基线，实心圆为加速设置。各句先取两轮平均。</desc>',
    '<rect width="640" height="594" rx="12" fill="#f8f9f7"/>',
    '<g fill="#172c33" font-family="Arial, sans-serif" font-size="17">',
    '<text x="22" y="33" font-weight="bold">预计起音时间 / ms</text>',
    '<circle cx="365" cy="27" r="5" fill="#007567"/><text x="378" y="33">加速设置</text>',
    '<circle cx="496" cy="27" r="5" stroke="#904017" stroke-width="2.5" fill="#fff"/><text x="510" y="33">基线</text>',
]
for n in range(0, 301, 50):
    out.append(
        f'<path stroke="#d3dbd9" d="M{x(n)} 73 V573"/><text x="{x(n)}" y="63" text-anchor="middle">{n}</text>'
    )
for i, (lang, label) in enumerate([("zh", "中文"), ("en", "英语"), ("ja", "日语")]):
    y = 85 + 169 * i
    out.append(
        f'<text x="20" y="{y + 70}" font-size="19" font-weight="bold">{label}</text>'
    )
    if i:
        out.append(f'<path stroke="#d3dbd9" d="M20 {y - 17} H618"/>')
    for j in range(12):
        k = f"{lang}-{j + 1:02d}"
        base, fast = data[k]
        cy = y + 12.3 * j
        out.append(
            f'<g><title>{k}: {base:.1f} → {fast:.1f} ms</title><path d="M{x(fast):.2f} {cy:.1f} H{x(base):.2f}" stroke="#9baaa9" stroke-width="2"/><circle cx="{x(base):.2f}" cy="{cy:.1f}" r="4.3" stroke="#904017" stroke-width="2.2" fill="white"/><circle cx="{x(fast):.2f}" cy="{cy:.1f}" r="4.3" fill="#007567"/></g>'
        )
out.append("</g></svg>")
(ROOT / "paired.svg").write_text("\n".join(out) + "\n", encoding="utf8", newline="\n")
