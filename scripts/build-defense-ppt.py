# -*- coding: utf-8 -*-
"""
scripts/build-defense-ppt.py — 生成 MBA 预答辩 PPT（20 页正文 + 4 页附录）

规格来源：docs/答辩/PPT制作-agent-prompt.md（逐页定稿）
官方硬性要求：文件与陈述全程不得出现导师姓名，个人陈述 10-15 分钟。

图料：docs/figures/*.png 为论文原图，先复制到 docs/答辩/figs/ 再裁白边，原图不动。

用法：python3 scripts/build-defense-ppt.py
"""

import shutil
import sys
import unicodedata
from pathlib import Path

SKILL = Path('/tmp/thsppt/ths-ppt')
sys.path.insert(0, str(SKILL / 'scripts'))

from pptx.util import Emu, Pt                                          # noqa: E402
from pptx.enum.text import PP_ALIGN                                    # noqa: E402
from pptx_lib import (                                                 # noqa: E402
    Deck, card_grid, flow_row, styled_table, numbered_blocks,
    insert_fitted, get_ph, get_by_name, remove_shape, set_run_font,
    set_anchor_middle, _add_round_rect, _trim_whitespace,
    RED, RED2, GRAY, INK, LIGHT, WHITE,
)

ROOT = Path(__file__).resolve().parent.parent
TPL = SKILL / 'assets' / '交大论文模板_通用版.pptx'
SRC = ROOT / 'docs' / 'figures'
WORK = ROOT / 'docs' / '答辩' / 'figs'
OUT = ROOT / 'docs' / '答辩' / '中期答辩PPT-陈一.pptx'

TITLE = '运筹优化算法在药企\nSFE 辖区分配中的应用研究'

W = 12192000          # 幅面宽
LM, RM = 500000, 11692000   # 左右边距
BODY_TOP = 1400000    # 标题下方内容区起点


# ============================================================
# 图料准备：复制到工作目录后裁白边，绝不改动 docs/figures 原图
# ============================================================

def prep_figs(names):
    WORK.mkdir(parents=True, exist_ok=True)
    out = {}
    for n in names:
        src = SRC / f'{n}.png'
        if not src.exists():
            print(f'  ⚠️  缺图 {src.name}，该页将留空位')
            out[n] = None
            continue
        dst = WORK / f'{n}.png'
        shutil.copy2(src, dst)
        _trim_whitespace(str(dst))
        out[n] = str(dst)
    return out


# ============================================================
# 自定义版式 helper
# ============================================================

def text_width(s):
    """文本视觉宽度：全角计 1，半角计 0.55。"""
    return sum(1.0 if unicodedata.east_asian_width(c) in 'WF' else 0.55 for c in s)


def title_of(slide, idx, text):
    """设标题并按视觉宽度自适应字号，保证单行不溢出。

    标题占位符 7.74in 宽、0.65in 高，只容得下一行；
    去掉左右边距后可用 ≈542pt，故 26pt 最多 20 个字宽，22pt 最多 24 个。
    """
    ph = get_ph(slide, idx)
    ph.text_frame.paragraphs[0].text = text
    tw = text_width(text)
    set_run_font(ph, size_pt=26 if tw <= 20 else (22 if tw <= 24 else 19))
    return ph


def blank_chart(d, title):
    """取"图表"页型并清空其自带形状，返回干净画布。"""
    s = d._dup('图表')
    title_of(s, 3, title)
    for nm in ('Picture 8', '矩形 5', '矩形 7', '表格 7'):
        sh = get_by_name(s, nm)
        if sh is not None:
            remove_shape(sh)
    return s


def blank_content(d, title):
    """取"内容"页型并清空正文框，返回干净画布。"""
    s = d._dup('内容')
    title_of(s, 1, title)
    box = get_by_name(s, 'TextBox 5')
    if box is not None:
        remove_shape(box)
    return s


def rich_text(slide, l, t, w, h, blocks, label_pt=14, body_pt=14,
              align=PP_ALIGN.LEFT, middle=True, gap_pt=9):
    """多段文本框。blocks 每项为 (标签, 正文) 或 纯字符串。"""
    tb = slide.shapes.add_textbox(Emu(l), Emu(t), Emu(w), Emu(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Emu(0)
    first = True

    def _para():
        nonlocal first
        if first:
            first = False
            return tf.paragraphs[0]
        return tf.add_paragraph()

    for blk in blocks:
        label, body = blk if isinstance(blk, (tuple, list)) else (None, blk)
        if label:
            p = _para()
            p.alignment = align
            if not first:
                p.space_before = Pt(gap_pt)
            r = p.add_run()
            r.text = label
            r.font.size = Pt(label_pt)
            r.font.bold = True
            r.font.color.rgb = RED
            r.font.name = '微软雅黑'
        if body:
            p = _para()
            p.alignment = align
            if label is None:
                p.space_before = Pt(gap_pt)
            r = p.add_run()
            r.text = body
            r.font.size = Pt(body_pt)
            r.font.color.rgb = INK
            r.font.name = '微软雅黑'
    if middle:
        set_anchor_middle(tb)
    return tb


def note_panel(slide, l, t, w, h, blocks, **kw):
    """右栏解读卡：浅色圆角底 + 多段文字。"""
    _add_round_rect(slide, l, t, w, h, fill=LIGHT, line=None)
    pad = 300000
    return rich_text(slide, l + pad, t + pad // 2, w - 2 * pad, h - pad, blocks, **kw)


def banner(slide, l, t, w, h, text, fill=RED, color=WHITE, size_pt=15):
    """通栏断言条。"""
    box = _add_round_rect(slide, l, t, w, h, fill=fill, line=None)
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Emu(200000)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = text
    r.font.size = Pt(size_pt)
    r.font.bold = True
    r.font.color.rgb = color
    r.font.name = '微软雅黑'
    set_anchor_middle(box)
    return box


def enforce_cjk_font(pptx_path, font='微软雅黑'):
    """把主题的东亚字体钉死为 font。

    python-pptx 的 font.name 只写 <a:latin>，中文字符实际由 <a:ea> 决定；
    本模板主题的 ea 为空、Hans 脚本回退到宋体，不修正的话在 Windows 上
    全部中文会渲染成宋体。
    """
    import re
    import zipfile
    tmp = str(pptx_path) + '.tmp'
    zin = zipfile.ZipFile(pptx_path)
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as zout:
        for it in zin.infolist():
            d = zin.read(it.filename)
            if re.match(r'ppt/theme/theme\d+\.xml$', it.filename):
                t = d.decode('utf8')
                t = t.replace('<a:ea typeface=""/>', f'<a:ea typeface="{font}"/>')
                t = re.sub(r'(<a:font script="Hans" typeface=")[^"]*(")',
                           rf'\g<1>{font}\g<2>', t)
                d = t.encode('utf8')
            zout.writestr(it, d)
    zin.close()
    shutil.move(tmp, pptx_path)


def caption(slide, l, t, w, text, size_pt=12):
    """图注（灰色小字，居中）。"""
    tb = slide.shapes.add_textbox(Emu(l), Emu(t), Emu(w), Emu(420000))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = text
    r.font.size = Pt(size_pt)
    r.font.color.rgb = GRAY
    r.font.name = '微软雅黑'
    return tb


# ---------- 复合页 ----------

def chart_note_page(d, title, img, blocks,
                    img_box=(520000, 1400000, 6950000, 4650000),
                    note_box=(7720000, 1550000, 3970000, 4350000), **kw):
    """图 + 右栏解读。"""
    s = blank_chart(d, title)
    if img:
        insert_fitted(s, img, *img_box, align='center', valign='middle')
    note_panel(s, *note_box, blocks, **kw)
    return s


def two_image_page(d, title, img1, cap1, img2, cap2, bottom):
    """双图并排 + 图注 + 底部断言条。

    两图顶对齐（valign='top'）：论文原图高宽比不一，垂直居中会让两图错位。
    图注只写补充信息，不重复图片自带的图题。
    """
    s = blank_chart(d, title)
    iw, ih, iy = 5150000, 3300000, 1420000
    x1, x2 = 560000, 6100000
    if img1:
        insert_fitted(s, img1, x1, iy, iw, ih, align='center', valign='top')
    if img2:
        insert_fitted(s, img2, x2, iy, iw, ih, align='center', valign='top')
    caption(s, x1, iy + ih + 60000, iw, cap1)
    caption(s, x2, iy + ih + 60000, iw, cap2)
    banner(s, 560000, 5560000, 10690000, 700000, bottom)
    return s


def table_note_page(d, title, rows, note, col_widths=None, font_pt=14):
    """整页表格 + 表下断言条。"""
    s = blank_chart(d, title)
    th = min(3550000, 620000 * len(rows))
    styled_table(s, rows, 700000, 1450000, 10790000, th,
                 col_widths=col_widths, font_pt=font_pt, header_pt=font_pt)
    banner(s, 700000, 5420000, 10790000, 780000, note)
    return s


def highlight_row(tbl, ridx, fill=RED2, color=WHITE):
    """把表格某一行整行改成强调色。"""
    for c in range(len(tbl.columns)):
        cell = tbl.cell(ridx, c)
        cell.fill.solid()
        cell.fill.fore_color.rgb = fill
        for r in cell.text_frame.paragraphs[0].runs:
            r.font.color.rgb = color
            r.font.bold = True


# ============================================================
# 组装
# ============================================================

def main():
    figs = prep_figs([
        'fig1-1', 'fig1-2', 'fig3-1', 'fig3-2', 'fig3-5', 'fig3-6',
        'fig3-7', 'fig3-8', 'fig3-9', 'fig3-10',
        'fig4-1', 'fig4-2', 'fig4-3', 'fig4-4',
        'fig5-1', 'fig5-2', 'fig5-3', 'fig5-4', 'fig6-1',
    ])
    model_p = WORK / '模型P.png'
    figs['模型P'] = str(model_p) if model_p.exists() else None

    d = Deck(str(TPL))

    # ---------- 1 封面（不得出现导师姓名）----------
    d.add_cover(TITLE, subtitle='MBA 学位论文预答辩',
                presenter_date='汇报人：陈一          学号：124120935584')

    # ---------- 2 目录 ----------
    d.add_toc(['行业变局与研究动机', '调研与需求锚定', '模型与两阶段算法',
               '实证分析', '创新点与落地', '结论与展望'])

    # ---------- 3 行业变局 ----------
    chart_note_page(
        d, '行业变局：从增量扩张转入存量博弈', figs['fig1-1'],
        [('市场规模', '1.27 → 1.55 万亿（2023 峰值）→ 1.53 万亿'),
         ('增速轨迹', '11% → 1% → 9% → −1% → 持平'),
         ('未来五年', 'IQVIA 预测 CAGR 1.3%，过去十年为 7-12%'),
         ('政策三重压力', '集采常态化 · 医保谈判机制化 · 反腐深水化')])

    # ---------- 4 SFE 与辖区分配的价值杠杆 ----------
    s = blank_content(d, '辖区分配：SFE 体系中被低估的价值杠杆')
    mods = flow_row(s, ['队伍规模设计', '辖区划分', '招聘培训',
                        '薪酬激励', '目标设定', '绩效管理'],
                    y=1430000, x0=LM, x1=RM, h=800000, size_pt=12)
    mods[1].fill.solid()                      # 高亮"辖区划分"
    mods[1].fill.fore_color.rgb = RED
    for r in mods[1].text_frame.paragraphs[0].runs:
        r.font.color.rgb = WHITE
        r.font.bold = True
    card_grid(s, [
        ('SFE 整体投资回报', '销售业绩提升 2-8%，ROI 可达 500%\n（ZS Associates, 2016）'),
        ('仅辖区分配一项', '销售额 +2~7%，差旅时间 −13.7%\n（Zoltners & Lorimer, 2000）'),
        ('辖区设计四原则', '均衡 Balance · 紧凑 Compactness\n连续 Contiguity · 完整 Integrity'),
    ], cols=3, x0=LM, y0=2550000, x1=RM, y1=5850000)

    # ---------- 5 现行做法与痛点 ----------
    s = blank_content(d, '现行做法：4-8 周的 Excel 博弈，且不可复现')
    flow_row(s, ['中央 SFE 搭初始框架', '大区经理博弈',
                 '地区经理博弈', '方案定稿（4-8 周）'],
             y=1430000, x0=LM, x1=RM, h=760000, size_pt=13)
    card_grid(s, [
        ('手工博弈不可复现', '强势经理多拿资源、弱势经理被动接受，过程无法审计'),
        ('震荡成本高昂', '每次调整后受影响区域 3-6 个月业绩平均下降 8-15%'),
        ('外部方案水土不服', '咨询静态报告组织一动即失效；SaaS 年费数十万美元仍需大量定制'),
        ('一线负荷持续加重', '人均承载 446 → 726 万元，六年增加 60% 以上'),
    ], cols=2, x0=LM, y0=2480000, x1=RM, y1=6250000)

    # ---------- 6 学术与工具的双重空白 ----------
    s = blank_content(d, '六篇代表性文献：无一同时覆盖历史延续与单元拆分')
    tbl = styled_table(s, [
        ['文献', '方法', '历史延续', '单元拆分', '场景'],
        ['Hess & Samuels (1971)', '线性规划', '否', '否', '通用销售'],
        ['Zoltners & Sinha (1983)', '整数规划', '否', '否', '通用销售'],
        ['Skiera & Jordan (1996)', '模拟退火', '否', '否', '通用销售'],
        ['Kalcsics et al. (2005)', '综述框架', '部分', '否', '通用框架'],
        ['罗军等 (2022)', '两阶段优化', '否', '否', '民航排班'],
        ['本研究', '六层聚类+SA+Hungarian', '是', '是', '中国医药'],
    ], 480000, 1430000, 6850000, 4300000,
        col_widths=[1950000, 1900000, 1000000, 1000000, 1000000],
        font_pt=11, header_pt=11)
    highlight_row(tbl, 6)
    card_grid(s, [
        ('模型假设脱节', '欧美模型假设单元不可拆分、约束简单，与中国场景差距突出'),
        ('目标冲突未解', '均衡性与历史延续性混在同一代价函数中相互妥协'),
        ('学术商业鸿沟', '文献少有涉及数据治理、人机协同、组织变革'),
    ], cols=1, x0=7600000, y0=1430000, x1=RM, y1=5730000)

    # ---------- 7 算法化的价值与商业空间（趋势研判）----------
    s = blank_content(d, '算法化的价值与 SFE 赛道商业空间（趋势研判）')
    flow_row(s, ['决策周期 4-8 周 → 秒级', '过程可复现 · 可审计 · 可追溯',
                 '均衡度与保留率首次同时可控'],
             y=1400000, x0=LM, x1=RM, h=740000, size_pt=13)
    card_grid(s, [
        ('垂类 Agent + 外包咨询', '年销 50-200 亿、团队 1,000-3,000 人的本土创新药企\n\n价值定位＝职能替代'),
        ('SaaS 平台订阅', '中型 MNC、本土头部；已有成熟 SFE 部门\n\n价值定位＝职能减量'),
        ('企业内部部署', '大型 MNC、数据高敏企业；私有云部署\n\n价值定位＝职能增效'),
    ], cols=3, x0=LM, y0=2380000, x1=RM, y1=5500000)
    caption(s, LM, 5680000, RM - LM,
            '行业锚点：全行业销售代表 : SFE 团队 ≈ 100 : 1，2,000 名代表约需 20 名 SFE 编制（Aon, 2025）')

    # ---------- 8 调研锚定 ----------
    s = blank_chart(d, '调研锚定业务约束：12 位从业者 → 五条算法参数')
    if figs['fig3-6']:
        insert_fitted(s, figs['fig3-6'], 430000, 1450000, 4450000, 4350000)
    styled_table(s, [
        ['业务需求', '调研依据', '落到模型'],
        ['Index＝销量 × 潜力二维', 'B1：92% / 83% 入选', '4.3.2 Index 公式'],
        ['保留率与均衡独立处理', 'G1：67% 选保留率优先', '4.5 两阶段解耦'],
        ['大医院 1.5× 阈值拆分', 'D1：50% 选 1.5×', '4.3.3 虚拟拆分'],
        ['Index 容忍带 ±20%', 'D2：83% 接受 ±15% 及更宽', '4.4.3 软约束阈值'],
        ['单代表覆盖 ≤5 城市', 'D4：91% 收敛 ≤5', '4.4.3 c_max = 5'],
    ], 5120000, 1600000, 6580000, 3900000,
        col_widths=[2400000, 2280000, 1900000], font_pt=12, header_pt=12)

    # ---------- 9 优化模型 (P) ----------
    s = blank_chart(d, '优化模型 (P)：目标函数与约束的整体形式')
    if figs['模型P']:
        insert_fitted(s, figs['模型P'], 450000, 1330000, 11300000, 4950000)

    # ---------- 10 两阶段解耦（竖长图：左图右文）----------
    chart_note_page(
        d, '两阶段解耦：为什么不能一步做完', figs['fig4-1'],
        [('目标冲突', '均衡性与历史延续性互相掣肘'),
         (None, '混在一个代价函数中，两个目标彼此妥协'),
         ('阶段一', 'SA 纯优均衡，不被历史锚定'),
         ('阶段二', 'Hungarian 独立最大化保留率')],
        img_box=(550000, 1360000, 4200000, 4820000),
        note_box=(5000000, 1650000, 6690000, 4250000),
        label_pt=16, body_pt=16)

    # ---------- 11 第一阶段 ----------
    two_image_page(
        d, '第一阶段：六层聚类构造初始解，模拟退火迭代寻优',
        figs['fig4-2'], '省 → 城市群 → 城市 → 区县 → 医院 → 虚拟拆分单元',
        figs['fig4-3'], 'Move 60% / Swap 40%，初始温度预采样 200 次',
        '初始解质量决定 SA 收敛速度；此阶段代价函数不含任何历史延续惩罚')

    # ---------- 12 第二阶段 ----------
    chart_note_page(
        d, '第二阶段：Hungarian 匹配，高价值关系优先', figs['fig4-4'],
        [('匹配对象', '匿名簇 ↔ 历史辖区编号，求最大权匹配'),
         ('权重函数', 'idx² / 500　+ 区县 100 + 城市 50'),
         ('设计意图', 'Index 取平方项，让高价值客户关系主导匹配'),
         ('前置机制', '一对一城市锁定，结构稳定区域不被打散')])

    # ---------- 13 实验设计 ----------
    table_note_page(
        d, '三省样本：390-2,033 个决策变量，求解均在 5 秒内完成',
        [['样本', '医院 / 辖区', '决策变量', '约束数', '求解耗时'],
         ['上海（聚集型）', '99 / 19', '2,033', '563', '4.6 秒'],
         ['湖南（中等规模）', '60 / 16', '1,008', '143', '1.9 秒'],
         ['新疆（稀疏型）', '35 / 10', '390', '149', '2.4 秒']],
        '秒级响应使「算法生成 → 人工调整 → 重跑」的迭代循环可在一次会议内收敛')

    # ---------- 14 主样本均衡度 ----------
    chart_note_page(
        d, '湖南：Index 分布从右偏长尾收敛为近似对称', figs['fig5-1'],
        [('看什么', '横轴为各辖区 Index，虚线为省均值'),
         ('读出什么', 'As-Is 最高／最低达 4.2 倍，CV 44.3%；To-Be 收敛至 18.3%'),
         ('所以', '落入调研得出的 ±20% 容忍带，「苦乐不均」在数据上被消除')],
        label_pt=15, body_pt=15)

    # ---------- 15 紧凑性与保留率 ----------
    two_image_page(
        d, '湖南：半径压缩 34.0%，Index 加权保留率 87.4%',
        figs['fig5-2'], '最大半径 50.9 → 33.6 km，16 个辖区绝大多数落入改善区',
        figs['fig5-3'], '完全保留 41 家 / 部分保留 2 家 / 变动 17 家',
        '按医院数保留率 70.0%，按 Index 加权 87.4% —— 相差 17.4 个百分点，算法「抓大放小」')

    # ---------- 16 三省对比 ----------
    s = blank_chart(d, '三省横向对比：算法稳健，但稀疏场景存在能力边界')
    tbl = styled_table(s, [
        ['指标', '上海', '湖南', '新疆'],
        ['As-Is CV', '63.8%', '44.3%', '47.9%'],
        ['To-Be CV', '15.2%', '18.3%', '32.1%'],
        ['CV 改善', '76.2%', '58.7%', '33.0%'],
        ['半径压缩', '54.5%', '34.0%', '54.7%'],
        ['保留率（Index 加权）', '62.9%', '87.4%', '82.1%'],
        ['落入 ±20% 容忍带', '是', '是', '否 — 能力边界'],
    ], 1500000, 1430000, 9200000, 3900000,
        col_widths=[3200000, 2000000, 2000000, 2000000], font_pt=13, header_pt=13)
    highlight_row(tbl, 6)
    banner(s, 1500000, 5500000, 9200000, 720000,
           'As-Is 失衡越深，算法重构越彻底，客户保留率相应分化')

    # ---------- 17 创新点 ----------
    s = blank_content(d, '研究创新点')
    card_grid(s, [
        ('一　客户保留率从隐性约束显性化为算法目标',
         '经典 SFE 文献长期将销售员-客户关系连续性留给业务侧手工干预。'
         '本研究将其解耦为独立的 Hungarian 匹配阶段，'
         '使「质量」与「连续性」两个原本相互掣肘的目标并行兼顾。'),
        ('二　「政策 → 调研 → 算法 → 实证 → 商业化」全链条 MBA 视角',
         '国内运筹研究多聚焦收敛性与求解性能，SFE 管理研究停留于制度描述。'
         '本研究在两者之间搭桥，这是 MBA 学位论文区别于纯工科或纯管理论文的增量价值。'),
    ], cols=1, x0=700000, y0=1500000, x1=11500000, y1=6150000)

    # ---------- 18 落地路径 ----------
    chart_note_page(
        d, '落地路径：算法产出基线，人保留最终干预权', figs['fig6-1'],
        [('阶段一', '算法生成基线 + 因子归因（技术驱动）'),
         ('阶段二', '业务侧解读与微调，秒级重跑迭代（业务驱动）'),
         ('阶段三', '锁定回写 CRM，参数/版本/方案三元组留痕（合规驱动）'),
         ('调研支撑', '83% 受访者选择「算法 + 人工调整」而非黑盒输出')],
        img_box=(620000, 1400000, 5600000, 4650000),
        note_box=(6600000, 1550000, 5090000, 4350000))

    # ---------- 19 结论·边界·待补 ----------
    s = blank_content(d, '研究结论、能力边界与下一步')
    card_grid(s, [
        ('主要结论',
         '两阶段解耦可在秒级完成省级规模优化；均衡度改善 33-76%，'
         'Index 加权保留率 62.9-87.4%；算法对聚集型与中等规模场景稳健。'),
        ('坦承边界',
         '样本为单企业单时点三省数据，泛化性待检验；'
         '缺单阶段对照与聚类消融，各组件独立贡献尚未分离量化。'),
        ('下一步',
         '沿用已建立的 best-of-10 重复运行框架，补单阶段对照 / 随机初始解 / '
         'SA 零迭代基线三组实验，把设计论证升级为可量化的贡献分解。'),
    ], cols=1, x0=700000, y0=1430000, x1=11500000, y1=6250000)

    # ---------- 20 尾声 ----------
    d.add_finale()

    # ================= 附录（不宣讲，备查）=================

    # A1 Index 构成与赋权
    two_image_page(
        d, '附录 A1　Index 构成维度与赋权',
        figs['fig3-5'], '销量 92% / 潜力 83% 入选，赋权均值 52% / 32%',
        figs['fig3-10'], '67% 保留率优先 · 58% 紧凑优先 · 83% 人机协同',
        '销量 92% / 潜力 83% 入选；赋权均值 52% / 32%，构成销量-潜力二维结构')

    # A2 关键阈值分布
    s = blank_chart(d, '附录 A2　关键阈值的容忍带分布')
    tw, ty, th = 3480000, 1550000, 3500000
    for i, (k, cap) in enumerate([('fig3-7', 'D1：50% 选 1.5× 拆分阈值'),
                                  ('fig3-9', 'D2：83% 接受 ±15% 及更宽'),
                                  ('fig3-8', 'D4：91% 收敛到 ≤5 城市')]):
        x = 560000 + i * (tw + 180000)
        if figs[k]:
            insert_fitted(s, figs[k], x, ty, tw, th, valign='top')
        caption(s, x, ty + th + 60000, tw, cap)
    banner(s, 560000, 5650000, 10690000, 620000,
           '三项阈值均由调研收敛：拆分 1.5× / Index ±20% / 城市数 ≤5')

    # A3 完整参数表
    table_note_page(
        d, '附录 A3　算法完整参数配置',
        [['环节', '参数', '取值', '依据'],
         ['SA 罚函数', '基准惩罚系数 B', '10000', '4.4.3 节'],
         ['SA 罚函数', 'Index 偏差阈值 θ', '200（±20%）', 'D2 调研'],
         ['SA 罚函数', '容量上限 n_max', '15', '4.4.3 节'],
         ['SA 罚函数', '城市数上限 c_max', '5', 'D4 调研'],
         ['SA 罚函数', '地理跨度系数', '3（二次形式）', 'G1 第二组'],
         ['SA 迭代', 'Move : Swap', '60 : 40', '4.5.2 节'],
         ['SA 迭代', '初始温度预采样 / 迭代数', '200 次 / 500K', '5.1.2 节'],
         ['Hungarian', '权重函数', 'idx²/500 + 区县 100 + 城市 50', '4.5.3 节'],
         ['实验口径', '重复运行', 'best-of-10（按代价函数取优）', '5.1.2 节']],
        '全部参数已在论文 5.1.2 节完整披露，实验可复现', font_pt=11)

    # A4 计算效率
    chart_note_page(
        d, '附录 A4　三省份计算耗时对比', figs['fig5-4'],
        [('求解耗时', '上海 4.6 秒 / 湖南 1.9 秒 / 新疆 2.4 秒'),
         ('规模相关性', '耗时主要随决策变量数增长，而非医院绝对数'),
         ('工程含义', '秒级响应支撑一次会议内多轮人机协同迭代')])

    # 清掉模板残留的他人文档属性（模板原作者、原论文题目）
    cp = d.prs.core_properties
    cp.author = '陈一'
    cp.last_modified_by = '陈一'
    cp.title = '运筹优化算法在药企 SFE 辖区分配中的应用研究'
    cp.subject = 'MBA 学位论文预答辩'
    cp.comments = ''
    cp.category = ''
    cp.keywords = ''

    OUT.parent.mkdir(parents=True, exist_ok=True)
    d.save(str(OUT))
    enforce_cjk_font(OUT)
    print(f'✅ {OUT}')
    print(f'   共 {len(d.prs.slides)} 页（正文 20 + 附录 4）')


if __name__ == '__main__':
    main()
