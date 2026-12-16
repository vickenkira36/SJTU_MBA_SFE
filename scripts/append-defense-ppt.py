# -*- coding: utf-8 -*-
"""
scripts/append-defense-ppt.py — 在用户改动版 PPT 上做增量追加

不重跑 build-defense-ppt.py（那会覆盖用户的手工改动）。本脚本直接打开现有
文件，只做两件事：

  1. 新增一页「算法选型：为什么是模拟退火 + 匈牙利」——用图形化对比说清
     两阶段各自的问题性质与选型理由，插在「优化模型 (P)」之后。
  2. 为每页左下角追加缩写注解（CV / SFE / SA / Index ...）。

用法：python3 scripts/append-defense-ppt.py
"""

import sys
import unicodedata
from pathlib import Path

SKILL = Path('/tmp/thsppt/ths-ppt')
if not (SKILL / 'scripts' / 'pptx_lib.py').exists():
    # /tmp 会被系统定期清理，缺了就从仓库里的 zip 重新解压
    import zipfile
    _zip = Path(__file__).resolve().parent.parent / 'ths-ppt.zip'
    if not _zip.exists():
        sys.exit(f'缺少 {SKILL}，且找不到 {_zip}')
    SKILL.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(_zip) as z:
        z.extractall(SKILL.parent)
    print(f'（已从 {_zip.name} 重新解压 ppt 库）')
sys.path.insert(0, str(SKILL / 'scripts'))

from pptx import Presentation                                          # noqa: E402
from pptx.util import Emu, Pt                                          # noqa: E402
from pptx.enum.text import PP_ALIGN                                    # noqa: E402
from pptx_lib import (                                                 # noqa: E402
    duplicate_slide, remove_shape, get_by_name, get_ph, set_run_font,
    set_anchor_middle, insert_fitted, _add_round_rect,
    RED, RED2, GRAY, INK, LIGHT, WHITE,
)

ROOT = Path(__file__).resolve().parent.parent
PPTX = ROOT / 'docs' / '答辩' / '中期答辩PPT-陈一.pptx'
FIGS = ROOT / 'docs' / '答辩' / 'figs'
CLUSTER_IMG = FIGS / '六层聚类空间演进.png'
SA_IMG = FIGS / 'fig4-3.png'

# 新页插在「优化模型 (P)」页之后
ANCHOR_TITLE = '优化模型 (P)'
SELECTION_TITLE = '算法选型'

# ============================================================
# 缩写注解词典
#   always=True 的在每个出现页都注解（核心指标，评委随时会问）
#   其余只在首次出现的页注解，避免每页刷屏
# ============================================================
GLOSSARY = [
    # (匹配词, 注解文本, always)
    ('CV',        'CV：变异系数（Coefficient of Variation）＝标准差 / 均值，衡量各辖区 Index 的离散程度，越小越均衡', True),
    ('Index',     'Index：综合价值指数，由医院销量与市场潜力二维加权构建，是辖区价值的统一度量', True),
    ('SFE',       'SFE：销售力有效性（Sales Force Effectiveness），涵盖队伍规模设计、辖区划分、薪酬激励等的销售管理体系', False),
    ('SA',        'SA：模拟退火（Simulated Annealing），一种允许按概率接受劣解以跳出局部最优的启发式搜索算法', False),
    ('Hungarian', 'Hungarian：匈牙利算法（Kuhn-Munkres, 1955），求解最大权二部匹配的多项式时间精确算法', False),
    ('NP-hard',   'NP-hard：计算复杂性类别，尚无已知的多项式时间精确算法', False),
    ('MIP',       'MIP：混合整数规划（Mixed Integer Programming），可求全局最优但规模受限', False),
    ('As-Is',     'As-Is / To-Be：企业现行辖区方案 / 算法优化后方案', False),
    ('CAGR',      'CAGR：复合年均增长率', False),
    ('ROI',       'ROI：投资回报率', False),
    ('MNC',       'MNC：跨国药企（Multinational Corporation）', False),
    ('SaaS',      'SaaS：软件即服务，按订阅付费的云端交付模式', False),
    ('KOL',       'KOL：关键意见领袖，具备学术影响力的核心医生客户', False),
    ('CRM',       'CRM / SFA：客户关系管理 / 销售队伍自动化系统', False),
    ('POC',       'POC：概念验证，小规模试点以验证商业可行性', False),
    ('best-of-10', 'best-of-10：同一样本重复运行 10 次，按代价函数取最优解作为报告结果', False),
]

MAX_NOTES_PER_PAGE = 3


def text_width(s):
    return sum(1.0 if unicodedata.east_asian_width(c) in 'WF' else 0.55 for c in s)


def slide_text(slide):
    buf = []
    for sh in slide.shapes:
        if sh.has_text_frame:
            buf.append(sh.text_frame.text)
        if sh.has_table:
            for r in sh.table.rows:
                for c in r.cells:
                    buf.append(c.text)
    return '\n'.join(buf)


def move_slide(prs, from_idx, to_idx):
    """调整幻灯片顺序。"""
    lst = prs.slides._sldIdLst
    items = list(lst)
    el = items[from_idx]
    lst.remove(el)
    lst.insert(to_idx, el)


def strip_free_shapes(slide):
    """清掉一页上的所有非占位符形状，保留页型骨架。"""
    for sh in list(slide.shapes):
        if not sh.is_placeholder:
            remove_shape(sh)


def rich_text(slide, l, t, w, h, blocks, label_pt=13, body_pt=12, gap_pt=7):
    tb = slide.shapes.add_textbox(Emu(l), Emu(t), Emu(w), Emu(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Emu(0)
    first = True

    def _p():
        nonlocal first
        if first:
            first = False
            return tf.paragraphs[0]
        return tf.add_paragraph()

    for blk in blocks:
        label, body = blk if isinstance(blk, (tuple, list)) else (None, blk)
        if label:
            p = _p()
            p.alignment = PP_ALIGN.LEFT
            if not first:
                p.space_before = Pt(gap_pt)
            r = p.add_run()
            r.text = label
            r.font.size = Pt(label_pt)
            r.font.bold = True
            r.font.color.rgb = RED
            r.font.name = '微软雅黑'
        if body:
            p = _p()
            p.alignment = PP_ALIGN.LEFT
            if label is None:
                p.space_before = Pt(gap_pt)
            r = p.add_run()
            r.text = body
            r.font.size = Pt(body_pt)
            r.font.color.rgb = INK
            r.font.name = '微软雅黑'
    return tb


def compare_card(slide, l, t, w, h, head, sub, blocks, accent=RED,
                 label_pt=13, body_pt=12):
    """带标题栏的对比卡片。"""
    _add_round_rect(slide, l, t, w, h, fill=WHITE, line=None)
    bar_h = 640000
    bar = _add_round_rect(slide, l, t, w, bar_h, fill=accent, line=None)
    tf = bar.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = head
    r.font.size = Pt(16)
    r.font.bold = True
    r.font.color.rgb = WHITE
    r.font.name = '微软雅黑'
    if sub:
        p2 = tf.add_paragraph()
        p2.alignment = PP_ALIGN.CENTER
        r2 = p2.add_run()
        r2.text = sub
        r2.font.size = Pt(11)
        r2.font.color.rgb = WHITE
        r2.font.name = '微软雅黑'
    set_anchor_middle(bar)
    pad = 320000
    rich_text(slide, l + pad, t + bar_h + 180000,
              w - 2 * pad, h - bar_h - 300000, blocks,
              label_pt=label_pt, body_pt=body_pt)


def banner(slide, l, t, w, h, text, size_pt=14):
    box = _add_round_rect(slide, l, t, w, h, fill=RED, line=None)
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Emu(200000)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = text
    r.font.size = Pt(size_pt)
    r.font.bold = True
    r.font.color.rgb = WHITE
    r.font.name = '微软雅黑'
    set_anchor_middle(box)
    return box


# ============================================================

def build_selection_page(prs, src_idx):
    """复制一个"内容"页型做底，清空后搭建算法选型页。"""
    s = duplicate_slide(prs, src_idx)
    strip_free_shapes(s)
    fill_selection_page(s)
    return s


def fill_selection_page(s):
    """在一张已清空的内容页上填充算法选型内容。"""
    # 标题（内容页型的标题在"文本占位符 2"）
    title = get_by_name(s, '文本占位符 2')
    title.text_frame.paragraphs[0].text = '算法选型：为什么是「模拟退火 + 匈牙利」'
    set_run_font(title, size_pt=24)

    compare_card(
        s, 520000, 1380000, 5340000, 3980000,
        '第一阶段 · 为什么是模拟退火', '同域先例 → 实验证据 → 经典方法',
        [('同域直接先例',
          'Skiera & Jordan (1996) EQUALIZER 模型——同为销售辖区划分问题，'
          '同样采用「模拟退火 ＋ 惩罚函数」组合'),
         ('前人的实验证据',
          '该研究中精确规划在 27% 的算例上找不到可行解；'
          'EQUALIZER 全部算例可解，且解质量与精确解相当'),
         ('领域综述的判断',
          'Kalcsics et al. (2005)：辖区划分问题属 NP-hard，启发式为主流解法'),
         ('方法的经典地位',
          'Kirkpatrick, Gelatt & Vecchi (1983)，发表于 Science'),
         ('为何不选遗传算法',
          '比较基础见杨磊 (2012)：Move / Swap 对应业务上真实发生的调整动作，'
          'GA 交叉算子难以保持辖区地理连续性')],
        accent=RED, label_pt=12.5, body_pt=11)

    compare_card(
        s, 6330000, 1380000, 5340000, 3980000,
        '第二阶段 · 为什么是匈牙利算法', '标准问题，用标准解法',
        [('问题归类',
          'K 个匿名簇 ↔ K 个历史辖区编号的一对一指派，'
          '即运筹学中的标准指派问题'),
         ('标准解法',
          'Kuhn (1955) 提出的匈牙利算法——指派问题的教科书级经典解法'),
         ('为何不必自创',
          '标准问题用标准方法；K 仅 10-19，O(K³) 耗时可忽略，'
          '且求得的是全局最优而非近似'),
         ('两阶段思想来源',
          '罗军等 (2022) 民航地面服务人力资源两阶段优化——'
          '把复杂调度拆成两个子问题依次求优')],
        accent=RED2, label_pt=12.5, body_pt=11)

    banner(s, 520000, 5540000, 11150000, 700000,
           '三项方法均有文献先例——本研究的工作是面向中国医药场景做组合与适配，而非自创算法')


NOTE_TAG = '注：'
SYMBOL_TAG = '符号：'
FORMULA_TITLE = '优化模型 (P)'

# 公式页底部的符号说明，三行。取值全部核自论文 4.2.3 表 4-2 与 4.4.3 表 4-4
SYMBOL_LINES = [
    'N　医院（含虚拟拆分份额）总数　｜　K　辖区数，等于销售代表编制数　｜　'
    'x_ik ∈ {0,1}　医院 i 是否归入辖区 k　｜　B = 10000　基准惩罚系数　｜　'
    '[ · ]⁺　正部算子 max(·, 0)，只惩罚超出阈值的部分',

    'I_k　辖区 k 的 Index 总和　｜　idx* = 1000　理想辖区 Index　｜　'
    'θ_I = 200　偏差容忍阈值（±20%）　｜　n_k / c_k / r_k　辖区 k 的医院数 / 城市数 / 区县数　｜　'
    'n_max = 15，c_max = 5　｜　d_max,k　辖区内医院到质心的最大距离（千米）',

    '约束依次为　①每家医院恰好归属一个辖区　②每个辖区至少含一家医院　'
    '③S 为同源虚拟份额对集合，同一家医院拆出的份额不得落入同一辖区　④决策变量取 0 或 1',
]


def refit_picture(sh, bl, bt, bw, bh):
    """把已插入的图片按原比例重新塞进新框并居中。"""
    ratio = sh.width / sh.height
    if ratio > bw / bh:
        w, h = bw, int(bw / ratio)
    else:
        h, w = bh, int(bh * ratio)
    sh.left = Emu(bl + (bw - w) // 2)
    sh.top = Emu(bt + (bh - h) // 2)
    sh.width = Emu(w)
    sh.height = Emu(h)


def add_symbol_legend(prs):
    """在优化模型 (P) 页底部加符号说明，并把公式图上移让位。"""
    for i, s in enumerate(prs.slides, 1):
        if FORMULA_TITLE not in slide_text(s):
            continue
        for sh in list(s.shapes):          # 去掉上一轮的说明，保证幂等
            if sh.has_text_frame and sh.text_frame.text.startswith(SYMBOL_TAG):
                remove_shape(sh)
        for sh in s.shapes:
            if sh.shape_type == 13:        # PICTURE
                refit_picture(sh, 450000, 1270000, 11300000, 4480000)
        tb = s.shapes.add_textbox(Emu(500000), Emu(5880000), Emu(11200000), Emu(760000))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = Emu(0)
        tf.margin_top = tf.margin_bottom = Emu(0)
        for j, line in enumerate(SYMBOL_LINES):
            p = tf.paragraphs[0] if j == 0 else tf.add_paragraph()
            p.alignment = PP_ALIGN.LEFT
            r = p.add_run()
            r.text = (SYMBOL_TAG + line) if j == 0 else '　　　' + line
            r.font.size = Pt(9.5)
            r.font.color.rgb = GRAY
            r.font.name = '微软雅黑'
        return i
    return None


INDEX_TITLE = '辖区平衡指数 Index'


def fill_index_page(s):
    """Index 概念页：怎么算、为什么理想值恒为 1000、业内不收敛怎么办。"""
    title = get_by_name(s, '文本占位符 2')
    title.text_frame.paragraphs[0].text = '辖区平衡指数 Index：为什么理想值恒为 1000'
    set_run_font(title, size_pt=22)

    compare_card(
        s, 520000, 1330000, 5560000, 4060000,
        '怎么算', '销量 + 潜力 → 省内归一 → 加权缩放',
        [('① 省内份额归一化',
          's = 本院销量 / 全省销量　　p = 本院潜力 / 全省潜力\n'
          '消除省份间市场规模的绝对差异，只看省内相对重要性'),
         ('② 加权聚合并缩放',
          'idx = ( s × w_s + p × w_p ) × K × 1000\n'
          'w_s + w_p = 1，K 为该省辖区数（即代表编制数）'),
         ('③ 数学保障',
          '省内 Σs = 1、Σp = 1　→　Σidx = K × 1000\n'
          '全省 Index 总量恒定，理想辖区恰好 1000'),
         ('举例',
          '某院销量占全省 3%、潜力占 2%，K = 16\n'
          '→ idx = (0.03×0.6 + 0.02×0.4) × 16000 = 416，约 0.4 个辖区的工作量')],
        accent=RED)

    compare_card(
        s, 6300000, 1330000, 5370000, 4060000,
        '为什么这样设计', '1000 ＝ 一个辖区的理想工作量',
        [('1000 是天然锚点',
          '管理者拿到任一辖区的 Index 即可直读负荷，无需换算：'
          '湖南最高辖区 1348 即超载 35%，最低 676 即负荷不足'),
         ('权重属业务策略参数',
          '新上市产品侧重潜力（如 40:60），成熟产品侧重销量（如 70:30）；'
          '本研究第五章统一取 60:40'),
         ('业内不收敛，但可归一',
          '受产品生命周期、企业战略影响，Index 的具体构成业内从未统一。'
          '但无论权重怎么配，省内总量恒为 K × 1000、理想值恒为 1000——'
          '权重只改变医院间的相对排序，不改变总量'),
         ('三个支撑优化的性质',
          '非负性：Index 恒 ≥ 0　｜　可加性：辖区 Index ＝ 成员之和　｜　'
          '省内守恒性：总量不随权重变化，不同权重下的方案可直接比较')],
        accent=RED2)

    banner(s, 520000, 5550000, 11150000, 690000,
           '算法只需要拿到 Index，不关心它怎么算出来——这正是跨企业、跨产品线复用的前提',
           size_pt=14)


def add_index_page(prs, rebuild=False):
    """插入 Index 概念页，位置在调研页之后、优化模型页之前。"""
    exist = [i for i, s in enumerate(prs.slides) if INDEX_TITLE in slide_text(s)]
    if exist and not rebuild:
        return None, '已存在，跳过（改内容加 --rebuild）'
    if exist:
        for i in exist:
            strip_free_shapes(prs.slides[i])
            fill_index_page(prs.slides[i])
        return exist[0] + 1, None
    anchor = content_src = None
    for i, s in enumerate(prs.slides):
        if FORMULA_TITLE in slide_text(s):
            anchor = i
        ph = get_by_name(s, '文本占位符 2')
        if content_src is None and ph is not None and ph.text_frame.text.strip():
            content_src = i
    if anchor is None or content_src is None:
        return None, '定位不到锚点页'
    s = duplicate_slide(prs, content_src)
    strip_free_shapes(s)
    fill_index_page(s)
    move_slide(prs, len(prs.slides) - 1, anchor)     # 放到公式页之前
    return anchor + 1, None


STAGE1_KEY = '第一阶段'
STAGE1_TITLE = '第一阶段：六层聚类划簇 + 模拟退火寻优'
APDX_SA_TITLE = '附录 A5　模拟退火的邻域操作'


def rebuild_stage1_page(prs):
    """把第一阶段页换成整页的三面板聚类图。

    原版是 fig4-2 流程框图 + fig4-3 双图——框图只画「六个步骤」，
    看不出聚类在空间上做了什么。换成湖南真实坐标的三面板演进图，
    fig4-3 移到附录 A5。
    """
    if not CLUSTER_IMG.exists():
        return None, '缺图，先跑 scripts/gen-clustering-viz.py'
    for i, s in enumerate(prs.slides, 1):
        if STAGE1_KEY not in slide_text(s) or '附录' in slide_text(s):
            continue
        if '匈牙利' in slide_text(s) or '算法选型' in slide_text(s):
            continue                                   # 别误伤第二阶段 / 选型页
        strip_free_shapes(s)
        ph = get_ph(s, 3)
        ph.text_frame.paragraphs[0].text = STAGE1_TITLE
        set_run_font(ph, size_pt=20)
        insert_fitted(s, str(CLUSTER_IMG), 420000, 1310000, 11350000, 4320000)
        banner(s, 520000, 5700000, 11150000, 600000,
               '此阶段代价函数不含任何历史延续惩罚——客户保留率由第二阶段独立负责，'
               '两个目标不在同一个代价函数里相互妥协', size_pt=13)
        return i, None
    return None, '定位不到第一阶段页'


def add_appendix_sa(prs):
    """附录 A5：模拟退火的邻域操作（原 P11 右图迁来）。"""
    if not SA_IMG.exists():
        return None
    if any(APDX_SA_TITLE in slide_text(s) for s in prs.slides):
        return None                                    # 幂等
    src = None
    for i, s in enumerate(prs.slides):
        if '附录 A4' in slide_text(s):
            src = i
    if src is None:
        return None
    s = duplicate_slide(prs, src)
    strip_free_shapes(s)
    ph = get_ph(s, 3)
    ph.text_frame.paragraphs[0].text = APDX_SA_TITLE
    set_run_font(ph, size_pt=24)
    insert_fitted(s, str(SA_IMG), 1500000, 1350000, 9200000, 4100000)
    banner(s, 700000, 5620000, 10790000, 640000,
           'Move 把一家医院移入另一辖区，Swap 交换两个辖区的医院；概率 60 : 40。'
           '初始温度由 200 次预采样的代价变差中位数自适应标定', size_pt=12.5)
    return len(prs.slides)


PENALTY_TAG = '惩罚项'

# 五个惩罚项的业务翻译。评委看公式看不懂，看这一条横带立刻就懂。
# 取值全部核自论文 4.4.3 表 4-4
PENALTY_ROWS = [
    ['惩罚项', 'Index 偏差', '容量偏差', '城市分散度', '区县集中度', '地理跨度'],
    ['业务上管什么', '代表的活儿是否过重', '要跑的医院家数', '要跨几个城市',
     '市内跨几个区县', '最远医院离中心多远'],
    ['何时罚 · 罚多狠', '超 ±20% · 二次重罚', '超 15 家 · 线性', '超 5 城 · 线性',
     '超 1 个区县 · 线性', '无免罚额 · 二次 ×3'],
]


def add_penalty_strip(prs):
    """在优化模型页公式图下方插入「惩罚项 → 业务含义」对照带。

    公式本身回答「模型长什么样」，这条带子回答「每一项到底在管什么业务」。
    """
    from pptx_lib import styled_table
    for i, s in enumerate(prs.slides, 1):
        if FORMULA_TITLE not in slide_text(s):
            continue
        for sh in list(s.shapes):                      # 幂等：清掉上一轮的表
            if sh.has_table and sh.table.cell(0, 0).text.strip() == PENALTY_TAG:
                remove_shape(sh)
        for sh in s.shapes:                            # 公式图让出下方空间
            if sh.shape_type == 13:
                refit_picture(sh, 450000, 1180000, 11300000, 3560000)
            elif (sh.has_text_frame
                  and sh.text_frame.text.startswith(SYMBOL_TAG)):
                sh.top = Emu(6180000)                  # 符号说明下移
                sh.height = Emu(620000)
                for pa in sh.text_frame.paragraphs:
                    for r in pa.runs:
                        r.font.size = Pt(8.5)
        unit = 1920000
        tbl = styled_table(s, PENALTY_ROWS, 580000, 4980000, 11100000, 780000,
                           col_widths=[1500000] + [unit] * 5,
                           font_pt=9, header_pt=9.5)
        for r in range(1, len(PENALTY_ROWS)):          # 行标签列加底色区分
            cell = tbl.cell(r, 0)
            cell.fill.solid()
            cell.fill.fore_color.rgb = LIGHT
            for run in cell.text_frame.paragraphs[0].runs:
                run.font.bold = True
        return i
    return None


def drop_empty_placeholders(prs):
    """删掉模板残留的空文本占位符（编辑视图里显示「单击此处添加文本」）。

    页码占位符必须留，否则页码消失。
    """
    from pptx.enum.shapes import PP_PLACEHOLDER
    n = 0
    for s in prs.slides:
        for sh in list(s.shapes):
            if not sh.is_placeholder:
                continue
            try:
                ptype = sh.placeholder_format.type
            except Exception:
                continue
            if ptype == PP_PLACEHOLDER.SLIDE_NUMBER:
                continue
            if sh.has_text_frame and not sh.text_frame.text.strip():
                remove_shape(sh)
                n += 1
    return n


def clear_existing_notes(prs):
    """删掉上一轮生成的注解框，使脚本可重复运行。"""
    n = 0
    for s in prs.slides:
        for sh in list(s.shapes):
            if (sh.has_text_frame and not sh.is_placeholder
                    and sh.text_frame.text.startswith(NOTE_TAG)):
                remove_shape(sh)
                n += 1
    return n


def add_glossary_notes(prs):
    """逐页在左下角追加缩写注解。

    封面与尾声页不加；多条合并成一段用「｜」分隔，避免占高把底部断言条挤住。
    """
    seen = set()
    report = []
    total = len(prs.slides)
    for i, s in enumerate(prs.slides, 1):
        txt = slide_text(s)
        if not txt.strip():
            continue
        if i == 1:                                   # 封面
            continue
        if '谢谢' in txt and len(txt.strip()) < 12:   # 尾声页
            continue
        if SYMBOL_TAG in txt:                        # 公式页已有符号说明，位置会撞
            continue
        picks = []
        for kw, note, always in GLOSSARY:
            if kw not in txt:
                continue
            if not always and kw in seen:
                continue
            picks.append(note)
            seen.add(kw)
            if len(picks) >= MAX_NOTES_PER_PAGE:
                break
        if not picks:
            continue
        tb = s.shapes.add_textbox(Emu(480000), Emu(6355000), Emu(8700000), Emu(460000))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = Emu(0)
        tf.margin_top = tf.margin_bottom = Emu(0)
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT
        r = p.add_run()
        r.text = NOTE_TAG + '　｜　'.join(picks)
        r.font.size = Pt(8.5)
        r.font.color.rgb = GRAY
        r.font.name = '微软雅黑'
        report.append((i, len(picks)))
    return report


def main():
    if not PPTX.exists():
        sys.exit(f'找不到 {PPTX}')
    prs = Presentation(str(PPTX))
    n0 = len(prs.slides)

    removed = clear_existing_notes(prs)
    if removed:
        print(f'清理上一轮注解 {removed} 处')

    rebuild = '--rebuild' in sys.argv
    exist_idx = [i for i, s in enumerate(prs.slides)
                 if SELECTION_TITLE in slide_text(s)]
    if exist_idx and rebuild:
        # 原地重建：清空后重填，不删页——删 slide part 会留下孤儿，
        # 保存时产生重复的 slide*.xml 条目把文件写坏。
        for i in exist_idx:
            strip_free_shapes(prs.slides[i])
            fill_selection_page(prs.slides[i])
        print(f'--rebuild：已就地重建「{SELECTION_TITLE}」页 P{exist_idx[0] + 1}')
    elif exist_idx:
        print(f'「{SELECTION_TITLE}」页已存在，跳过（要改内容请加 --rebuild）')
    else:
        # 定位锚点页与一个"内容"页型的源页
        anchor = None
        content_src = None
        for i, s in enumerate(prs.slides):
            if ANCHOR_TITLE in slide_text(s):
                anchor = i
            ph = get_by_name(s, '文本占位符 2')
            if content_src is None and ph is not None and ph.text_frame.text.strip():
                content_src = i
        if anchor is None:
            sys.exit(f'定位不到锚点页「{ANCHOR_TITLE}」')
        if content_src is None:
            sys.exit('找不到可复制的内容页型')

        print(f'锚点页 P{anchor + 1}（{ANCHOR_TITLE}），内容页型取自 P{content_src + 1}')
        build_selection_page(prs, content_src)            # 追加到末尾
        move_slide(prs, len(prs.slides) - 1, anchor + 1)  # 移到锚点页之后
        print(f'✅ 新增「算法选型」页 → 第 {anchor + 2} 页')

    ip, ierr = add_index_page(prs, rebuild=rebuild)
    print(f'✅ Index 概念页 → P{ip}' if ip else f'   Index 页：{ierr}')

    fp = add_symbol_legend(prs)
    print(f'✅ 符号说明 → P{fp}（公式图上移让位）' if fp else '⚠️ 未找到公式页')

    pp = add_penalty_strip(prs)
    print(f'✅ 惩罚项业务对照带 → P{pp}' if pp else '⚠️ 未找到公式页')

    if '--viz' in sys.argv:
        sp, err = rebuild_stage1_page(prs)
        print(f'✅ 第一阶段页 P{sp} 换成三面板聚类图' if sp else f'⚠️ {err}')
        ap = add_appendix_sa(prs)
        print(f'✅ 附录 A5（SA 邻域操作）→ P{ap}' if ap else '   附录 A5 已存在或缺图，跳过')

    rep = add_glossary_notes(prs)
    print(f'✅ 缩写注解 {len(rep)} 页：' + ', '.join(f'P{i}×{n}' for i, n in rep))

    # 必须最后做：前面的步骤靠占位符名字定位
    np_ = drop_empty_placeholders(prs)
    print(f'✅ 清理空占位符（「单击此处添加文本」）{np_} 个')

    prs.save(str(PPTX))
    print(f'✅ 已保存 {PPTX.name}：{n0} → {len(prs.slides)} 页')


if __name__ == '__main__':
    main()
