#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 docs/修改说明.md 排成修改稿首页（学校邮件："修改说明附在论文的首页"）。

修改说明只用到四种写法：一级标题、普通段落、整行加粗的小标题、pipe table。
排版：标题小三黑体居中；正文五号、表格小五，宋体 / Times New Roman，单倍行距，无首行缩进；
表格全框线，列宽按 md 分隔行的短横线数分配；修改说明之后的封面另起一页。

用法：
    python3 scripts/make-blind-copy.py docs/thesis.docx /tmp/blind.docx
    python3 scripts/add-revision-note.py /tmp/blind.docx docs/修改说明.md 输出.docx
"""
import os
import re
import sys

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Twips

CJK = os.environ.get('NOTE_FONT', '宋体')     # 预览时可换成本机有的字体


def para_fmt(p, align=None):
    pPr = p._p.get_or_add_pPr()
    sp = OxmlElement('w:spacing')
    for k, v in (('w:before', '0'), ('w:after', '0'), ('w:line', '240'), ('w:lineRule', 'auto')):
        sp.set(qn(k), v)
    ind = OxmlElement('w:ind')
    for k in ('w:firstLine', 'w:firstLineChars', 'w:left', 'w:leftChars'):
        ind.set(qn(k), '0')
    pPr.append(sp)
    pPr.append(ind)
    if align is not None:
        p.alignment = align


def add_runs(p, text, size=10.5, bold=False, cjk=None):
    """**加粗** 片段单独成 run。"""
    for k, part in enumerate(re.split(r'\*\*', text)):
        if not part:
            continue
        r = p.add_run(part)
        r.font.size = Pt(size)
        r.font.name = 'Times New Roman'
        r._r.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), cjk or CJK)
        r.bold = bold or k % 2 == 1


def set_borders(tbl):
    tblPr = tbl._tbl.tblPr
    borders = OxmlElement('w:tblBorders')
    for side in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        e = OxmlElement(f'w:{side}')
        for k, v in (('w:val', 'single'), ('w:sz', '4'), ('w:space', '0'), ('w:color', '000000')):
            e.set(qn(k), v)
        borders.append(e)
    layout = OxmlElement('w:tblLayout')
    layout.set(qn('w:type'), 'fixed')
    look = tblPr.find(qn('w:tblLook'))
    if look is not None:
        look.addprevious(borders)
        look.addprevious(layout)
    else:
        tblPr.append(borders)
        tblPr.append(layout)


def build(doc, md_lines, width):
    """按 md 生成元素（追加在文末），返回生成的元素列表。"""
    made = []
    i = 0
    while i < len(md_lines):
        line = md_lines[i].rstrip()
        if not line:
            i += 1
            continue
        if line.startswith('# '):
            p = doc.add_paragraph()
            add_runs(p, re.sub(r'\s*\{[^}]*\}', '', line[2:]), size=15, bold=True, cjk='黑体')
            para_fmt(p, WD_ALIGN_PARAGRAPH.CENTER)
            p.paragraph_format.space_after = Pt(6)
            made.append(p._p)
            i += 1
        elif line.startswith('|'):
            rows = []
            while i < len(md_lines) and md_lines[i].startswith('|'):
                rows.append([c.strip() for c in md_lines[i].strip().strip('|').split('|')])
                i += 1
            dashes = [len(c) for c in rows[1]]
            rows = [rows[0]] + rows[2:]
            ws = [int(width * d / sum(dashes)) for d in dashes]
            tbl = doc.add_table(rows=len(rows), cols=len(ws))
            set_borders(tbl)
            for gc, w in zip(tbl._tbl.tblGrid.findall(qn('w:gridCol')), ws):
                gc.set(qn('w:w'), str(w))
            for r, cells in enumerate(rows):
                for c, text in enumerate(cells):
                    cell = tbl.cell(r, c)
                    cell.width = Twips(ws[c])
                    p = cell.paragraphs[0]
                    add_runs(p, text, size=9, bold=(r == 0))     # 表格小五，保证一页排下
                    para_fmt(p, WD_ALIGN_PARAGRAPH.CENTER if r == 0 else None)
            made.append(tbl._tbl)
        else:
            p = doc.add_paragraph()
            add_runs(p, line)
            para_fmt(p)
            if re.fullmatch(r'\*\*[^*]+\*\*', line):      # 小标题：与上文留一点间距
                p.paragraph_format.space_before = Pt(6)
                p.paragraph_format.space_after = Pt(3)
            elif made and made[-1].tag == qn('w:tbl'):    # 表后的段落
                p.paragraph_format.space_before = Pt(6)
            made.append(p._p)
            i += 1
    return made


def main():
    src, md, dst = sys.argv[1:4]
    doc = docx.Document(src)
    sec = doc.sections[0]
    width = sec.page_width - sec.left_margin - sec.right_margin
    width = int(width / 635)                         # EMU → twips
    made = build(doc, open(md, encoding='utf-8').read().split('\n'), width)
    body = doc.element.body
    for k, e in enumerate(made):                     # 挪到文首
        body.insert(k, e)
    # 修改说明之后的第一个段落（封面）另起一页
    nxt = next(e for e in body[len(made):] if e.tag == qn('w:p'))
    pPr = nxt.find(qn('w:pPr'))
    if pPr is None:
        pPr = OxmlElement('w:pPr')
        nxt.insert(0, pPr)
    pbb = OxmlElement('w:pageBreakBefore')
    before = [e for e in pPr if e.tag in (qn('w:pStyle'), qn('w:keepNext'), qn('w:keepLines'))]
    if before:                                       # 子元素顺序：pStyle、keepNext、keepLines 之后
        before[-1].addnext(pbb)
    else:
        pPr.insert(0, pbb)
    doc.save(dst)
    print(f'修改说明已加到首页：{dst}')


if __name__ == '__main__':
    main()
