"""
第五章图表生成脚本（图 5-1 至 图 5-5）
数据来源（均为 5.1.2 节所述"每省固定种子 1–10 各运行一次、按代价函数取优"的主运行，
由 scripts/exp/run-one.sh 以最优种子单独重跑得到，结果与实验批次逐项一致）：
  - 图 5-1/5-2/5-3: data/case/output/exp/main-rerun/湖南-s3/{result, as-is, metrics}.json
  - 图 5-4:        data/case/output/exp/main-rerun/{上海-s5,湖南-s3,新疆-s4}/result.json
  - 图 5-5:        data/case/output/replicates/sweep/*/metrics.json（每档 10 次，报均值±标准差）
所有图统一字体 Noto Sans CJK SC + 物理宽度约 15 cm + DPI 自适应。
"""
import json
import math
import sys
import os
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _style import (apply_style, C_PRIMARY, C_SECOND, C_LINE,
                    C_ACCENT, C_TARGET)
import matplotlib.pyplot as plt
import numpy as np

apply_style()

OUT = 'docs/figures'
DATA = 'data/case/output'

# 第五章主结果所用的运行：每省固定种子 1–10 中按代价函数取优的那一次（见 5.1.2 节）
MAIN_RUN = {
    '上海': 'exp/main-rerun/上海-s5',
    '湖南': 'exp/main-rerun/湖南-s3',
    '新疆': 'exp/main-rerun/新疆-s4',
}

# 配色（对齐统一调色板）
DARK = C_PRIMARY     # 主柱 深蓝灰
LIGHT = C_SECOND     # 对照系列 中灰
BLUE = C_PRIMARY     # 原副柱蓝统一为主色
RED = C_ACCENT       # 强调 / 阈值线
GREEN = C_TARGET     # 改善 / 达标
GRAY_BG = '#EEEEEE'


def load_data(path_key):
    """加载 result/as-is/metrics 三个 json"""
    base = Path(f'{DATA}/{path_key}')
    with open(base / 'result.json') as f:
        result = json.load(f)
    with open(base / 'as-is.json') as f:
        as_is = json.load(f)
    with open(base / 'metrics.json') as f:
        metrics = json.load(f)
    return result, as_is, metrics


def fig_5_1():
    """图 5-1 湖北 BC Index 均衡度蝴蝶图：As-Is vs To-Be"""
    result, as_is, metrics = load_data(MAIN_RUN['湖南'])

    # As-Is：从 historical 重组每辖区 Index 总和
    # 注意：tr.hospitals[i].index 是医院的"全 idx"，同 inscode 跨多 territory 不应累加；
    # 同时 historical portion 总和按 inscode 归一化，确保 As-Is 与 To-Be 在同一总量下对比
    hosp_idx = {}
    for tr in result['territoryResults']:
        for h in tr['hospitals']:
            ic = h['inscode']
            if ic not in hosp_idx:
                hosp_idx[ic] = h['index']

    portion_sum = {}
    for ha in as_is['historical']:
        portion_sum[ha['inscode']] = portion_sum.get(ha['inscode'], 0) + ha.get('portion', 1)

    asis_by_trty = {}
    for ha in as_is['historical']:
        ic = ha['inscode']
        if ic not in hosp_idx:
            continue
        denom = portion_sum.get(ic, 1)
        norm_p = ha.get('portion', 1) / denom if denom else 0
        asis_by_trty[ha['trtyCode']] = asis_by_trty.get(ha['trtyCode'], 0) + hosp_idx[ic] * norm_p

    tobe_by_trty = {tr['trtyCode']: tr['totalIndex'] for tr in result['territoryResults']}

    # 取共有的 trtyCode
    common = sorted(set(asis_by_trty) & set(tobe_by_trty), key=lambda t: -tobe_by_trty[t])
    if len(common) > 16:
        common = common[:16]

    asis_vals = [asis_by_trty[t] for t in common]
    tobe_vals = [tobe_by_trty[t] for t in common]

    fig, ax = plt.subplots(figsize=(9, 5.2))
    y = np.arange(len(common))
    h = 0.38
    # As-Is（左侧负值）
    bars_a = ax.barh(y - h/2, [-v for v in asis_vals], h, color=LIGHT, edgecolor='white', linewidth=0.5, label='As-Is（人工分配）')
    # To-Be（右侧正值）
    bars_b = ax.barh(y + h/2, tobe_vals, h, color=DARK, edgecolor='white', linewidth=0.5, label='To-Be（算法优化）')

    # ±20% 阈值线（理想 1000，± 200）
    ax.axvline(800, color=RED, linestyle='--', linewidth=0.8, alpha=0.5)
    ax.axvline(1200, color=RED, linestyle='--', linewidth=0.8, alpha=0.5)
    ax.axvline(-800, color=RED, linestyle='--', linewidth=0.8, alpha=0.5)
    ax.axvline(-1200, color=RED, linestyle='--', linewidth=0.8, alpha=0.5)
    ax.axvline(0, color='black', linewidth=1)

    # 数值标注
    for i, (a, b) in enumerate(zip(asis_vals, tobe_vals)):
        ax.text(-a - 50, y[i] - h/2, f'{round(a)}', va='center', ha='right', fontsize=8.5, color='black')
        ax.text(b + 50, y[i] + h/2, f'{round(b)}', va='center', ha='left', fontsize=8.5, color='black')

    # 轴
    ax.set_yticks(y)
    ax.set_yticklabels(common, fontsize=9)
    ax.invert_yaxis()
    max_v = max(max(asis_vals), max(tobe_vals)) * 1.15
    ax.set_xlim(-max_v, max_v)
    # 自定义 x 轴显示绝对值
    xticks = ax.get_xticks()
    ax.set_xticklabels([f'{abs(int(t))}' for t in xticks])
    ax.set_xlabel('辖区 Index 总和', fontsize=11)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    # 双向标签
    ax.text(-max_v * 0.85, -0.7, '← As-Is（人工分配）', fontsize=10, color=LIGHT, fontweight='bold')
    ax.text(max_v * 0.45, -0.7, 'To-Be（算法优化）→', fontsize=10, color=DARK, fontweight='bold')
    # 图例：±20% 阈值
    ax.text(max_v * 0.6, len(common) - 0.5, '红虚线：±20% 阈值（800/1200）', fontsize=8.5, color=RED)

    fig.text(0.5, 0.01, '图 5-1    湖南样本：As-Is 与 To-Be 辖区 Index 均衡度对比', ha='center', fontsize=10.5, fontfamily='Kaiti SC')
    plt.tight_layout(rect=[0, 0.04, 1, 1])
    plt.savefig(f'{OUT}/fig5-1.png', bbox_inches='tight', facecolor='white')
    plt.close()
    print('Saved fig5-1.png')


def fig_5_2():
    """图 5-2 湖北 BC 地理紧凑性散点图"""
    result, as_is, metrics = load_data(MAIN_RUN['湖南'])

    # 计算每辖区的最大半径（As-Is 与 To-Be）
    # As-Is：从 historical 重组
    hosp_meta = {}
    for tr in result['territoryResults']:
        for h in tr['hospitals']:
            hosp_meta[h['inscode']] = h

    def radius(hosps):
        if len(hosps) < 2:
            return 0
        valid = [h for h in hosps if h.get('latitude') and h.get('longitude')]
        if len(valid) < 1:
            return 0
        lat0 = sum(h['latitude'] for h in valid) / len(valid)
        lon0 = sum(h['longitude'] for h in valid) / len(valid)
        R = 6371
        max_d = 0
        for h in valid:
            dlat = math.radians(h['latitude'] - lat0)
            dlon = math.radians(h['longitude'] - lon0)
            a = math.sin(dlat/2)**2 + math.cos(math.radians(lat0))*math.cos(math.radians(h['latitude']))*math.sin(dlon/2)**2
            d = 2 * math.asin(math.sqrt(a)) * R
            max_d = max(max_d, d)
        return max_d

    # As-Is：按 trtyCode 分组
    asis_groups = {}
    for ha in as_is['historical']:
        if ha['inscode'] in hosp_meta:
            asis_groups.setdefault(ha['trtyCode'], []).append(hosp_meta[ha['inscode']])

    asis_radii = {t: radius(hs) for t, hs in asis_groups.items()}
    tobe_radii = {tr['trtyCode']: radius(tr['hospitals']) for tr in result['territoryResults']}

    common = sorted(set(asis_radii) & set(tobe_radii))
    asis_vals = [asis_radii[t] for t in common]
    tobe_vals = [tobe_radii[t] for t in common]

    fig, ax = plt.subplots(figsize=(7.2, 6))
    # 散点
    ax.scatter(asis_vals, tobe_vals, s=70, color=DARK, edgecolor='white', linewidth=1, zorder=3, alpha=0.9)
    # 对角线 y=x
    max_r = max(max(asis_vals), max(tobe_vals)) * 1.1
    ax.plot([0, max_r], [0, max_r], color=LIGHT, linestyle='--', linewidth=1, label='y = x（无变化）')
    # 着色区域：y < x（改善）
    ax.fill_between([0, max_r], 0, [0, max_r], color=GREEN, alpha=0.06, label='改善区域（半径下降）')

    ax.set_xlim(0, max_r)
    ax.set_ylim(0, max_r)
    ax.set_xlabel('As-Is 辖区最大半径（km）', fontsize=11)
    ax.set_ylabel('To-Be 辖区最大半径（km）', fontsize=11)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.grid(True, linestyle=':', alpha=0.3)
    ax.legend(loc='upper left', frameon=False, fontsize=9.5)

    # 标注均值
    # 均值取 metrics.json（与正文、表 5-3 同一口径，按一位小数计算改善幅度）
    mean_a = metrics['geographic_compactness']['as_is']['avg_max_radius_km']
    mean_b = metrics['geographic_compactness']['to_be']['avg_max_radius_km']
    ax.annotate(f'均值\nAs-Is: {mean_a:.1f} km\nTo-Be: {mean_b:.1f} km\n改善: {(mean_a-mean_b)/mean_a*100:.1f}%',
                xy=(max_r*0.6, max_r*0.05), fontsize=9.5,
                bbox=dict(boxstyle='round,pad=0.4', facecolor=GRAY_BG, edgecolor='gray', linewidth=0.5))

    fig.text(0.5, 0.01, '图 5-2    湖南：辖区最大半径 As-Is vs To-Be 散点图', ha='center', fontsize=10.5, fontfamily='Kaiti SC')
    plt.tight_layout(rect=[0, 0.04, 1, 1])
    plt.savefig(f'{OUT}/fig5-2.png', bbox_inches='tight', facecolor='white')
    plt.close()
    print('Saved fig5-2.png')


def fig_5_3():
    """图 5-3 湖北 BC 客户保留率与震荡成本"""
    _, _, metrics = load_data(MAIN_RUN['湖南'])
    ret = metrics['retention']

    # 三组对比：医院数保留率 / Index 加权保留率 / 震荡成本估算
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.5))

    # 子图 1：保留率（按医院数 vs 按 Index 加权）
    ax = axes[0]
    cats = ['完全保留', '部分保留', '完全变动']
    vals = [ret['fully_retained'], ret['partial_retained'], ret['fully_changed']]
    colors = [GREEN, LIGHT, RED]  # 完全保留=绿 / 部分=中灰 / 完全变动=红
    bars = ax.bar(cats, vals, color=colors, edgecolor='white', linewidth=1, width=0.55)
    for bar, v in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width()/2, v + 1.5, f'{v}', ha='center', va='bottom', fontsize=10, fontweight='bold')
    ax.set_ylabel('医院数', fontsize=11)
    ax.set_title('客户关系变动分布', fontsize=11, pad=8)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.grid(True, axis='y', linestyle=':', alpha=0.3)
    ax.set_axisbelow(True)
    # 标注总计
    ax.text(2.4, max(vals) * 0.85, f'共 {ret["total_compared_hospitals"]} 家\n医院', ha='center', va='top',
            fontsize=9.5, color='gray', bbox=dict(boxstyle='round,pad=0.3', facecolor=GRAY_BG, edgecolor='none'))

    # 子图 2：保留率对比（医院数 vs Index 加权）
    ax = axes[1]
    metrics_cats = ['按医院数', '按 Index\n加权']
    metric_vals = [ret['retention_rate_count_pct'], ret['retention_rate_idx_weighted_pct']]
    bars = ax.bar(metrics_cats, metric_vals, color=[LIGHT, BLUE], edgecolor='white', linewidth=1, width=0.5)
    for bar, v in zip(bars, metric_vals):
        ax.text(bar.get_x() + bar.get_width()/2, v + 1.5, f'{v}%', ha='center', va='bottom', fontsize=10.5, fontfamily='Kaiti SC')
    # G1 调研中受访者偏好的"高保留率方案"对应 92% 保留率（67% 受访者选择）
    ax.axhline(92, color=RED, linestyle='--', linewidth=1, alpha=0.6)
    ax.text(1.4, 93, 'G1 调研偏好方案 92%\n(67% 受访者选择)', fontsize=8.5, color=RED, ha='right')
    ax.set_ylabel('保留率 (%)', fontsize=11)
    ax.set_ylim(0, 100)
    ax.set_title('保留率：两种计算口径对比', fontsize=11, pad=8)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.grid(True, axis='y', linestyle=':', alpha=0.3)
    ax.set_axisbelow(True)

    fig.text(0.5, 0.01, '图 5-3    湖南样本：客户保留率与震荡分布', ha='center', fontsize=10.5, fontfamily='Kaiti SC')
    plt.tight_layout(rect=[0, 0.04, 1, 1])
    plt.savefig(f'{OUT}/fig5-3.png', bbox_inches='tight', facecolor='white')
    plt.close()
    print('Saved fig5-3.png')


def fig_5_4():
    """图 5-4 三省份计算时间与规模"""
    rows = []
    for tag, label in [(MAIN_RUN['上海'], '上海 BC'), (MAIN_RUN['湖南'], '湖南 BC'), (MAIN_RUN['新疆'], '新疆 BC')]:
        with open(f'{DATA}/{tag}/result.json') as f:
            r = json.load(f)
        rows.append({
            'label': label,
            'N': r['meta']['hospitalsCount'],
            'K': r['meta']['territoriesCount'],
            'NK': r['meta']['hospitalsCount'] * r['meta']['territoriesCount'],
            't': r['meta']['elapsedSec'],
        })

    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.5))

    # 子图 1：耗时柱状
    ax = axes[0]
    x = np.arange(len(rows))
    bars = ax.bar(x, [r['t'] for r in rows], color=DARK, edgecolor='white', linewidth=1, width=0.55)
    for bar, r in zip(bars, rows):
        ax.text(bar.get_x() + bar.get_width()/2, r['t'] + 0.15, f'{r["t"]:.1f}s', ha='center', va='bottom', fontsize=10)
    ax.set_xticks(x)
    ax.set_xticklabels([r['label'] for r in rows], fontsize=10)
    ax.set_ylabel('计算耗时（秒）', fontsize=11)
    ax.set_title('三省份算法计算耗时', fontsize=11, pad=6)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.grid(True, axis='y', linestyle=':', alpha=0.3)
    ax.set_axisbelow(True)
    # 参考线：人工方案 4-8 周
    ax.text(2.6, max(r['t'] for r in rows) * 0.9, '对比：人工\n方案 4-8 周', ha='center', fontsize=9, color='gray',
            bbox=dict(boxstyle='round,pad=0.3', facecolor=GRAY_BG, edgecolor='none'))

    # 子图 2：规模 vs 耗时（散点+趋势）
    ax = axes[1]
    nks = [r['NK'] for r in rows]
    ts = [r['t'] for r in rows]
    ax.scatter(nks, ts, s=120, color=DARK, edgecolor='white', linewidth=1.5, zorder=3)
    for r in rows:
        ax.annotate(r['label'], (r['NK'], r['t']), xytext=(8, 8), textcoords='offset points',
                    fontsize=9.5, color='black')
    ax.set_xlabel('问题规模 N×K（医院数 × 辖区数）', fontsize=11)
    ax.set_ylabel('计算耗时（秒）', fontsize=11)
    ax.set_title('规模 vs 耗时', fontsize=11, pad=6)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.grid(True, linestyle=':', alpha=0.3)
    ax.set_axisbelow(True)

    fig.text(0.5, 0.01, '图 5-4    三省份计算耗时对比', ha='center', fontsize=10.5, fontfamily='Kaiti SC')
    plt.tight_layout(rect=[0, 0.04, 1, 1])
    plt.savefig(f'{OUT}/fig5-4.png', bbox_inches='tight', facecolor='white')
    plt.close()
    print('Saved fig5-4.png')


def fig_5_5():
    """图 5-5 SA 迭代次数敏感性扫描（5.4.2 节）

    每个档位 10 次独立重复，绘制均值折线 + 标准差误差棒。
    左图为 To-Be CV，右图为 CV 改善幅度；灰带表示 ±1 个标准差。
    """
    import statistics as st

    AS_IS = {'上海': 63.8, '湖南': 44.3, '新疆': 47.9}
    ITERS = [100000, 300000, 500000, 1000000]

    by_prov = {}
    for prov in ['上海', '湖南', '新疆']:
        series = []
        for it in ITERS:
            cvs = []
            for d in sorted(Path(f'{DATA}/replicates/sweep').glob(f'{prov}-iter{it}-r*')):
                mf = d / 'metrics.json'
                if mf.exists():
                    cvs.append(json.load(open(mf))['index_balance']['to_be']['cv_pct'])
            if not cvs:
                continue
            mean = st.mean(cvs)
            sd = st.stdev(cvs) if len(cvs) > 1 else 0.0
            a = AS_IS[prov]
            series.append({
                'iterations': it, 'n': len(cvs),
                'cv_mean': mean, 'cv_sd': sd,
                'imp_mean': (a - mean) / a * 100,
                'imp_sd': sd / a * 100,
            })
        by_prov[prov] = series

    # 三省需可区分：原 BLUE 与 DARK 同为 C_PRIMARY，图上无法分辨
    color_map = {'上海': C_PRIMARY, '湖南': C_SECOND, '新疆': C_ACCENT}
    iter_ticks = [100, 300, 500, 1000]
    iter_labels = ['100K', '300K', '500K\n（默认）', '1M']

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))

    # 子图 1：To-Be CV 均值 ± 标准差（含 As-Is 参考线）
    ax = axes[0]
    for prov, rs in by_prov.items():
        x = [r['iterations'] / 1000 for r in rs]
        y = [r['cv_mean'] for r in rs]
        e = [r['cv_sd'] for r in rs]
        c = color_map[prov]
        ax.errorbar(x, y, yerr=e, marker='o', linewidth=1.6, markersize=6,
                    color=c, label=prov, capsize=3, elinewidth=1.0)
        ax.fill_between(x, [a - b for a, b in zip(y, e)],
                        [a + b for a, b in zip(y, e)], color=c, alpha=0.10)
        a = AS_IS[prov]
        ax.axhline(a, color=c, linestyle=':', linewidth=0.7, alpha=0.45)
        ax.text(86, a, f'As-Is {a:.1f}%', fontsize=8, color=c,
                va='bottom', ha='left')
    ax.set_xscale('log')
    ax.set_xticks(iter_ticks)
    ax.set_xticklabels(iter_labels, fontsize=9)
    ax.set_xlabel('SA 迭代次数（对数刻度）', fontsize=10.5)
    ax.set_ylabel('To-Be CV (%)', fontsize=10.5)
    ax.set_title('SA 迭代次数 vs To-Be CV（均值 ± 标准差，n=10）', fontsize=11, pad=6)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.grid(True, linestyle=':', alpha=0.3)
    ax.set_axisbelow(True)
    ax.legend(loc='upper right', frameon=False, fontsize=9)
    ax.set_xlim(80, 1400)

    # 子图 2：CV 改善幅度均值 ± 标准差
    ax = axes[1]
    for prov, rs in by_prov.items():
        x = [r['iterations'] / 1000 for r in rs]
        y = [r['imp_mean'] for r in rs]
        e = [r['imp_sd'] for r in rs]
        c = color_map[prov]
        ax.errorbar(x, y, yerr=e, marker='o', linewidth=1.6, markersize=6,
                    color=c, label=prov, capsize=3, elinewidth=1.0)
        ax.fill_between(x, [a - b for a, b in zip(y, e)],
                        [a + b for a, b in zip(y, e)], color=c, alpha=0.10)
    ax.axhline(0, color='black', linewidth=0.5)
    ax.set_xscale('log')
    ax.set_xticks(iter_ticks)
    ax.set_xticklabels(iter_labels, fontsize=9)
    ax.set_xlabel('SA 迭代次数（对数刻度）', fontsize=10.5)
    ax.set_ylabel('CV 改善幅度 (%)', fontsize=10.5)
    ax.set_title('SA 迭代次数 vs CV 改善幅度（均值 ± 标准差，n=10）', fontsize=11, pad=6)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.grid(True, linestyle=':', alpha=0.3)
    ax.set_axisbelow(True)
    ax.legend(loc='center right', frameon=False, fontsize=9)
    ax.set_xlim(80, 1400)

    fig.text(0.5, 0.01,
             '图 5-5    SA 迭代次数对 To-Be CV 的敏感性扫描（每档 10 次重复，误差棒为标准差）',
             ha='center', fontsize=10.5, fontfamily='Kaiti SC')
    plt.tight_layout(rect=[0, 0.04, 1, 1])
    plt.savefig(f'{OUT}/fig5-5.png', bbox_inches='tight', facecolor='white')
    plt.close()
    print('Saved fig5-5.png')


if __name__ == '__main__':
    fig_5_1()
    fig_5_2()
    fig_5_3()
    fig_5_4()
    fig_5_5()
    print('\nAll 5 figures generated.')
