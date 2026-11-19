"""汇总补充实验结果：python3 scripts/exp/aggregate.py
读取 data/case/output/exp/<组>/<配置>/<省>-s<种子>/，按配置 × 省份给出：
  中位数与范围（CV、保留率），以及按代价函数选出的最优一次（与第五章主结果的选优口径一致）。
输出 data/case/output/exp/summary.json 与 summary.md。"""
import json
import re
import statistics as st
from collections import defaultdict
from pathlib import Path

ROOT = Path('data/case/output/exp')
PROVS = ['上海', '湖南', '新疆']


def load(d: Path):
    m = json.loads((d / 'metrics.json').read_text())
    log = (d / 'run.log').read_text() if (d / 'run.log').exists() else ''
    cost = re.findall(r'最终best=(\d+)', log)
    ib, gc, rt = m['index_balance'], m['geographic_compactness'], m['retention']
    return {
        'asis_cv': ib['as_is']['cv_pct'],
        'asis_radius': gc['as_is']['avg_max_radius_km'],
        'asis_cities': gc['as_is']['avg_city_count'],
        'cv': ib['to_be']['cv_pct'],
        'out20': ib['to_be']['out_of_range_count'],
        'radius': gc['to_be']['avg_max_radius_km'],
        'cities': gc['to_be']['avg_city_count'],
        'ret_idx': rt['retention_rate_idx_weighted_pct'],
        'ret_cnt': rt['retention_rate_count_pct'],
        'cost': int(cost[-1]) if cost else None,
    }


def summarize(runs):
    med = lambda k: round(st.median(r[k] for r in runs), 2)
    rng = lambda k: [min(r[k] for r in runs), max(r[k] for r in runs)]
    best = min(runs, key=lambda r: (r['cost'] if r['cost'] is not None else float('inf')))
    return {
        'n': len(runs),
        'asis_cv': runs[0]['asis_cv'],
        'cv_med': med('cv'), 'cv_rng': rng('cv'),
        'out20_med': med('out20'),
        'radius_med': med('radius'), 'radius_rng': rng('radius'),
        'cities_med': med('cities'),
        'ret_idx_med': med('ret_idx'), 'ret_idx_rng': rng('ret_idx'),
        'ret_cnt_med': med('ret_cnt'),
        'best': {k: best[k] for k in ('cv', 'out20', 'radius', 'cities', 'ret_idx', 'ret_cnt', 'cost')},
    }


def main():
    groups = defaultdict(lambda: defaultdict(list))
    for mpath in ROOT.glob('*/*/*/metrics.json'):
        d = mpath.parent
        cfg = f'{d.parent.parent.name}/{d.parent.name}'
        prov = d.name.split('-s')[0]
        groups[cfg][prov].append(load(d))
    out = {cfg: {p: summarize(rs) for p, rs in provs.items()} for cfg, provs in sorted(groups.items())}
    (ROOT / 'summary.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))

    lines = ['# 补充实验汇总（每格：中位数 [最小, 最大]；n = 种子数）', '']
    for prov in PROVS:
        lines += [f'## {prov}', '',
                  '| 配置 | n | CV 中位 | CV 范围 | 超±20% | 半径中位 | 城市 | 保留(Index)中位 | 保留范围 | 保留(数) | 最优一次 CV/半径/保留 |',
                  '|---|---|---|---|---|---|---|---|---|---|---|']
        for cfg, provs in out.items():
            if prov not in provs:
                continue
            s = provs[prov]
            b = s['best']
            lines.append(f"| {cfg} | {s['n']} | {s['cv_med']} | {s['cv_rng'][0]}–{s['cv_rng'][1]} | {s['out20_med']} | "
                         f"{s['radius_med']} | {s['cities_med']} | {s['ret_idx_med']} | {s['ret_idx_rng'][0]}–{s['ret_idx_rng'][1]} | "
                         f"{s['ret_cnt_med']} | {b['cv']}/{b['radius']}/{b['ret_idx']} |")
        lines.append('')
    (ROOT / 'summary.md').write_text('\n'.join(lines))
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
