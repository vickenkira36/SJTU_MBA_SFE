"""
scripts/_scratch-cost-breakdown.py —— 把最终解的代价按 optimizer.ts:210-270 的公式逐项拆开（临时脚本）

复刻 calculateCost 的五个逐辖区项（Index / 城市 / 容量 / 区县 / 地理跨度），
用 result.json 里的 territoryResults 重算。不含 lock 的 1e8 项与历史稳定项
（option2 下 SA 已关掉历史项）。

用法：python3 scripts/_scratch-cost-breakdown.py <result.json> [<result.json> ...]
     python3 scripts/_scratch-cost-breakdown.py --grid      # 按省×dt 汇总 10 次重复均值
"""
import json, math, sys, statistics as st
from pathlib import Path

BASE = 10000
IDX_MIN, IDX_MAX, IDX_TH = 800, 1200, 200
MAX_CITIES, CITY_TH = 5, 1
MAX_HOSP, CAP_TH = 15, 1


def hav(lo1, la1, lo2, la2):
    R = 6371
    dla, dlo = math.radians(la2 - la1), math.radians(lo2 - lo1)
    a = math.sin(dla / 2) ** 2 + math.cos(math.radians(la1)) * math.cos(math.radians(la2)) * math.sin(dlo / 2) ** 2
    return 2 * math.asin(math.sqrt(a)) * R


def breakdown(path, district_threshold=1):
    r = json.loads(Path(path).read_text())
    t = dict(index=0.0, city=0.0, capacity=0.0, district=0.0, distance=0.0)
    for tr in r['territoryResults']:
        hs = tr['hospitals']
        if not hs:
            continue
        s = tr['totalIndex']
        if s < IDX_MIN:
            t['index'] += ((IDX_MIN - s) / IDX_TH) ** 2 * BASE
        elif s > IDX_MAX:
            t['index'] += ((s - IDX_MAX) / IDX_TH) ** 2 * BASE
        nc = len({h['city'] for h in hs if h.get('city')})
        if nc > MAX_CITIES:
            t['city'] += (nc - MAX_CITIES) / CITY_TH * BASE
        n = len(hs)
        if n > MAX_HOSP:
            t['capacity'] += (n - MAX_HOSP) / CAP_TH * BASE
        nd = len({h['district'] for h in hs if h.get('district')})
        if nd > 1 and district_threshold > 0:
            t['district'] += (nd - 1) / district_threshold * BASE
        wc = [h for h in hs if h.get('latitude') and h.get('longitude')]
        if len(wc) > 1:
            cla = sum(h['latitude'] for h in wc) / len(wc)
            clo = sum(h['longitude'] for h in wc) / len(wc)
            md = max(hav(h['longitude'], h['latitude'], clo, cla) for h in wc)
            t['distance'] += 3 * md * md
    return t


def pct(t):
    tot = sum(t.values()) or 1
    return {k: v / tot * 100 for k, v in t.items()}


if __name__ == '__main__':
    if '--grid' in sys.argv:
        print(f'{"省":<5}{"档位":<8}{"总代价(逐辖区五项)":>20}' + ''.join(f'{k:>12}' for k in
              ['Index%', '城市%', '容量%', '区县%', '跨度%']) + '   [区县项按dt=1统一计价]')
        for prov in ['上海', '湖南', '新疆']:
            cells = [('CTRL', Path('data/case/output/replicates/main').glob(f'{prov}-r*'))]
            for dt in [0, 2, 3, 5]:
                cells.append((f'dt={dt}', Path(f'data/case/output/_ablation-district/dt{dt}').glob(f'{prov}-r*')))
            for label, dirs in cells:
                bs = [breakdown(d / 'result.json') for d in sorted(dirs) if (d / 'result.json').exists()]
                if not bs:
                    continue
                avg = {k: st.mean([b[k] for b in bs]) for k in bs[0]}
                tot = sum(avg.values())
                p = pct(avg)
                print(f'{prov:<5}{label:<8}{tot:>20,.0f}' + ''.join(
                    f'{p[k]:>11.1f}%' for k in ['index', 'city', 'capacity', 'district', 'distance']))
            print()
    else:
        for p in sys.argv[1:]:
            b = breakdown(p)
            print(p, {k: round(v) for k, v in b.items()}, {k: round(v, 1) for k, v in pct(b).items()})
