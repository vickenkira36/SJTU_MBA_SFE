#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按安泰 MBA 论文格式样本修正 thesis.md 的标点与加粗。

用法：
    python3 scripts/fix-punctuation.py            # 预演，只打印将要做的改动
    python3 scripts/fix-punctuation.py --apply    # 实际写回

修正项（对应 public/安泰MBA论文格式样本.doc）：
  1 直引号 " ' → 弯引号 “ ” ‘ ’（按行内顺序配对）
  2 正文加粗 16 处 → 去粗（样本未授权正文加粗）
  3 表题加粗 12 处 → 去粗（样本要求表题五号楷体，非加粗）
  4 句号后多余空格 → 删除
  6 省略号 ... → ……
  7 表内数据强调加粗 **87.4%** → 去粗

屏蔽区不动：YAML 头、HTML 批注、LaTeX 公式、行内代码、URL、
markdown 链接与图片、引用键 [@key]、表格分隔行。
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MD = ROOT / 'docs' / 'thesis.md'

MASKS = [
    r'\A---\n.*?\n---\n',                 # YAML 头
    r'<!--.*?-->',                        # HTML 批注
    r'\$\$.*?\$\$',                       # 块级公式
    r'(?<!\$)\$[^$\n]+\$(?!\$)',          # 行内公式
    r'`[^`\n]+`',                         # 行内代码
    r'!?\[[^\]\n]*\]\([^)\n]*\)',         # 链接 / 图片
    r'\[@[\w:-]+(?:\s*;\s*@[\w:-]+)*\]',  # 引用键
    r'https?://\S+',                      # URL
    r'^\s*\|[\s|:-]+\|\s*$',              # 表格分隔行
]

# 第 2 项：正文加粗，按精确原文去粗
BODY_BOLD = [
    '**唯二直接测量收缩/扩张场景优先级**',
    '**业务策略型参数**',
    '**0-1 非线性规划**',
    '**问题规模。**',
    '**一对一城市前置处理**',
    '**运行环境。**',
    '**单进程单线程**',
    '**三个样本的问题规模。**',
    '**随机性与结果选取。**',
    '**每省独立重复运行 10 次后按代价函数取最优**',
    '**Index 构成**',
    '**预处理**',
    '**惩罚框架**',
    '**模拟退火**',
    '**Hungarian 匹配**',
    '**原则性指引**',
]

# 第 7 项：表内数据强调
TABLE_BOLD = ['**87.4%**']


def masked_spans(text):
    """返回屏蔽区间列表 [(start, end), ...]。"""
    spans = []
    for pat in MASKS:
        for m in re.finditer(pat, text, re.S | re.M):
            spans.append((m.start(), m.end()))
    return spans


def in_mask(pos, spans):
    return any(a <= pos < b for a, b in spans)


def fix_quotes(text, log):
    """直引号按行内顺序配对为弯引号，屏蔽区不动。"""
    spans = masked_spans(text)
    out = list(text)
    line_start, n_d, n_s = 0, 0, 0
    for line in text.split('\n'):
        # 双引号
        pos = [line_start + m.start() for m in re.finditer(r'"', line)]
        pos = [p for p in pos if not in_mask(p, spans)]
        for k, p in enumerate(pos):
            out[p] = '“' if k % 2 == 0 else '”'
            n_d += 1
        # 单引号（仅中文相邻，避免动 English possessive）
        for m in re.finditer(r"'", line):
            p = line_start + m.start()
            if in_mask(p, spans):
                continue
            before = line[m.start() - 1] if m.start() else ''
            after = line[m.start() + 1] if m.start() + 1 < len(line) else ''
            if re.search(r'[一-鿿]', before + after):
                out[p] = '‘' if n_s % 2 == 0 else '’'
                n_s += 1
        line_start += len(line) + 1
    log.append(f'1 引号：双引号 {n_d} 个 → {n_d // 2} 对弯引号；'
               f'中文单引号 {n_s} 个 → {n_s // 2} 对')
    return ''.join(out)


def fix_bold(text, log):
    """去掉正文加粗、表题加粗、表内数据加粗。"""
    n = 0
    for s in BODY_BOLD:
        c = text.count(s)
        if c:
            text = text.replace(s, s[2:-2])
            n += c
    log.append(f'2 正文加粗：去粗 {n} 处')

    tbl = re.findall(r'\*\*(表\s*\d+-\d+[^*]*)\*\*', text)
    text = re.sub(r'\*\*(表\s*\d+-\d+[^*]*)\*\*', r'\1', text)
    log.append(f'3 表题加粗：去粗 {len(tbl)} 处 → {", ".join(t[:12] for t in tbl[:4])}…')

    m = 0
    for s in TABLE_BOLD:
        c = text.count(s)
        if c:
            text = text.replace(s, s[2:-2])
            m += c
    log.append(f'7 表内数据加粗：去粗 {m} 处')
    return text


def fix_spaces(text, log):
    """删除中文句末标点后的多余空格（屏蔽区与表格行不动）。"""
    spans = masked_spans(text)
    out, n = [], 0
    pos = 0
    for line in text.split('\n'):
        if line.lstrip().startswith('|'):
            out.append(line)
            pos += len(line) + 1
            continue
        new, last = [], 0
        for m in re.finditer(r'([。：；！？])([ \t]+)(?=[^\s])', line):
            if in_mask(pos + m.start(), spans):
                continue
            new.append(line[last:m.start()] + m.group(1))
            last = m.end()
            n += 1
        new.append(line[last:])
        out.append(''.join(new))
        pos += len(line) + 1
    log.append(f'4 句末标点后多余空格：删除 {n} 处')
    return '\n'.join(out)


def fix_ellipsis(text, log):
    """半角省略号 → 六点省略号。"""
    spans = masked_spans(text)
    n = 0
    for m in reversed(list(re.finditer(r'（0, 1, 2, \.\.\.）', text))):
        if in_mask(m.start(), spans):
            continue
        text = text[:m.start()] + '（0、1、2、……）' + text[m.end():]
        n += 1
    log.append(f'6 省略号：修正 {n} 处')
    return text


def main():
    apply = '--apply' in sys.argv
    src = MD.read_text(encoding='utf-8')
    log = []
    t = fix_quotes(src, log)
    t = fix_bold(t, log)
    t = fix_spaces(t, log)
    t = fix_ellipsis(t, log)

    print('\n'.join(log))
    print(f'\n字符数 {len(src)} → {len(t)}（差 {len(t) - len(src):+d}）')

    if apply:
        MD.write_text(t, encoding='utf-8')
        print(f'\n✓ 已写回 {MD}')
    else:
        Path('/tmp/thesis-fixed.md').write_text(t, encoding='utf-8')
        print('\n预演模式：结果写到 /tmp/thesis-fixed.md，加 --apply 才写回源文件')


if __name__ == '__main__':
    main()
