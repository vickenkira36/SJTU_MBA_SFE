# -*- coding: utf-8 -*-
"""
scripts/gen-clustering-viz.py — 六层地理聚类的空间演进图（答辩 PPT 用）

用湖南主样本的真实经纬度画三面板：
  ① 输入：全省 60 家目标医院散点，点面积 ∝ Index
  ② 六层地理聚类划出的 16 个初始簇（规则驱动，SA 未介入）
  ③ 模拟退火迭代寻优后的最终 16 个辖区

②③ 用同一套配色与坐标范围，所以两图之间的颜色变动＝SA 实际动过的医院。

替代原 fig4-2 的纯流程框图——框图只讲「六个步骤」，看不出聚类在空间上做了什么。

用法：python3 scripts/gen-clustering-viz.py
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'docs' / 'figures'))

from _style import (apply_style, plt, C_SECOND, C_TERTIARY, C_ACCENT,  # noqa: E402
                    FS_TICK, FS_ANNOT)
from matplotlib.patches import Polygon                                 # noqa: E402
from scipy.spatial import ConvexHull                                   # noqa: E402

# 两个数据源，对应第二、三面板：
#   CLUSTER —— 六层聚类的初始解（SA 几乎未介入，--iterations 1 跑出）
#   FINAL   —— 固定种子 1–10 中按代价函数取最优的一次（种子 3），与论文主结果 CV 19.6%、半径 34.7km 一致
OUT_DIR = ROOT / 'data' / 'case' / 'output'
CLUSTER = OUT_DIR / 'bc-湖南-iter1' / 'result.json'
FINAL = OUT_DIR / 'exp' / 'main-rerun' / '湖南-s3' / 'result.json'
SRC = FINAL
OUT = ROOT / 'docs' / '最终答辩' / 'figs' / '六层聚类空间演进.png'

JITTER = 0.055          # 虚拟拆分份额的视觉错开量（经纬度）
PAD = 0.22              # 坐标范围留白


def load_from(path):
    """读一份结果，展平成分配单元并补上每份实际 Index。"""
    d = json.loads(Path(path).read_text(encoding='utf-8'))
    units = []
    for t in d['territoryResults']:
        for h in t['hospitals']:
            units.append({'trty': t['trtyCode'], **h})
    parts = defaultdict(int)
    for u in units:
        parts[u['inscode']] += 1
    for u in units:
        u['n_parts'] = parts[u['inscode']]
        u['share'] = u['index'] / parts[u['inscode']]
    return units


def cv_of(path):
    """辖区 Index 的变异系数，总体标准差口径（与论文一致）。"""
    import statistics as st
    T = json.loads(Path(path).read_text(encoding='utf-8'))['territoryResults']
    i = [t['totalIndex'] for t in T]
    return st.pstdev(i) / st.mean(i) * 100


def load_units():
    """展平成 63 个分配单元，并补上每份的实际 Index。

    数据里 hospitals[].index 记的是虚拟拆分「前」的原始 Index：
    HNCS038 拆 3 份，三份都写 3249，而辖区 totalIndex 用的是份额 1083。
    直接拿 index 画点面积会把拆分医院放大 2-3 倍，故这里按份数摊平。
    """
    d = json.loads(SRC.read_text(encoding='utf-8'))
    units = []
    for t in d['territoryResults']:
        for h in t['hospitals']:
            units.append({'trty': t['trtyCode'], **h})
    parts = defaultdict(int)
    for u in units:
        parts[u['inscode']] += 1
    for u in units:
        u['n_parts'] = parts[u['inscode']]
        u['share'] = u['index'] / parts[u['inscode']]     # 该份实际承载的 Index
    return units


def hull_patch(ax, pts, color, alpha_face=0.10, alpha_edge=0.5, pad=0.075):
    """给一组点画外扩的凸包。

    点太少或近似共线时凸包会退化成一条线，看着像连线而不是区域——
    这类情况一律改画圆，视觉上才统一。
    """
    pts = np.asarray(pts, dtype=float)
    c = pts.mean(axis=0)
    if len(pts) >= 3:
        try:
            hull = ConvexHull(pts)
            if hull.volume > 0.006:              # 2D 下 volume 即面积
                poly = pts[hull.vertices]
                v = poly - c
                n = np.linalg.norm(v, axis=1, keepdims=True)
                n[n < 1e-9] = 1.0
                # 各向异性外扩：长沙这类东西狭长的市（跨度 1.08° × 0.16°）
                # 若两个方向等量外扩，包围仍是一条粗横线；窄边要多补
                rng = np.ptp(pts, axis=0)
                pad_xy = pad + np.maximum(0.0, (rng.max() - rng) * 0.18)
                poly = poly + v / n * pad_xy
                ax.add_patch(Polygon(poly, closed=True, facecolor=color,
                                     edgecolor='none', alpha=alpha_face, zorder=1))
                ax.add_patch(Polygon(poly, closed=True, fill=False,
                                     edgecolor=color, lw=1.1,
                                     alpha=alpha_edge, zorder=2))
                return
        except Exception:
            pass
    r = np.abs(pts - c).max() + pad * 1.5
    ax.add_patch(plt.Circle(c, r, facecolor=color, edgecolor='none',
                            alpha=alpha_face, zorder=1))
    ax.add_patch(plt.Circle(c, r, fill=False, edgecolor=color, lw=1.1,
                            alpha=alpha_edge, zorder=2))


def size_of(idx, imax):
    """点面积 ∝ Index，压到可读区间。"""
    return 24 + 360 * (idx / imax) ** 0.75


def draw_clusters(ax, units, smax, split_codes, cmap_name='tab20'):
    """按 trty 着色画簇 + 外扩凸包。面板②③共用，配色一致才可比。"""
    bytrty = defaultdict(list)
    seen = defaultdict(int)
    for u in units:
        off = 0.0
        if u['inscode'] in split_codes:          # 同源份额错开，看得见拆分
            off = JITTER * (seen[u['inscode']] - 0.5) * 2
            seen[u['inscode']] += 1
        bytrty[u['trty']].append((u['longitude'] + off,
                                  u['latitude'] + off * 0.6, u['share']))
    cmap = plt.get_cmap(cmap_name)
    for i, (trty, pts) in enumerate(sorted(bytrty.items())):
        col = cmap(i % 20)
        xy = [(p[0], p[1]) for p in pts]
        if len(xy) >= 2:
            hull_patch(ax, xy, col, alpha_face=0.07, alpha_edge=0.32)
        ax.scatter([p[0] for p in xy], [p[1] for p in xy],
                   s=[size_of(p[2], smax) for p in pts],
                   color=col, edgecolors='white', linewidths=0.7,
                   alpha=0.95, zorder=3)
    return bytrty


def count_moved(before, after):
    """统计 SA 前后归属发生变化的医院数。"""
    def amap(us):
        m = defaultdict(list)
        for u in us:
            m[u['inscode']].append(u['trty'])
        return {k: sorted(v) for k, v in m.items()}
    a, b = amap(before), amap(after)
    return sum(1 for k in a if a[k] != b.get(k))


def main():
    apply_style()
    units = load_units()
    imax = max(u['index'] for u in units) or 1.0
    smax = max(u['share'] for u in units) or 1.0

    # 按 inscode 聚合成「医院」视角（Panel ①②），拆分份额的 Index 求和
    byins = {}
    for u in units:
        byins[u['inscode']] = dict(
            index=u['index'],                 # 原始 Index（不按份累加）
            lat=u['latitude'], lon=u['longitude'],
            city=u['city'], district=u['district'])
    hosp = list(byins.values())
    split_codes = [k for k, v in
                   defaultdict(int, {c: sum(1 for u in units if u['inscode'] == c)
                                     for c in byins}).items() if v > 1]

    lons = [h['lon'] for h in hosp]
    lats = [h['lat'] for h in hosp]
    xlim = (min(lons) - PAD, max(lons) + PAD)
    ylim = (min(lats) - PAD, max(lats) + PAD)
    aspect = 1.0 / np.cos(np.radians(float(np.mean(lats))))

    fig, axes = plt.subplots(1, 3, figsize=(15.6, 5.9))

    for ax in axes:
        ax.set_xlim(*xlim)
        ax.set_ylim(*ylim)
        ax.set_aspect(aspect)
        ax.grid(True, linestyle='--', alpha=0.22, color='gray', zorder=0)
        ax.tick_params(labelsize=FS_TICK)
        for sp in ax.spines.values():
            sp.set_color('#999999')
        ax.set_xlabel('经度 (°E)', fontsize=FS_ANNOT + 2)
    axes[0].set_ylabel('纬度 (°N)', fontsize=FS_ANNOT + 2)

    # ---------- ① 输入 ----------
    ax = axes[0]
    ax.scatter([h['lon'] for h in hosp], [h['lat'] for h in hosp],
               s=[size_of(h['index'], imax) for h in hosp],
               c=C_TERTIARY, edgecolors=C_SECOND, linewidths=0.8,
               alpha=0.92, zorder=3)
    for code in split_codes:                    # 被虚拟拆分的大医院
        h = byins[code]
        ax.scatter([h['lon']], [h['lat']], s=size_of(h['index'], imax) + 210,
                   facecolors='none', edgecolors=C_ACCENT,
                   linewidths=1.9, zorder=4)
    anchor = byins[split_codes[0]]
    ax.annotate('2 家 Index 超 1.5× 阈值\n→ Layer 1 虚拟拆分为 5 份',
                xy=(anchor['lon'], anchor['lat']),
                xytext=(anchor['lon'] - 2.25, anchor['lat'] + 0.95),
                fontsize=FS_ANNOT + 1.5, color=C_ACCENT, linespacing=1.5,
                arrowprops=dict(arrowstyle='->', color=C_ACCENT, lw=1.2),
                bbox=dict(boxstyle='round,pad=0.3', fc='white',
                          ec=C_ACCENT, alpha=0.9, lw=0.8), zorder=6)
    ax.set_title('① 输入：全省 60 家目标医院\n'
                 '点面积 ∝ Index，红圈为触发虚拟拆分的大医院',
                 fontsize=14.5, pad=12, linespacing=1.65)

    # ---------- ② 六层聚类输出的 16 个初始簇 ----------
    ax = axes[1]
    cunits = load_from(CLUSTER)
    draw_clusters(ax, cunits, smax, split_codes)
    cs_n = len({u['inscode'] for u in cunits if u['city'] == '长沙市'})
    cs_t = len({u['trty'] for u in cunits if u['city'] == '长沙市'})
    ax.annotate(f'长沙 {cs_n} 家 → 切成 {cs_t} 个簇',
                xy=(112.95, 28.22), xytext=(109.95, 29.15),
                fontsize=FS_ANNOT + 1.5, color=C_ACCENT,
                arrowprops=dict(arrowstyle='->', color=C_ACCENT, lw=1.2),
                bbox=dict(boxstyle='round,pad=0.3', fc='white',
                          ec=C_ACCENT, alpha=0.92, lw=0.8), zorder=6)
    ax.annotate('邵阳 6 家 → 整城 1 个簇',
                xy=(111.15, 27.15), xytext=(110.6, 26.05),
                fontsize=FS_ANNOT + 1.5, color='#2c3e50',
                arrowprops=dict(arrowstyle='->', color='#2c3e50', lw=1.1),
                bbox=dict(boxstyle='round,pad=0.3', fc='white',
                          ec='#9aa5ad', alpha=0.92, lw=0.8), zorder=6)
    ax.set_title(f'② 六层地理聚类：划出 16 个初始簇\n'
                 f'规则驱动：大城市切开，小城市整城保留',
                 fontsize=14.5, pad=12, linespacing=1.65)

    # ---------- ③ 模拟退火优化后的最终 16 个辖区 ----------
    ax = axes[2]
    draw_clusters(ax, units, smax, split_codes)
    moved = count_moved(cunits, units)
    ax.annotate(f'SA 重新分配 {moved} 家医院\n主要是把挤在一个簇里的长沙医院打散',
                xy=(112.9, 28.18), xytext=(109.9, 29.1),
                fontsize=FS_ANNOT + 1.5, color=C_ACCENT, linespacing=1.5,
                arrowprops=dict(arrowstyle='->', color=C_ACCENT, lw=1.2),
                bbox=dict(boxstyle='round,pad=0.3', fc='white',
                          ec=C_ACCENT, alpha=0.92, lw=0.8), zorder=6)
    ax.set_title(f'③ 模拟退火迭代寻优：50 万次 Move / Swap\n'
                 f'在初始簇上局部调整并收敛',
                 fontsize=14.5, pad=12, linespacing=1.65)

    # ---------- 底部：CV 演进链条 + 六层标签 ----------
    # 只报整体口径，与湖南实证页一致；聚类与退火各自的贡献见论文 5.5.2 节。
    fig.text(0.5, 0.108,
             '第一阶段两步走：六层地理聚类划出初始簇　→　模拟退火迭代寻优　'
             '｜　整体效果：CV 44.3% → 19.6%，平均最大半径 50.9 → 34.7 km',
             ha='center', fontsize=13.5, color=C_ACCENT, weight='bold')
    fig.text(0.5, 0.052,
             'Layer 1 大医院独占 ＋ 拆分分散　→　Layer 2 区县聚合　→　'
             'Layer 3 城市聚合（一对一优先占 slot）　→　'
             'Layer 4 剩余城市收集　→　Layer 5 亲和图预合并　→　Layer 6 落单城市归属',
             ha='center', fontsize=13, color='#333333')
    fig.text(0.5, 0.008,
             '数据来源：业内某跨国药企肿瘤团队湖南省脱敏数据。②为六层聚类初始解，③为 10 次运行中按代价函数取最优的一次；三图共用同一经纬度范围与配色',
             ha='center', fontsize=10.5, color='#777777')

    fig.subplots_adjust(left=0.052, right=0.99, top=0.845, bottom=0.215, wspace=0.135)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=200)
    print(f'✅ {OUT}')
    print(f'   医院 {len(hosp)} 家 / 单元 {len(units)} 个 / 拆分 {split_codes}')
    print(f'   ② 初始解 CV {cv_of(CLUSTER):.1f}%  →  ③ SA 后 CV {cv_of(FINAL):.1f}%'
          f'  （SA 调整 {count_moved(cunits, units)} 家医院）')


if __name__ == '__main__':
    main()
