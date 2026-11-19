#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""由正式版 docx 生成评阅稿（盲审）版本。

依据《论文评阅稿的要求》：
  第 2 条：首页删除作者、导师、班级、学号，保留专业名称与论文题目；
           删除授权书-原创性声明页；删除致谢页（本文无致谢，无需处理）
  第 9 条：除图表外均为黑色字体——超链接样式（参考文献中的 DOI）改为黑色
另外清除文档属性里的作者信息，避免经 PDF 元数据泄露身份。

产物需再用 Word 更新目录并导出 PDF（Word 打开时的「更新域」提示已去掉）。

用法：
    python3 scripts/make-blind-copy.py docs/thesis.docx 输出.docx
"""

import re
import sys
import zipfile

PERSONAL = ('作　　者', '导　　师', '学　　号', '班　　级')
W_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'


def para_text(xml):
    return ''.join(re.findall(r'<w:t[^>]*>([^<]*)</w:t>', xml))


def strip_front_matter(doc):
    """删除封面个人信息行，以及封面与摘要之间的声明页、授权书页。"""
    body_start = doc.index('<w:body>') + len('<w:body>')
    paras = list(re.finditer(r'<w:p[ >].*?</w:p>|<w:p/>', doc[body_start:], re.S))
    spans, removed = [], []
    for m in paras:
        t = para_text(m.group(0)).strip()
        if t.startswith(PERSONAL):
            spans.append((m.start(), m.end()))
            removed.append(t.split('：')[0].replace('　', ''))
        if t == '摘要':
            break
    # 声明页：封面之后第一个分页符起，到封面节的分节符（含 sectPr 的段落）之前
    brk = next(m for m in paras if 'w:type="page"' in m.group(0))
    sect = next(m for m in paras if m.start() > brk.start() and '<w:sectPr' in m.group(0))
    block = doc[body_start + brk.start():body_start + sect.start()]
    assert '原创性声明' in para_text(block) and '使用授权书' in para_text(block), '声明页定位失败'
    spans.append((brk.start(), sect.start()))
    for a, b in sorted(spans, reverse=True):
        doc = doc[:body_start + a] + doc[body_start + b:]
    assert '致谢' not in para_text(doc).replace('　', ''), '正文出现致谢，需一并删除'
    return doc, removed


def main():
    src, dst = sys.argv[1], sys.argv[2]
    zin = zipfile.ZipFile(src)
    zout = zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED)
    for item in zin.infolist():
        data = zin.read(item.filename)
        if item.filename == 'word/document.xml':
            doc, removed = strip_front_matter(data.decode('utf-8'))
            data = doc.encode('utf-8')
        elif item.filename == 'word/styles.xml':
            sty = data.decode('utf-8')
            sty = re.sub(r'(<w:style [^>]*w:styleId="Hyperlink".*?)<w:color [^>]*/>',
                         r'\1<w:color w:val="000000"/>', sty, count=1, flags=re.S)
            data = sty.encode('utf-8')
        elif item.filename == 'word/settings.xml':
            data = re.sub(r'<w:updateFields[^>]*/>', '', data.decode('utf-8')).encode('utf-8')
        elif item.filename == 'docProps/core.xml':
            core = data.decode('utf-8')
            for tag in ('dc:creator', 'cp:lastModifiedBy'):
                core = re.sub(rf'<{tag}>[^<]*</{tag}>', f'<{tag}></{tag}>', core)
            data = core.encode('utf-8')
        zout.writestr(item, data)
    zout.close()
    print(f'评阅稿已生成：{dst}')
    print(f'   封面删除：{"、".join(removed)}；删除原创性声明页、使用授权书页；'
          f'DOI 超链接改黑色；文档作者属性已清空')


if __name__ == '__main__':
    main()
