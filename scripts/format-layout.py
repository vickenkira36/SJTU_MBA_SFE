#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按《上海交通大学 MBA 学位论文格式的统一要求》与《论文评阅稿的要求》调整版式
（在 format-captions.py 之后运行）。

  扉页：首行下空 3 行写中文题目，英文题目下空 8 行写学校等信息；英文题目二号
  中文摘要：题目（三号黑体）、空一行、「摘　要」（字间空一格）、空一行、
            正文（四号宋体，段首空二格）、空一行、关键词（四号黑体 + 四号宋体）
  英文摘要：题目（三号，全大写，分行居中）、空三行、ABSTRACT、空二行、
            正文（四号，段首空四个字符）、空二行、KEY WORDS
  封面、摘要、目录：不设页码、不设页眉（含页眉横线）——评阅稿要求第 6、7 条
  目录：「目录」三号黑体居中，下空两行；条目五号宋体，各级均顶格；附录只列「附录 1」一行
  章节标题：编号与标题之间空一个字
  公式：居中，编号右对齐，公式与编号之间以点状前导符「……」连接
  数据来源注：小五号宋体，居左，置于图题左下方（表的来源注在表下方）
  图表：表格整表不跨页（超过一页的长表除外），图题、来源注与图同页
  参考文献：五号宋体，段首空二格、回行顶格，每条末尾不加标点
  附录：「附录 1」与附录标题各占一行，四号黑体居中；内容五号宋体
  页眉：右侧题目与页眉横线右端对齐
  超链接：黑色——评阅稿要求第 9 条（除图表外均为黑色字体）

之所以独立成脚本：AGENTS.md 约定不改 post_process_docx.py。

用法：
    python3 scripts/format-layout.py docs/thesis.docx
"""

import copy
import json
import re
import sys
import textwrap
from pathlib import Path

from docx import Document
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Pt
from docx.text.paragraph import Paragraph

ROOT = Path(__file__).resolve().parent.parent
META = json.loads((ROOT / 'docs' / 'thesis-meta.json').read_text(encoding='utf-8'))
M = '{http://schemas.openxmlformats.org/officeDocument/2006/math}'
TEXT_WIDTH = 11906 - 2 * 1588          # A4 宽减左右页边距 2.8 cm（twips）
SRC_PREFIX = ('数据来源：', '资料来源：', '文献来源：')
HEAD_NUM = re.compile(r'^(第 \d+ 章|\d+(?:\.\d+)*) (?=\S)')
# 各编号公式排成显示公式后的实际宽度（磅），量自 Word 导出的 PDF（12 磅，Cambria Math）；
# 公式改动后需重量，未登记的公式中栏按版心 80% 处理。式 (4-10) 较长、本身回行，不登记。
EQ_WIDTH_PT = {'4-1': 258, '4-2': 199, '4-3': 205, '4-4': 260, '4-5': 85, '4-6': 142, '4-7': 148,
               '4-8': 144, '4-9': 124, '4-11': 229, '4-12': 64, '4-13': 163, '4-14': 133, '4-15': 280}
EQ_PAD_PT = 15                         # 公式两侧留白，防止量宽误差导致 Word 把公式折行

_TOC = '''
  <w:style w:type="paragraph" w:styleId="TOC{n}">
    <w:name w:val="toc {n}"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:uiPriority w:val="39"/><w:unhideWhenUsed/>
    <w:pPr><w:spacing w:before="0" w:after="0" w:line="360" w:lineRule="auto"/>
      <w:ind w:left="0" w:firstLine="0" w:firstLineChars="0"/></w:pPr>
    <w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="宋体"/><w:sz w:val="21"/><w:szCs w:val="21"/></w:rPr>
  </w:style>'''

_APPENDIX_HEADING = '''
  <w:style w:type="paragraph" w:customStyle="1" w:styleId="AppendixHeading{n}">
    <w:name w:val="Appendix Heading {n}"/><w:basedOn w:val="Normal"/><w:next w:val="BodyText"/>
    <w:pPr><w:keepNext/><w:keepLines/><w:spacing w:before="{before}" w:after="{after}" w:line="360" w:lineRule="auto"/>
      <w:ind w:firstLine="0" w:firstLineChars="0"/><w:jc w:val="left"/></w:pPr>
    <w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="黑体"/>
      <w:b/><w:bCs/><w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/></w:rPr>
  </w:style>'''

STYLES = f'''
<w:styles {nsdecls('w')}>
  <w:style w:type="paragraph" w:customStyle="1" w:styleId="FrontTitle">
    <w:name w:val="Front Title"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/>
    <w:pPr><w:keepNext/><w:spacing w:before="0" w:after="0" w:line="360" w:lineRule="auto"/>
      <w:ind w:firstLine="0" w:firstLineChars="0"/><w:jc w:val="center"/></w:pPr>
    <w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="黑体"/>
      <w:b/><w:bCs/><w:sz w:val="32"/><w:szCs w:val="32"/></w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:customStyle="1" w:styleId="AppendixTitle">
    <w:name w:val="Appendix Title"/><w:basedOn w:val="Normal"/><w:next w:val="BodyText"/><w:qFormat/>
    <w:pPr><w:keepNext/><w:keepLines/><w:pageBreakBefore/>
      <w:spacing w:before="0" w:after="240" w:line="360" w:lineRule="auto"/>
      <w:ind w:firstLine="0" w:firstLineChars="0"/><w:jc w:val="center"/></w:pPr>
    <w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="黑体"/>
      <w:b/><w:bCs/><w:sz w:val="28"/><w:szCs w:val="28"/></w:rPr>
  </w:style>
{''.join(_APPENDIX_HEADING.format(n=n, before=b, after=a, sz=z) for n, b, a, z in ((2, 240, 120, 24), (3, 120, 60, 21)))}
  <w:style w:type="paragraph" w:styleId="Bibliography">
    <w:name w:val="Bibliography"/><w:basedOn w:val="Normal"/><w:next w:val="Bibliography"/>
    <w:pPr><w:ind w:left="0" w:firstLine="420" w:firstLineChars="200"/></w:pPr>
    <w:rPr><w:sz w:val="21"/><w:szCs w:val="21"/></w:rPr>
  </w:style>{''.join(_TOC.format(n=n) for n in (1, 2, 3))}
</w:styles>'''


def ptext(el):
    return ''.join(t.text or '' for t in el.iter(qn('w:t')))


def mtext(el):
    return ''.join(t.text or '' for t in el.iter(M + 't'))


def set_text(paragraph, text):
    runs = paragraph.runs
    runs[0].text = text
    for r in runs[1:]:
        r.text = ''


def indent_chars(paragraph, chars, size_pt):
    """首行缩进 N 个字符（firstLineChars 随字号走，firstLine 作为不认字符单位时的后备）。"""
    paragraph.paragraph_format.first_line_indent = Pt(chars * size_pt)
    paragraph._p.get_or_add_pPr().get_or_add_ind().set(qn('w:firstLineChars'), str(chars * 100))


def size_runs(paragraph, size_pt, bold_font=None):
    for r in paragraph.runs:
        r.font.size = Pt(size_pt)
        if bold_font and r.font.bold:
            r._element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), bold_font)


def blank_line(size_pt):
    """空一行：空段落，行高随段落标记字号（size_pt）走。"""
    sz = int(size_pt * 2)
    return parse_xml(
        f'<w:p {nsdecls("w")}><w:pPr><w:spacing w:before="0" w:after="0" w:line="360" w:lineRule="auto"/>'
        f'<w:ind w:firstLine="0" w:firstLineChars="0"/><w:rPr><w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/>'
        '</w:rPr></w:pPr></w:p>')


def blanks_after(el, size_pt, n):
    for _ in range(n):
        el.addnext(blank_line(size_pt))


def add_styles(doc):
    root = doc.styles.element
    for st in parse_xml(STYLES).findall(qn('w:style')):
        old = root.find(f'{qn("w:style")}[@{qn("w:styleId")}="{st.get(qn("w:styleId"))}"]')
        if old is not None:
            root.remove(old)
        root.append(st)
    link = root.find(f'{qn("w:style")}[@{qn("w:styleId")}="Hyperlink"]')
    if link is not None:
        color = link.find(f'{qn("w:rPr")}/{qn("w:color")}')
        if color is not None:
            color.attrib.clear()
            color.set(qn('w:val'), '000000')


def front_pages(doc):
    """中英文摘要页：题目、标题、空行、正文与关键词的字号和缩进。"""
    paras = doc.paragraphs
    zh = next(i for i, p in enumerate(paras) if p.text.strip() == '摘要' and p.style.name.startswith('Heading'))
    en = next(i for i, p in enumerate(paras) if p.text.strip() == 'Abstract' and p.style.name.startswith('Heading'))
    zh_kw = next(i for i in range(zh, en) if paras[i].text.strip().startswith('关键词'))
    en_kw = next(i for i in range(en, len(paras)) if paras[i].text.strip().startswith('KEY WORDS'))
    en_title = textwrap.wrap(' '.join(META['english_title'].split()).upper(), 34)

    #   标题段     题目行            题目下空行  标签      标签下空行  段首缩进  关键词前空行
    for head, kw, title_lines, gap_title, label, gap_label, indent, gap_kw in (
            (zh, zh_kw, [META['title'].replace('\n', ' ')], 1, '摘　要', 1, 2, 1),
            (en, en_kw, en_title, 3, 'ABSTRACT', 2, 4, 2)):
        h = paras[head]
        t = h.insert_paragraph_before('', style='Front Title')
        for i, line in enumerate(title_lines):
            r = t.add_run(line)
            if i < len(title_lines) - 1:
                r.add_break()
        if h.paragraph_format.page_break_before:         # 英文摘要另起一页：分页移到题目上
            h.paragraph_format.page_break_before = False
            t.paragraph_format.page_break_before = True
        blanks_after(t._p, 16, gap_title)
        h.style = doc.styles['Front Title']
        set_text(h, label)
        blanks_after(h._p, 16, gap_label)
        body = [p for p in paras[head + 1:kw] if p.text.strip()]
        for p in body:
            size_runs(p, 14)
            indent_chars(p, indent, 14)
            p.paragraph_format.space_before = Pt(0)       # 只在规定处空行，段间不另加间距
            p.paragraph_format.space_after = Pt(0)
        k = paras[kw]
        size_runs(k, 14, bold_font='黑体')
        indent_chars(k, 0, 14)
        k.paragraph_format.space_before = Pt(0)
        blanks_after(body[-1]._p, 14, gap_kw)


def front_matter_no_header_footer(doc):
    """封面、摘要、目录三节都指向封面的「首页」空页眉页脚：无页码、无页眉横线。"""
    secs = [s._sectPr for s in doc.sections]
    fmt = [s.find(qn('w:pgNumType')) for s in secs[:4]]
    assert fmt[3] is not None and fmt[3].get(qn('w:fmt')) == 'decimal' and fmt[3].get(qn('w:start')) == '1', \
        '第 4 节应为正文第一章（阿拉伯数字从 1 起），分节结构与预期不符'
    cover = secs[0]
    blank = {kind: next(r.get(qn('r:id')) for r in cover.findall(qn(f'w:{kind}Reference'))
                        if r.get(qn('w:type')) == 'first') for kind in ('header', 'footer')}
    for s in secs[:3]:
        for kind in ('header', 'footer'):
            for r in s.findall(qn(f'w:{kind}Reference')):
                r.set(qn('r:id'), blank[kind])


def cover_and_toc(doc):
    """扉页空行与英文题目字号；目录标题与 TOC 域开关。"""
    paras = doc.paragraphs[:40]
    zh_first = META['title'].split('\n')[0]
    en_lines = [l.upper() for l in META['english_title'].split('\n')]
    i_zh = next(i for i, p in enumerate(paras) if p.text.strip() == zh_first)
    i_en = [i for i, p in enumerate(paras) if p.text.strip() in en_lines]
    i_info = next(i for i, p in enumerate(paras) if p.text.startswith('学　　校'))
    for i in i_en:
        size_runs(paras[i], 22)                           # 英文题目：二号
    for i in range(i_info, i_info + 8):                   # 学校等信息行：段后不再额外留白，给空行腾位置
        if paras[i].text.strip():
            paras[i].paragraph_format.space_after = Pt(0)
    for lo, hi, want in ((0, i_zh, 3), (i_en[-1] + 1, i_info, 8)):   # 首行下空 3 行；英文题目下空 8 行
        gap = paras[lo:hi]
        assert gap and all(not p.text.strip() for p in gap), '扉页空行结构与预期不符'
        for _ in range(want - len(gap)):
            gap[-1]._p.addnext(copy.deepcopy(gap[-1]._p))

    toc = next(p for p in doc.paragraphs if p.text.strip() in ('目　录', '目录', '目　　录'))
    set_text(toc, '目录')
    toc.paragraph_format.space_after = Pt(0)
    blanks_after(toc._p, 16, 2)                           # 「目录」下空两行
    for it in doc.element.body.iter(qn('w:instrText')):
        if it.text and it.text.strip().startswith('TOC ') and '\\f' not in it.text:
            it.text = it.text.replace('TOC ', 'TOC \\f ', 1)   # 收录附录标题的 TC 域
    return len(i_en)


def heading_gaps(doc):
    """章标题「第一章」改为「第 1 章」；章、节、小节编号与标题之间空一个字（半角空格换成全角空格）。

    thesis.md 的章标题保留「第一章」写法：post_process_docx.py 以此为锚点分节、插目录，
    且按约定不改该脚本，所以章号的阿拉伯数字写法在这里（分节完成之后）落地。
    """
    n = 0
    for p in doc.paragraphs:
        if not p.style.name.startswith('Heading'):
            continue
        cn = re.match(r'^第([一二三四五六七八九])章 ', p.text)
        if cn:
            t = p._p.find(f'.//{qn("w:t")}')
            assert t.text.startswith(cn.group(0)[:3]), f'章标题首个文本节点不含章号：{p.text}'
            t.text = f'第 {"一二三四五六七八九".index(cn.group(1)) + 1} 章' + t.text[3:]
        m = HEAD_NUM.match(p.text)
        if not m:
            continue
        pos, acc = m.end() - 1, 0
        for t in p._p.iter(qn('w:t')):
            size = len(t.text or '')
            if acc <= pos < acc + size:
                k = pos - acc
                t.text = t.text[:k] + '　' + t.text[k + 1:]
                n += 1
                break
            acc += size
    return n


def heading_fonts(doc):
    """标题字体只由样式决定：去掉标题样式里的主题字体属性，清掉标题 run 上的直接字体。

    post_process_docx.py 给每个标题 run 直接写了黑体，Word 生成目录时会把这层直接格式
    带进目录条目，目录就成了黑体（统一要求是五号宋体）。样式里的主题字体属性优先级高于
    显式字体，要一并去掉，否则清掉直接字体后标题会退回主题字体。
    """
    root = doc.styles.element
    for sid in ('Heading1', 'Heading2', 'Heading3'):
        rf = root.find(f'{qn("w:style")}[@{qn("w:styleId")}="{sid}"]/{qn("w:rPr")}/{qn("w:rFonts")}')
        if rf is not None:
            for a in ('asciiTheme', 'hAnsiTheme', 'eastAsiaTheme', 'cstheme'):
                rf.attrib.pop(qn(f'w:{a}'), None)
    n = 0
    for p in doc.paragraphs:
        if p.style.name in ('Heading 1', 'Heading 2', 'Heading 3'):
            for rpr in p._p.iter(qn('w:rPr')):
                rf = rpr.find(qn('w:rFonts'))
                if rf is not None:
                    rpr.remove(rf)
                    n += 1
    return n


def equations_numbered(doc):
    """带编号的独立公式改为三栏无框表格：空白 | 公式居中 | 点状前导符「……」+ 编号右对齐。

    公式仍是独立成段的显示公式（若与制表符同段，Word 会把它降为行内公式、分式缩小）。
    中栏宽度按公式实际宽度（EQ_WIDTH_PT）加左右留白设定、两侧栏等宽，公式落在版心正中，
    前导符从公式右端一直连到编号；未登记宽度的公式中栏取版心 80%。
    """
    n = 0
    for p in list(doc.element.body.iterchildren(qn('w:p'))):
        omp = p.find(f'.//{M}oMathPara')
        if omp is None:
            continue
        om = omp.find(f'{M}oMath')
        kids = list(om)
        num = mtext(kids[-1])
        if not re.fullmatch(r'\(\d+-\d+\)', num):
            continue
        om.remove(kids[-1])
        if kids[-2].tag == M + 'r' and not mtext(kids[-2]).strip():
            om.remove(kids[-2])                           # \qquad 留下的空白
        w = EQ_WIDTH_PT.get(num.strip('()'))
        mid = min(int((w + 2 * EQ_PAD_PT) * 20), TEXT_WIDTH * 4 // 5) if w else TEXT_WIDTH * 4 // 5
        side = (TEXT_WIDTH - mid) // 2
        mid = TEXT_WIDTH - 2 * side
        cell = '<w:tcPr><w:tcW w:w="{w}" w:type="dxa"/><w:vAlign w:val="center"/></w:tcPr>'
        no_ind = '<w:ind w:left="0" w:firstLine="0" w:firstLineChars="0"/>'
        tbl = parse_xml(
            f'<w:tbl {nsdecls("w")}><w:tblPr><w:tblW w:w="{TEXT_WIDTH}" w:type="dxa"/><w:jc w:val="center"/>'
            '<w:tblBorders><w:top w:val="nil"/><w:left w:val="nil"/><w:bottom w:val="nil"/>'
            '<w:right w:val="nil"/><w:insideH w:val="nil"/><w:insideV w:val="nil"/></w:tblBorders>'
            '<w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="0" w:type="dxa"/>'
            '<w:right w:w="0" w:type="dxa"/></w:tblCellMar><w:tblLook w:val="0000"/></w:tblPr>'
            f'<w:tblGrid><w:gridCol w:w="{side}"/><w:gridCol w:w="{mid}"/><w:gridCol w:w="{side}"/></w:tblGrid>'
            '<w:tr><w:trPr><w:cantSplit/></w:trPr>'
            f'<w:tc>{cell.format(w=side)}<w:p><w:pPr>{no_ind}</w:pPr></w:p></w:tc>'
            f'<w:tc>{cell.format(w=mid)}</w:tc>'
            f'<w:tc>{cell.format(w=side)}<w:p><w:pPr><w:tabs><w:tab w:val="right" w:leader="dot" w:pos="{side}"/>'
            f'</w:tabs>{no_ind}<w:jc w:val="left"/></w:pPr><w:r><w:tab/></w:r><w:r><w:rPr>'
            f'<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman"/></w:rPr><w:t>{num}</w:t></w:r></w:p>'
            '</w:tc></w:tr></w:tbl>')
        p.addprevious(tbl)
        tbl.find(qn('w:tr')).findall(qn('w:tc'))[1].append(p)   # 公式段落移入中间栏
        ppr = p.get_or_add_pPr()
        ind = ppr.get_or_add_ind()
        for k, v in (('w:left', '0'), ('w:firstLine', '0'), ('w:firstLineChars', '0')):
            ind.set(qn(k), v)
        ppr.get_or_add_jc().set(qn('w:val'), 'center')
        n += 1
    return n


def source_notes(doc):
    """数据来源注：小五号宋体居左，留在图题（英文图题）左下方；与图题、表格同页。"""
    n = 0
    for el in doc.element.body.iterchildren(qn('w:p')):
        if not ptext(el).strip().startswith(SRC_PREFIX):
            continue
        for r in el.iter(qn('w:r')):
            rpr = r.get_or_add_rPr()
            rpr.get_or_add_sz().set(qn('w:val'), '18')
            rpr.get_or_add_rFonts().set(qn('w:eastAsia'), '宋体')
        ppr = el.get_or_add_pPr()
        ppr.get_or_add_jc().set(qn('w:val'), 'left')
        ind = ppr.get_or_add_ind()
        ind.set(qn('w:firstLine'), '0')
        ind.set(qn('w:firstLineChars'), '0')
        prev = el.getprevious()
        if prev is not None and prev.tag == qn('w:p') and re.match(r'^Fig\.\d+(?:-\d+)?\s', ptext(prev)):
            cap = Paragraph(prev, None).paragraph_format
            cap.keep_with_next = True
            cap.space_after = Pt(0)                       # 题注段后 6 磅挪到来源注之后
            note = Paragraph(el, None).paragraph_format
            note.space_before = Pt(0)
            note.space_after = Pt(6)
        elif prev is not None and prev.tag == qn('w:tbl'):
            for q in prev.findall(qn('w:tr'))[-1].iter(qn('w:p')):
                q.get_or_add_pPr().get_or_add_keepNext()
        n += 1
    return n


def tables_keep_together(doc):
    """数据表：内容五号、单倍行距，各行与下一行同页——整表不跨页（评阅稿要求第 5 条）。

    小四、1.5 倍行距下有三张表各多出一两行而跨页，缩到五号单倍行距后都能放进一页。
    另：首列全是两三个字的短标签（如「参数」「变量」）时给首列一个最小宽度，
    免得 Word 自动调整列宽时把它挤成一字一行、表格平白拉长。公式排版用的无框表格不动。
    """
    n = 0
    for tbl in doc.element.body.iterchildren(qn('w:tbl')):
        if tbl.find(f'.//{M}oMathPara') is not None:
            continue
        rows = tbl.findall(qn('w:tr'))
        for q in tbl.iter(qn('w:p')):
            ppr = q.get_or_add_pPr()
            spacing = ppr.get_or_add_spacing()
            spacing.set(qn('w:line'), '240')
            spacing.set(qn('w:lineRule'), 'auto')
            for r in q.iter(qn('w:r')):
                rpr = r.get_or_add_rPr()
                rpr.get_or_add_sz().set(qn('w:val'), '21')
        firsts = [tr.find(qn('w:tc')) for tr in rows]
        labels = [ptext(tc).strip() for tc in firsts if tc is not None]
        if len(rows) > 2 and labels and max(len(t) for t in labels) <= 4 and len(rows[0].findall(qn('w:tc'))) >= 3:
            # 五号字宽 210 twips × 字数 + 单元格左右边距 2 × 108 + 余量
            width = str(max(len(t) for t in labels) * 210 + 2 * 108 + 150)
            for tc in firsts:
                tcw = tc.get_or_add_tcPr().get_or_add_tcW()
                tcw.set(qn('w:type'), 'dxa')
                tcw.set(qn('w:w'), width)
        for tr in rows[:-1]:
            for q in tr.iter(qn('w:p')):
                q.get_or_add_pPr().get_or_add_keepNext()
        n += 1
    return n


def references(doc):
    """参考文献每条末尾不加标点（GB/T 7714 CSL 输出的句点去掉，CSL 本身不改）。"""
    n = 0
    for p in doc.paragraphs:
        if p.style.name != 'Bibliography':
            continue
        ts = [t for t in p._p.iter(qn('w:t')) if t.text and t.text.strip()]
        if ts and ts[-1].text.rstrip().endswith('.'):
            ts[-1].text = ts[-1].text.rstrip()[:-1]
            n += 1
    return n


def appendix(doc):
    """附录编号与标题各占一行（四号黑体居中），以 TC 域进目录；附录内容五号宋体。

    附录内的小节标题改用不带大纲级别的样式（外观同标题），不进目录——统一要求的目录条款
    只把「附录」列为一项，附录内的 1.1、1.2 进了目录会被误看成第 1 章重来。
    """
    paras = doc.paragraphs
    i = next(k for k, p in enumerate(paras)
             if p.style.name.startswith('Heading') and p.text.startswith('附录 '))
    h = paras[i]
    num, title = re.match(r'^(附录 \d+) (.+)$', h.text).groups()
    for r in list(h._p.iter(qn('w:r'))):
        r.getparent().remove(r)
    h.style = doc.styles['Appendix Title']
    h.add_run(num).add_break()
    h.add_run(title)
    for x in ('<w:r {ns}><w:fldChar w:fldCharType="begin"/></w:r>',
              '<w:r {ns}><w:instrText xml:space="preserve"> TC "{num}　{title}" \\l 1 </w:instrText></w:r>',
              '<w:r {ns}><w:fldChar w:fldCharType="end"/></w:r>'):
        h._p.append(parse_xml(x.format(ns=nsdecls('w'), num=num, title=title)))

    for p in paras[i + 1:]:
        name = p.style.name
        if name in ('Heading 2', 'Heading 3'):
            p.style = doc.styles[f'Appendix {name}']
            continue
        size_runs(p, 10.5)
        ind = p._p.pPr.ind if p._p.pPr is not None else None
        if name in ('Body Text', 'First Paragraph') and not (
                ind is not None and ind.get(qn('w:firstLine')) == '0'):
            indent_chars(p, 2, 10.5)                      # 段首空二格（按五号字宽）
    after = False
    for el in doc.element.body.iterchildren():
        if el is h._p:
            after = True
        elif after and el.tag == qn('w:tbl'):
            for r in el.iter(qn('w:r')):
                r.get_or_add_rPr().get_or_add_sz().set(qn('w:val'), '21')
    return f'{num} {title}'


def header_tabs(doc):
    """页眉右侧题目的右对齐制表位落在版心右缘，与页眉横线右端对齐。"""
    n = 0
    for rel in doc.part.rels.values():
        if rel.reltype.endswith('/header'):
            for tab in rel.target_part.element.iter(qn('w:tab')):
                if tab.get(qn('w:val')) == 'right' and tab.get(qn('w:pos')) != str(TEXT_WIDTH):
                    tab.set(qn('w:pos'), str(TEXT_WIDTH))
                    n += 1
    return n


def main():
    path = Path(sys.argv[1] if len(sys.argv) > 1 else 'docs/thesis.docx')
    doc = Document(str(path))
    add_styles(doc)
    front_pages(doc)
    front_matter_no_header_footer(doc)
    n_cover = cover_and_toc(doc)
    n_gap = heading_gaps(doc)
    n_font = heading_fonts(doc)
    n_eq = equations_numbered(doc)
    n_src = source_notes(doc)
    n_tbl = tables_keep_together(doc)
    n_ref = references(doc)
    app = appendix(doc)
    n_hdr = header_tabs(doc)
    doc.save(str(path))
    print(f'版式调整：摘要页题目与空行、前置部分去页码页眉；封面英文题目 {n_cover} 行；标题编号空一字 {n_gap} 处；'
          f'标题去直接字体 {n_font} 处；'
          f'公式编号 {n_eq} 个；数据来源注 {n_src} 条；整表不跨页 {n_tbl} 张；参考文献去末尾标点 {n_ref} 条；'
          f'附录标题「{app}」；页眉制表位 {n_hdr} 处')


if __name__ == '__main__':
    main()
