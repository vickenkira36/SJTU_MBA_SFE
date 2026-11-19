"""由 data/case/output/exp/summary.json 生成第五章 5.5 节表格（markdown），避免手工抄数出错。
每格取 10 次运行中按代价函数最优的一次，与第五章主结果的取法一致。
用法：python3 scripts/exp/aggregate.py && python3 scripts/exp/make-tables.py"""
import json

S = json.load(open('data/case/output/exp/summary.json'))
PROVS = ['上海', '湖南', '新疆']


def f(x, d=1):
    return f'{x:.{d}f}'


def table_a():
    rows = [('base/default', '两阶段（不加历史惩罚）'),
            ('A/hist6400', '6400'), ('A/hist1600', '1600'), ('A/hist800', '800'),
            ('A/hist400', '400'), ('A/hist200', '200'), ('A/hist100', '100')]
    out = ['| 历史惩罚阈值 θ_H | 上海 CV（%） | 上海保留率（%） | 湖南 CV（%） | 湖南保留率（%） | 新疆 CV（%） | 新疆保留率（%） |',
           '|---|---|---|---|---|---|---|']
    for cfg, label in rows:
        cells = []
        for p in PROVS:
            s = S[cfg][p]
            cells += [f(s['best']['cv']), f(s['best']['ret_idx'])]
        out.append(f'| {label} | ' + ' | '.join(cells) + ' |')
    return '\n'.join(out)


def table_bc():
    rows = [('base/default', '完整流程：六层聚类 + 退火'),
            ('B/random', '随机初始解 + 退火'),
            ('B/kmeans', 'K-Means 初始解 + 退火'),
            ('C/layered-noSA', '只做六层聚类，不退火'),
            ('C/random-noSA', '随机初始解，不退火'),
            ('C/kmeans-noSA', 'K-Means 初始解，不退火'),
            ('C/noSplit', '不做虚拟拆分（六层聚类 + 退火）')]
    out = ['| 方案 | 上海 CV（%） | 上海半径（km） | 湖南 CV（%） | 湖南半径（km） | 新疆 CV（%） | 新疆半径（km） |',
           '|---|---|---|---|---|---|---|']
    for cfg, label in rows:
        cells = []
        for p in PROVS:
            s = S[cfg][p]
            cells += [f(s['best']['cv']), f(s['best']['radius'])]
        out.append(f'| {label} | ' + ' | '.join(cells) + ' |')
    return '\n'.join(out)


def table_e():
    """参数敏感性：原参数一行在前，其余每个参数只列改动后的取值；Hungarian 权重只影响保留率，在正文报告。"""
    groups = [
        ('Index 销量权重 w_s（原 0.5）', [('E/ws0.3', '0.3'), ('E/ws0.7', '0.7')]),
        ('Index 阈值 θ_I（原 200）', [('E/theta100', '100'), ('E/theta150', '150'), ('E/theta250', '250'), ('E/theta300', '300')]),
        ('城市数上限 c_max（原 5）', [('E/city3', '3'), ('E/city4', '4'), ('E/city6', '6')]),
        ('医院数上限 n_max（原 15）', [('E/cap8', '8'), ('E/cap10', '10'), ('E/cap20', '20')]),
        ('跨度系数（原 3）', [('E/dist1', '1'), ('E/dist5', '5'), ('E/dist10', '10')]),
    ]
    out = ['| 参数 | 取值 | 上海 CV（%） | 上海半径（km） | 湖南 CV（%） | 湖南半径（km） | 新疆 CV（%） | 新疆半径（km） |',
           '|---|---|---|---|---|---|---|---|']
    def cells(cfg):
        return ' | '.join(f(S[cfg][p]['best'][k]) for p in PROVS for k in ('cv', 'radius'))
    out.append('| 原参数 | — | ' + cells('base/default') + ' |')
    for gname, items in groups:
        for i, (cfg, label) in enumerate(items):
            out.append(f"| {gname if i == 0 else ''} | {label} | " + cells(cfg) + ' |')
    return '\n'.join(out)


if __name__ == '__main__':
    print('## A\n' + table_a() + '\n\n## B+C\n' + table_bc() + '\n\n## E\n' + table_e())
    print('\n## As-Is')
    for p in PROVS:
        s = S['base/default'][p]
        print(p, 'As-Is CV', s['asis_cv'])
