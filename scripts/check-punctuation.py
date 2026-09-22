#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""标点符号规范检查（GB/T 15834-2011）。

用法：
    python3 scripts/check-punctuation.py [文件...]   # 默认 docs/thesis.docx

**以 docx 为准**：提交稿是 Word，pandoc 的 smart 扩展会把 md 里的 "..." 、
... 、--- 自动转成弯引号、省略号、破折号，所以 md 的检查结果不等于最终稿。
传 .docx 时按 Word 正文（含表格、脚注）逐段检查；传 .md 时按源文件检查。

会屏蔽不适用中文标点规则的区域：LaTeX 公式、HTML 批注、URL、引用键
[@key]、markdown 图片与链接路径、行内代码。英文段落（如 Abstract）按
英文规则放行半角标点。

退出码：0 = 无 error 级问题；1 = 有。
"""

import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
CJK = r'一-鿿぀-ヿ'

# ── 屏蔽区域：用等长空白替换，保持偏移不变 ──────────────────────────────
MASKS = [
    (r'\A---\n.*?\n---\n', 'YAML 头'),
    (r'^\s*\|[\s|:-]+\|\s*$', 'markdown 表格分隔行'),
    (r'^\s*-{3,}\s*$', '分隔线'),
    (r'<!--.*?-->', 'HTML 批注'),
    (r'\$\$.*?\$\$', '块级公式'),
    (r'(?<!\$)\$[^$\n]+\$(?!\$)', '行内公式'),
    (r'`[^`\n]+`', '行内代码'),
    (r'!?\[[^\]\n]*\]\([^)\n]*\)', 'markdown 链接/图片'),
    (r'\[@[\w:-]+(?:\s*;\s*@[\w:-]+)*\]', '引用键'),
    (r'https?://\S+', 'URL'),
    (r'\{[^{}\n]*\}', '数学集合记号'),
    (r'^\s*:\s*\{[^}]*\}\s*$', 'pandoc 属性行'),
]


MASK_CH = '\x00'


def mask(text):
    out = list(text)
    for pat, _ in MASKS:
        for m in re.finditer(pat, text, re.S | re.M):
            for i in range(m.start(), m.end()):
                if out[i] != '\n':
                    out[i] = MASK_CH
    return ''.join(out)


W_NS = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def docx_paragraphs(path):
    """按段落抽取 Word 正文文字（含表格、脚注），跳过公式 OMML 与域代码。"""
    out = []
    with zipfile.ZipFile(path) as z:
        parts = [n for n in ('word/document.xml', 'word/footnotes.xml',
                             'word/endnotes.xml') if n in z.namelist()]
        for name in parts:
            root = ET.fromstring(z.read(name))
            for para in root.iter(f'{W_NS}p'):
                buf = []
                for node in para.iter():
                    tag = node.tag
                    if tag == f'{W_NS}t' and node.text:
                        # 跳过位于 OMML 公式内的文字
                        buf.append(node.text)
                    elif tag == f'{W_NS}tab':
                        buf.append('\t')
                txt = ''.join(buf)
                if txt.strip():
                    out.append(txt)
    return out


def docx_text_no_math(path):
    """同上，但剔除 OMML 数学域内的文字节点。"""
    keep = []
    with zipfile.ZipFile(path) as z:
        for name in ('word/document.xml', 'word/footnotes.xml',
                     'word/endnotes.xml'):
            if name not in z.namelist():
                continue
            xml = z.read(name).decode('utf-8')
            # 整块删掉 OMML 公式（m:oMath / m:oMathPara）
            xml = re.sub(r'<m:oMathPara[\s\S]*?</m:oMathPara>',
                         '<w:p><w:r><w:t>Ω</w:t></w:r></w:p>', xml)
            xml = re.sub(r'<m:oMath[\s\S]*?</m:oMath>',
                         '<w:r><w:t>Ω</w:t></w:r>', xml)
            root = ET.fromstring(xml)
            for para in root.iter(f'{W_NS}p'):
                buf = [n.text for n in para.iter(f'{W_NS}t') if n.text]
                txt = ''.join(buf)
                if txt.strip():
                    keep.append(txt)
    return keep


REF_START = re.compile(r'^\s*参\s*考\s*文\s*献\s*$')
REF_END = re.compile(r'^\s*(致\s*谢|附\s*录\s*[A-Z]?)')
BODY_START = re.compile(r'^\s*摘\s*要\s*$')


def zone_of(lines):
    """给每段打区域标签：front（封面声明）/ body / refs / back。"""
    zone, out = 'front', []
    for t in lines:
        if zone == 'front' and BODY_START.match(t):
            zone = 'body'
        elif zone == 'body' and REF_START.match(t):
            zone = 'refs'
        elif zone == 'refs' and REF_END.match(t):
            zone = 'back'
        out.append(zone)
    return out


def is_english_line(line):
    """英文为主的行（Abstract 等）按英文标点规则放行。"""
    cjk = len(re.findall(f'[{CJK}]', line))
    latin = len(re.findall(r'[A-Za-z]', line))
    return latin > 20 and cjk <= 2


# ── 规则 ────────────────────────────────────────────────────────────────
def rules(line, masked):
    """返回 [(级别, 列, 规则名, 说明, 摘录)]。"""
    hits = []

    def add(level, col, name, desc):
        lo, hi = max(0, col - 18), min(len(line), col + 18)
        hits.append((level, col, name, desc, line[lo:hi].strip()))

    if is_english_line(line):
        # 英文段落只查中文标点误入
        for m in re.finditer(r'[，。；：？！、（）《》]', masked):
            add('error', m.start(), '英文段落混入全角标点',
                f'英文语境应使用半角 `{m.group()}` 的对应符号')
        return hits

    # A. 中文语境里的半角标点
    for m in re.finditer(f'(?<=[{CJK}])\\s*([,;?!])(?!\\S*[A-Za-z0-9])', masked):
        add('error', m.start(1), '半角标点',
            f'中文语境应用全角：`{m.group(1)}` → `{{",":"，",";":"；","?":"？","!":"！"}}[m.group(1)]`'
            .replace('{",":"，",";":"；","?":"？","!":"！"}[m.group(1)]',
                     {',': '，', ';': '；', '?': '？', '!': '！'}[m.group(1)]))

    # 半角冒号：中文后紧跟冒号，且冒号后不是数字/时间/比例
    for m in re.finditer(f'(?<=[{CJK}]):(?!\\d)', masked):
        add('error', m.start(), '半角冒号', '中文语境应用全角 `：`')

    # B. 半角括号包裹中文
    for m in re.finditer(f'\\([^()\\n]*[{CJK}][^()\\n]*\\)', masked):
        add('error', m.start(), '半角括号含中文', '括注中文应用全角 `（）`')

    # C. 直引号
    for m in re.finditer(r'"', masked):
        add('error', m.start(), '直引号', '中文应用弯引号 `“ ”`')
    for m in re.finditer(f"(?<=[{CJK}])'|'(?=[{CJK}])", masked):
        add('error', m.start(), '直单引号', '中文应用弯引号 `‘ ’`')

    # D. 中文句末半角句号
    for m in re.finditer(f'(?<=[{CJK}])\\.(?=\\s*$|\\s)', masked):
        add('error', m.start(), '半角句号', '中文句末应用 `。`')

    # E. 省略号
    for m in re.finditer(r'\.\.\.+|。。。+', masked):
        add('error', m.start(), '省略号形式', '应用六点省略号 `……`')
    for m in re.finditer(r'(?<!…)…(?!…)', masked):
        add('warn', m.start(), '单三点省略号', '规范省略号为两个 `…`（即 `……`）')

    # F. 重复标点
    for m in re.finditer(r'([，。；：？！、])\1+', masked):
        add('error', m.start(), '标点重复', f'连续出现 `{m.group(1)}`')
    for m in re.finditer(r'[，。；：、][，。；：、]', masked):
        if m.group()[0] != m.group()[1]:
            add('warn', m.start(), '标点连用', f'相邻标点 `{m.group()}`')

    # G. 全角标点后多余空格
    for m in re.finditer(r'[，。；：？！、）》][ \t]+(?=[^\s*|\x00])', masked):
        add('error', m.start(), '全角标点后空格', '全角标点自带间距，其后不应留空格')

    # H. 破折号形式
    for m in re.finditer(r'(?<!—)—{3,}', masked):
        add('warn', m.start(), '破折号过长', '破折号为两个一字线 `——`')
    for m in re.finditer(r'--+', masked):
        add('error', m.start(), 'ASCII 连字符充当破折号', '应用 `——`')

    # I. 括号/引号配对
    for a, b, nm in [('（', '）', '全角括号'), ('《', '》', '书名号'),
                     ('“', '”', '弯双引号'), ('【', '】', '方头括号')]:
        if masked.count(a) != masked.count(b):
            add('warn', 0, f'{nm}不配对',
                f'本行 `{a}`×{masked.count(a)} 对 `{b}`×{masked.count(b)}')
    return hits


def scan(path):
    if path.suffix.lower() == '.docx':
        text = '\n'.join(docx_text_no_math(path))
    else:
        text = path.read_text(encoding='utf-8')
    masked_all = mask(text)
    lines = text.split('\n')
    zones = zone_of(lines)
    findings = []
    for ln, (line, mline, zone) in enumerate(
            zip(lines, masked_all.split('\n'), zones), 1):
        if not mline.strip():
            continue
        # 参考文献按 GB/T 7714-2015，正文用半角 . , : 是规范要求，跳过
        # 封面与声明页是学校模板的表单排版，不适用正文标点规则
        if zone in ('front', 'refs'):
            continue
        for level, col, name, desc, excerpt in rules(line, mline):
            if 'Ω' in excerpt and name in ('标点重复', '标点连用', '全角标点后空格'):
                continue  # 公式占位导致的相邻标点，非真实问题
            findings.append((ln, col + 1, level, name, desc, excerpt))

    # 破折号密度（风格观察，不计入错误）
    body = re.sub(r'[^一-鿿]', '', mask(text))
    dashes = len(re.findall(r'——', masked_all))
    density = dashes / max(1, len(body)) * 1000
    return findings, dashes, len(body), density


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    paths = [Path(a) for a in args] or [ROOT / 'docs' / 'thesis.docx']
    total_err = 0
    for p in paths:
        findings, dashes, chars, density = scan(p)
        errs = [f for f in findings if f[2] == 'error']
        warns = [f for f in findings if f[2] == 'warn']
        total_err += len(errs)

        print(f'\n{"=" * 68}\n{p}\n{"=" * 68}')
        print(f'汉字 {chars}　error {len(errs)}　warn {len(warns)}')
        print(f'破折号 —— {dashes} 处，密度 {density:.2f} / 千汉字')

        by_rule = {}
        for f in findings:
            by_rule.setdefault((f[2], f[3]), []).append(f)
        print(f'\n{"级别":<6}{"规则":<22}{"数量":>5}')
        print('-' * 40)
        for (level, name), group in sorted(
                by_rule.items(), key=lambda x: (x[0][0] != 'error', -len(x[1]))):
            print(f'{level:<8}{name:<22}{len(group):>5}')

        for (level, name), group in sorted(
                by_rule.items(), key=lambda x: (x[0][0] != 'error', -len(x[1]))):
            print(f'\n── [{level}] {name}（{len(group)} 处）'
                  f'　{group[0][4]}')
            for ln, col, _, _, _, ex in group[:6]:
                print(f'   {p.name}:{ln}:{col}  …{ex}…')
            if len(group) > 6:
                print(f'   … 另有 {len(group) - 6} 处')
    return 1 if total_err else 0


if __name__ == '__main__':
    sys.exit(main())
