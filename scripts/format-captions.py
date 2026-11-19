#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""评阅稿题注格式化 + Abstract 分页（在 post_process_docx.py 之后运行）。

依据《上海交通大学 MBA 学位论文格式的统一要求》：
  图题 / 表题：五号楷体，居中（表题在表上方，图题在图下方），编号全文连续（图 1、表 1）
  英文题注：  五号 Times New Roman，居中（Fig.1 / Table 1，按评阅稿要求第 5 条示例）
依据《论文评阅稿的要求》第 4 条：中英文摘要各另起一页。

之所以独立成脚本而不改 post_process_docx.py —— AGENTS.md 将后者列为
「不要改」的表格 OOXML 后处理脚本，本脚本只做题注排版与分页，职责分开。

用法：
    python3 scripts/format-captions.py docs/thesis.docx
"""

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

SIZE = Pt(10.5)              # 五号
FONT_CN = '楷体'
FONT_EN = 'Times New Roman'

CN_CAP = re.compile(r'^(图|表)\s?\d+(?:-\d+)?\s')
EN_CAP = re.compile(r'^(Fig\.|Table\s)\d+(?:-\d+)?\s')

# rPr 中排在 szCs 之后的元素（OOXML 规定子元素顺序，插错位置 Word 可能报文件损坏）
_AFTER_SZCS = ('w:highlight', 'w:u', 'w:effect', 'w:bdr', 'w:shd', 'w:fitText',
               'w:vertAlign', 'w:rtl', 'w:cs', 'w:em', 'w:lang',
               'w:eastAsianLayout', 'w:specVanish', 'w:oMath')


def is_caption(text):
    """题注 = 以编号开头的短行；排除正文里恰好以「表 4-4 ……」开头的句子。"""
    t = text.strip()
    if not (CN_CAP.match(t) or EN_CAP.match(t)):
        return None
    if len(t) > 120 or '。' in t or '|' in t:
        return None
    return 'en' if EN_CAP.match(t) else 'cn'


def style_caption(p, kind):
    is_table = p.text.strip().startswith(('表', 'Table'))
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.first_line_indent = 0
    if is_table:
        pf.keep_with_next = True          # 表题（中、英）与表格同页
    elif kind == 'cn':
        pf.keep_with_next = True          # 中文图题与英文图题同页
        pf.space_after = 0                # 模板 Caption 样式段后 6 磅，挪到英文题注之后
    else:
        pf.space_after = Pt(6)
    for run in p.runs:
        font = run.font
        font.size = SIZE
        font.italic = False               # 模板 Caption 样式自带斜体，图题会继承
        rpr = run._element.get_or_add_rPr()
        szcs = rpr.find(qn('w:szCs'))
        if szcs is None:
            szcs = OxmlElement('w:szCs')
            rpr.insert_element_before(szcs, *_AFTER_SZCS)
        szcs.set(qn('w:val'), str(int(SIZE.pt * 2)))
        rf = rpr.get_or_add_rFonts()
        rf.set(qn('w:ascii'), FONT_EN)
        rf.set(qn('w:hAnsi'), FONT_EN)
        rf.set(qn('w:eastAsia'), FONT_CN if kind == 'cn' else FONT_EN)


def main():
    path = Path(sys.argv[1] if len(sys.argv) > 1 else 'docs/thesis.docx')
    doc = Document(str(path))

    n_cn = n_en = 0
    for p in doc.paragraphs:
        kind = is_caption(p.text)
        if not kind:
            continue
        style_caption(p, kind)
        if kind == 'cn':
            n_cn += 1
        else:
            n_en += 1

    # Abstract 另起一页（摘要由前置节分节符负责，此处只补英文摘要）
    n_break = 0
    for p in doc.paragraphs:
        if p.text.strip() == 'Abstract' and p.style and \
                p.style.name.startswith('Heading'):
            if not p.paragraph_format.page_break_before:
                p.paragraph_format.page_break_before = True
                n_break += 1
            break

    doc.save(str(path))
    print(f'题注格式化：中文 {n_cn} 条、英文 {n_en} 条（五号 / '
          f'{FONT_CN}·{FONT_EN} / 居中 / 非斜体）；Abstract 分页 {n_break} 处')


if __name__ == '__main__':
    main()
