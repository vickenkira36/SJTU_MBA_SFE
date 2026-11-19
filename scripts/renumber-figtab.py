#!/usr/bin/env python3
"""把 docs/thesis.md 的图表编号改为按章编号（图 4-1、表 5-2），并同步正文引用与英文题注。

可重复运行：按当前各图表在正文中的位置重新排号，所以增删图表后再跑一次即可补齐序号。
附录不参与（附录图表另行编号）。引用了不存在的图表编号时会列出警告，不做改动。

用法：python3 scripts/renumber-figtab.py [--dry-run]
"""
import re
import sys
from pathlib import Path

PATH = Path('docs/thesis.md')
CN_NUM = {'一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}
LABEL = r'\d+(?:-\d+)?'


def main(dry_run: bool) -> None:
    lines = PATH.read_text(encoding='utf-8').split('\n')
    chapter = 0
    counters = {'图': {}, '表': {}}
    mapping = {'图': {}, '表': {}}
    cap_lines = []  # (行号, 类型, 旧编号, 新编号)

    for i, line in enumerate(lines):
        m = re.match(r'^# 第(.)章', line)
        if m:
            chapter = CN_NUM[m.group(1)]
            continue
        if line.startswith('# ') and not line.startswith('# 第'):
            if chapter:  # 进入参考文献 / 附录后不再编号
                chapter = -1
            continue
        if chapter <= 0:
            continue
        fm = re.match(rf'^!\[图 ({LABEL}) ', line)
        nxt = next((l for l in lines[i + 1:i + 4] if l.strip()), '')
        tm = re.match(rf'^表 ({LABEL}) ', line) if nxt.startswith('Table ') else None
        for kind, mm in (('图', fm), ('表', tm)):
            if not mm:
                continue
            counters[kind][chapter] = counters[kind].get(chapter, 0) + 1
            new = f'{chapter}-{counters[kind][chapter]}'
            old = mm.group(1)
            if old in mapping[kind] and mapping[kind][old] != new:
                sys.exit(f'第 {i + 1} 行：{kind} {old} 编号重复')
            mapping[kind][old] = new
            cap_lines.append((i, kind, old, new))

    # 排除词内的“表/图”：代表、列表、发表、报表、量表、附表、图表；地图、意图、试图、构图、附图等
    ref = re.compile(rf'(?<![0-9\-代列发报量外仪附图地意试企构绘制蓝版插])(图|表)\s?({LABEL})(?![0-9-])')
    en = re.compile(rf'^(Fig\.|Table )({LABEL})(?= )')
    warnings = []
    out = []
    for i, line in enumerate(lines):
        def sub(m):
            kind, old = m.group(1), m.group(2)
            if old in mapping[kind]:
                return f'{kind} {mapping[kind][old]}'
            warnings.append(f'第 {i + 1} 行引用了不存在的 {kind} {old}')
            return m.group(0)
        new_line = ref.sub(sub, line)
        em = en.match(new_line)
        if em:
            kind = '图' if em.group(1) == 'Fig.' else '表'
            old = em.group(2)
            if old in mapping[kind]:
                new_line = en.sub(lambda m: f'{m.group(1)}{mapping[kind][old]}', new_line, count=1)
        out.append(new_line)

    for kind in ('图', '表'):
        changed = [f'{o}→{n}' for o, n in mapping[kind].items() if o != n]
        print(f'{kind}：共 {len(mapping[kind])} 个，改号 {len(changed)} 个：' + '，'.join(changed))
    for w in warnings:
        print('⚠ ' + w)
    if not dry_run:
        PATH.write_text('\n'.join(out), encoding='utf-8')
        print(f'已写回 {PATH}')


if __name__ == '__main__':
    main('--dry-run' in sys.argv)
