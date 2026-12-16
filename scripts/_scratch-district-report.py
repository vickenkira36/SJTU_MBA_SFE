"""
scripts/_scratch-district-report.py —— 区县惩罚消融汇总（临时脚本）

读取：
  对照组 data/case/output/replicates/main/{省}-r1..r10         （现状 dt=1，论文第五章用的那批）
  处理组 data/case/output/_ablation-district/dt{0,1,2,3,5}/{省}-r1..r10

compute-metrics.py 不算区县数，本脚本从 result.json 的 territoryResults[].hospitals[].district
自行补算，并同时给出「按区县名去重」（= optimizer.ts:179 的口径）与「按(城市,区县)去重」两种。

用法：python3 scripts/_scratch-district-report.py
"""
import json, re, statistics as st
from pathlib import Path

PROVS = ['上海', '湖南', '新疆']
COST_RE = re.compile(r'最终best=(\d+)')


def districts_of(result_path: Path):
    r = json.loads(result_path.read_text())
    bare, pair, cities = [], [], []
    for tr in r['territoryResults']:
        hs = tr['hospitals']
        if not hs:
            continue
        bare.append(len({h.get('district') for h in hs if h.get('district')}))
        pair.append(len({(h.get('city'), h.get('district')) for h in hs if h.get('district')}))
        cities.append(len({h.get('city') for h in hs if h.get('city')}))
    n = len(bare) or 1
    return {
        'avg_districts': sum(bare) / n,
        'max_districts': max(bare) if bare else 0,
        'avg_districts_citypair': sum(pair) / n,
        'avg_cities': sum(cities) / n,
    }


def load(run_dir: Path):
    met, res, log = run_dir / 'metrics.json', run_dir / 'result.json', run_dir / 'run.log'
    if not (met.exists() and res.exists()):
        return None
    m = json.loads(met.read_text())
    tb, geo, ret = m['index_balance']['to_be'], m['geographic_compactness']['to_be'], m['retention']
    c = COST_RE.search(log.read_text(errors='replace')) if log.exists() else None
    d = districts_of(res)
    return {
        'dir': str(run_dir), 'cost': int(c.group(1)) if c else None,
        'cv': tb['cv_pct'], 'oor': tb['out_of_range_count'],
        'radius': geo['avg_max_radius_km'], 'maxradius': geo['max_max_radius_km'],
        'cities': geo['avg_city_count'], 'over5': geo['territories_over_5_cities'],
        'ret_idx': ret['retention_rate_idx_weighted_pct'], 'ret_cnt': ret['retention_rate_count_pct'],
        **d,
    }


def ms(v):
    return (st.mean(v), st.stdev(v) if len(v) > 1 else 0.0)


CELLS = [
    ('cv', 'IndexCV%'), ('oor', '超±20%'), ('radius', '均半径km'), ('maxradius', '最大半径km'),
    ('ret_idx', '保留率Idx%'), ('ret_cnt', '保留率数%'),
    ('avg_districts', '均区县数'), ('avg_districts_citypair', '均区县(城+县)'),
    ('cities', '均城市数'), ('over5', '超5城'),
]


def report(label, runs):
    if not runs:
        print(f'  {label:<26} (无数据)')
        return None
    out = {'n': len(runs)}
    parts = []
    for k, _ in CELLS:
        mu, sd = ms([r[k] for r in runs])
        out[k] = {'mean': mu, 'std': sd, 'all': [r[k] for r in runs]}
        parts.append(f'{mu:6.2f}±{sd:4.2f}')
    priced = [r for r in runs if r['cost'] is not None]
    best = min(priced, key=lambda r: r['cost']) if priced else None
    out['best_by_cost'] = best
    print(f'  {label:<26} n={len(runs):<3} ' + '  '.join(parts))
    return out


def main():
    hdr = ' ' * 33 + '  '.join(f'{n:>11}' for _, n in CELLS)
    summary = {}
    for prov in PROVS:
        print('\n' + '=' * 160)
        print(f'【{prov}】  每格 = 10 次重复的 均值±标准差（500K 迭代，与 replicates/main 同配置）')
        print(hdr)
        s = {}
        base = Path(f'data/case/output/replicates/main')
        s['CTRL(现状dt=1)'] = report('对照 replicates/main', [r for r in (load(d) for d in sorted(base.glob(f'{prov}-r*'))) if r])
        for dt in [0, 1, 2, 3, 5]:
            g = Path(f'data/case/output/_ablation-district/dt{dt}')
            s[f'dt={dt}'] = report(f'消融 dt={dt}', [r for r in (load(d) for d in sorted(g.glob(f'{prov}-r*'))) if r])
        summary[prov] = s
        # best-by-cost 行（第五章的选优口径）
        print(f'  -- 各档 best-by-cost（注意：dt 不同则代价函数不同，cost 数值不可跨档比较）--')
        for k, v in s.items():
            b = v and v.get('best_by_cost')
            if b:
                print(f'     {k:<16} cost={b["cost"]:<9} CV={b["cv"]:5.1f}%  超阈={b["oor"]}  '
                      f'半径={b["radius"]:5.1f}km  区县={b["avg_districts"]:.2f}  保留率={b["ret_idx"]:.1f}%')
    Path('data/case/output/_ablation-district/summary.json').write_text(
        json.dumps(summary, ensure_ascii=False, indent=1, default=str))
    print('\n→ data/case/output/_ablation-district/summary.json')


if __name__ == '__main__':
    main()
