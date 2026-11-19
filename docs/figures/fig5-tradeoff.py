"""第五章 5.5.1 节（上海、湖南）：单阶段对照——历史惩罚力度与均衡度、保留率的取舍。
数据：data/case/output/exp/summary.json（scripts/exp/run-all.sh 跑出，10 个固定种子取中位数）。
用法（仓库根目录）：python3 docs/figures/fig5-tradeoff.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _style import (apply_style, C_PRIMARY, C_ACCENT, FS_AXIS_LABEL, FS_TICK, FS_ANNOT, GRID)
import matplotlib.pyplot as plt
from PIL import Image

apply_style()
S = json.load(open('data/case/output/exp/summary.json'))
LEVELS = [('base/default', '两阶段'), ('A/hist6400', '6400'), ('A/hist1600', '1600'),
          ('A/hist800', '800'), ('A/hist400', '400'), ('A/hist200', '200'), ('A/hist100', '100')]
LABELED = {'两阶段', '400', '100'}   # 只标关键点，避免每个点都写数字
PROVS = ['上海', '湖南']   # 新疆随惩罚变化无稳定方向，只在表中报告

fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.9))
for ax, prov in zip(axes, PROVS):
    xs = [S[c][prov]['cv_med'] for c, _ in LEVELS]
    ys = [S[c][prov]['ret_idx_med'] for c, _ in LEVELS]
    ax.plot(xs, ys, color=C_PRIMARY, linewidth=1.5, zorder=2)
    ax.scatter(xs[1:], ys[1:], s=36, color=C_PRIMARY, edgecolor='white', linewidth=1.2, zorder=3)
    ax.scatter(xs[:1], ys[:1], s=70, color=C_ACCENT, edgecolor='white', linewidth=1.5, zorder=4)
    for (_, lab), x, y in zip(LEVELS, xs, ys):
        if lab in LABELED:
            txt = lab if lab == '两阶段' else rf'$\theta_H$={lab}'
            off, ha = {'两阶段': ((6, -12), 'left'), '400': ((-7, 3), 'right')}.get(lab, ((6, 4), 'left'))
            ax.annotate(txt, (x, y), textcoords='offset points', xytext=off, ha=ha,
                        fontsize=FS_ANNOT, color='#333333')
    ax.set_title(prov, fontsize=FS_AXIS_LABEL)
    ax.set_xlabel('Index 变异系数 CV（%）', fontsize=FS_AXIS_LABEL)
    ax.tick_params(labelsize=FS_TICK)
    ax.grid(**GRID)
    ax.spines[['top', 'right']].set_visible(False)
    xr, yr = max(xs) - min(xs), max(ys) - min(ys)
    ax.set_xlim(min(xs) - 0.25 * xr - 0.3, max(xs) + 0.35 * xr + 0.3)
    ax.set_ylim(min(ys) - 0.2 * yr - 0.5, max(ys) + 0.2 * yr + 0.5)
axes[0].set_ylabel('客户保留率（Index 加权，%）', fontsize=FS_AXIS_LABEL)
fig.tight_layout()

out = 'docs/figures/fig5-tradeoff.png'
fig.savefig(out)
im = Image.open(out)
dpi = max(150, int(im.size[0] / 5.9))     # AGENTS.md：Word 中宽约 15cm
im.save(out, dpi=(dpi, dpi))
print(f'已生成 {out}，{im.size[0]}×{im.size[1]} px，DPI={dpi}')
