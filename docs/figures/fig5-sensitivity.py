"""第五章 5.5.3 节：参数敏感性——Index 阈值与跨度系数对均衡度、紧凑性的边际影响。
数据：data/case/output/exp/summary.json（10 个固定种子中按代价函数取最优的一次）。保留率随参数变化很小，只在表中报告。
配色取 dataviz 默认分类色前三位（已用 validate_palette.js 校验），另用不同标记形状，黑白打印也能区分。
用法（仓库根目录）：python3 docs/figures/fig5-sensitivity.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _style import apply_style, FS_AXIS_LABEL, FS_TICK, FS_ANNOT, FS_LEGEND, GRID
import matplotlib.pyplot as plt
from PIL import Image

apply_style()
S = json.load(open('data/case/output/exp/summary.json'))
PROVS = [('上海', '#2a78d6', 'o'), ('湖南', '#eb6834', 's'), ('新疆', '#1baf7a', '^')]
PARAMS = [
    (r'Index 阈值 $\theta_I$', [('E/theta100', 100), ('E/theta150', 150), ('base/default', 200), ('E/theta250', 250), ('E/theta300', 300)], 200),
    ('跨度系数', [('E/dist1', 1), ('base/default', 3), ('E/dist5', 5), ('E/dist10', 10)], 3),
]
METRICS = [('cv', 'Index 变异系数 CV（%）'), ('radius', '平均最大半径（km）')]

fig, axes = plt.subplots(2, 2, figsize=(9, 6.6))
for r, (pname, items, orig) in enumerate(PARAMS):
    xs = [v for _, v in items]
    for c, (key, ylabel) in enumerate(METRICS):
        ax = axes[r][c]
        for prov, color, marker in PROVS:
            ys = [S[cfg][prov]['best'][key] for cfg, _ in items]
            ax.plot(xs, ys, color=color, linewidth=2, marker=marker, markersize=6,
                    markeredgecolor='white', markeredgewidth=1, label=prov, zorder=3)
            ax.annotate(prov, (xs[-1], ys[-1]), textcoords='offset points', xytext=(6, -3),
                        fontsize=FS_ANNOT, color='#333333')
        ax.axvline(orig, color='#999999', linestyle='--', linewidth=1, zorder=1)
        ax.text(orig, 1.0, ' 原值', transform=ax.get_xaxis_transform(), fontsize=FS_ANNOT,
                color='#666666', va='bottom')
        ax.set_xticks(xs)
        ax.set_xlim(xs[0] - 0.08 * (xs[-1] - xs[0]), xs[-1] + 0.2 * (xs[-1] - xs[0]))
        ax.set_xlabel(pname, fontsize=FS_AXIS_LABEL)
        ax.set_ylabel(ylabel, fontsize=FS_AXIS_LABEL)
        ax.tick_params(labelsize=FS_TICK)
        ax.grid(**GRID)
        ax.spines[['top', 'right']].set_visible(False)
handles, labels = axes[0][0].get_legend_handles_labels()
fig.legend(handles, labels, loc='upper center', ncol=3, frameon=False, fontsize=FS_LEGEND,
           bbox_to_anchor=(0.5, 1.02))
fig.tight_layout(rect=(0, 0, 1, 0.96))

out = 'docs/figures/fig5-sensitivity.png'
fig.savefig(out)
im = Image.open(out)
dpi = max(150, int(im.size[0] / 5.9))     # AGENTS.md：Word 中宽约 15cm
im.save(out, dpi=(dpi, dpi))
print(f'已生成 {out}，{im.size[0]}×{im.size[1]} px，DPI={dpi}')
