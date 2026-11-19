"""汇总实验目录下各次运行的指标：python3 scripts/exp/summarize.py <目录>..."""
import json, re, sys
from pathlib import Path

def row(d: Path):
    m = json.loads((d / 'metrics.json').read_text())
    log = (d / 'run.log').read_text() if (d / 'run.log').exists() else ''
    cost = re.findall(r'最终best=(\d+)', log)
    ib, gc, rt = m['index_balance'], m['geographic_compactness'], m['retention']
    return {
        'run': d.name,
        'asis_cv': ib['as_is']['cv_pct'],
        'cv': ib['to_be']['cv_pct'],
        'out20': ib['to_be']['out_of_range_count'],
        'radius': gc['to_be']['avg_max_radius_km'],
        'cities': gc['to_be']['avg_city_count'],
        'ret_idx': rt['retention_rate_idx_weighted_pct'],
        'ret_cnt': rt['retention_rate_count_pct'],
        'cost': int(cost[-1]) if cost else None,
    }

if __name__ == '__main__':
    import glob
    dirs = [Path(p) for a in sys.argv[1:] for p in sorted(glob.glob(a))]
    print(f"{'run':28s} {'AsIsCV':>7s} {'CV':>6s} {'超20':>4s} {'半径':>6s} {'城市':>5s} {'保留Idx':>7s} {'保留数':>6s} {'cost':>12s}")
    for d in dirs:
        if not (d / 'metrics.json').exists():
            continue
        r = row(d)
        print(f"{r['run']:28s} {r['asis_cv']:7.1f} {r['cv']:6.1f} {r['out20']:4d} {r['radius']:6.1f} {r['cities']:5.2f} {r['ret_idx']:7.1f} {r['ret_cnt']:6.1f} {str(r['cost']):>12s}")
