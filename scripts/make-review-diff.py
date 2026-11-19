#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成带 Word 原生修订标记的「审阅版」docx，供作者逐条确认改动。

以改后稿为底，与改前稿逐段比对：
  段内文字改动 → 逐词比对，删掉的字标删除线（w:del），新增的字标下划线（w:ins）
  整段新增/删除 → 连同段落标记一起标为修订，Word 里接受/拒绝后不留空段
  题注排版、分页 → w:rPrChange / w:pPrChange，Word 显示为「已设置格式」
  图片替换      → 无法做成修订，在图片上挂批注说明
批注分两类，减轻审阅量：
  【改动 N-k｜细看】需要逐条读的新文字，每处一条
  【改动 N｜整组】机械重复的改动，整组只挂一条，列出全部位置

⚠️ 产物仅供审阅。《论文评阅稿的要求》第 9 条要求提交稿「无修订标记」，
   最终上传的必须是 docs/thesis.docx（干净版），不是本脚本的输出。

用法：
    python3 scripts/make-review-diff.py 改前.docx 改后.docx 输出.docx
"""

import copy
import difflib
import os
import re
import sys
from datetime import datetime, timezone

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from docx.text.run import Run

AUTHOR, INITIALS = 'Claude', 'C'
STAMP = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
XML_SPACE = '{http://www.w3.org/XML/1998/namespace}space'

CN_CAP = re.compile(r'^(图|表)\s?(\d+-\d+)\s')
EN_CAP = re.compile(r'^(Figure|Table)\s(\d+-\d+)\s')
TOKEN = re.compile(r'[A-Za-z0-9]+|\s+|.', re.S)   # 英文按词、中文按字

# 被裁掉的图内题注：图号 → 说明（与本批裁图操作对应）
BAKED = {'1-1': '中+英', '1-2': '中+英', '1-3': '中+英', '3-1': '中+英', '3-2': '中+英',
         '3-3': '中+英', '4-2': '中+英', '4-3': '中+英'}
BAKED_NOTE = {'3-3': '原图内题注写的是「A 公司」，与正文「L 公司」冲突。'}

# 本批重画的图：图号 → (改动编号, 说明)
REDRAWN = {
    '3-5': (29, '只改图例：「B2 被勾选条件下平均权重」改为「B2 平均权重（%，未勾选按 0 计）」，数字不变；图内题注去掉'),
    '1-3': (18, '第三、五、六、七章标题对齐正文；第三章小框改为 3.1–3.3 的实际内容（含访谈与问卷调研），'
                '第五章「敏感性分析」改为 5.4「计算效率与响应能力」；图内题注去掉'),
    '4-2': (19, '新增「前置：一对一城市独立成簇」，与正文和图 4-1 一致；Layer 3 第二行由「一对一优先占 slot」'
                '改为与代码一致的入簇门槛「idx ≥ 0.8 idx*」；图内题注去掉'),
}

# 文字改动归类：(正则, 编号, 批注说明)，对改前、改后文字按顺序匹配，先中先得。
# 说明为空时用逐词比对结果作说明。
RULES = [
    # 生成 PDF 时发现并修正（改动 30、31）
    (r'前六章围绕', 30, '第七章导语：漏改的旧题目「药企」改为「L 公司」（9 月 30 日改题目时遗漏，导出 PDF 时发现）'),
    (r'^运筹优化算法在 L 公司 SFE|^辖区分配中的应用研究$|^APPLICATION OF OPERATIONS RESEARCH|^OPTIMIZATION IN SFE|^IN SFE TERRITORY|^ALIGNMENT AT COMPANY L', 31,
     '封面：中英文题目只调整断行位置，文字不变——原来中文题目在「应用」中间断行，英文「OPTIMIZATION」单独占一行'),
    # 今日汇总专用：同一段今天改过不止一次、或属于撤回的，合并说明
    (r'这正是本研究的出发点', 6, '撤回改动 6：删去 1.1.2 末尾「不过，本研究并不试图给出行业层面的通解……」一句（你认为太刻意）'),
    (r'第二阶段：业务侧解读与微调', 16,
     '6.1.1 第二阶段，今天改了两处：①锁定按代码实际能力描述（锁到指定地区经理名下的辖区范围），注明强制拆分、区域排他尚待产品化实现'
     '（拍板第 2 条）；②「大区与地区经理施加约束」改为「大区经理结合地区经理的反馈施加约束」，与 6.1.2 节「地区经理只读」一致（中优先级第 16 条）'),
    # 中优先级第 17 条：B2 平均权重的口径标注（改动 29）
    (r'B1 多选题给出四个候选维度', 29, '3.3.1：「图 3-5 上层」改为「深色柱」——图 3-5 是左右并排的柱子，没有上下层'),
    (r'B2 固定和权重题', 29,
     '3.3.1：「在被勾选条件下」改为「按全体受访者平均（未勾选的维度按 0 计）」，与五个数字合计正好 100% 一致；'
     '「图 3-5 下层」改为「浅色柱」'),
    # 中优先级第 9–16 条（改动 22–28）
    (r'医院集合，N 为医院总数', 22, '表 4-2：N 加注「虚拟拆分后指分配单元数，见 4.4.4 节」，与 4.4.4 节、表 5-1 口径一致（中优先级第 9 条）'),
    (r'可从三个维度归纳现有研究的局限性', 23, '2.3：删去「辖区数量固定」——本文模型同样以辖区数 K 为给定输入（第 10 条）'),
    (r'^创新点二', 24,
     '7.2 创新点二：国内运筹研究改为「多集中在物流、排班、生产调度等通用场景，鲜有涉及医药 SFE 辖区分配」，'
     '与 2.2.2 节的综述一致；徐蓉、陈兆兆改称「医药企业管理研究」（第 11 条）'),
    (r'第二类是业务数据', 25, '4.3.1：「作者所在企业」改为「L 公司」（第 12 条）'),
    (r'第五章的实证已经回答了', 26, '第六章导语：两处「值多少（钱）」改为「价值在哪」，与 6.2 节不做金额测算一致（第 13 条）'),
    (r'^结论四', 27, '7.1 结论四：删去三个括号里的企业画像，以表 6-3 为准；「职能完全替代」改为「职能替代」（第 14、15 条）'),
    (r'SFE 自建悖论', 27, '6.2.1：「头部本土药企」改为「这类本土创新药企」，与表 6-3 的客户画像一致（第 14 条）'),
    (r'^替代——', 27,
     '表 6-3：「直接承接企业 SFE 中央职能」改为「承接 SFE 中可标准化的模块（表 6-2 前四项）」，'
     '与 6.2.1 节「两类模块仍需留在企业内部」一致（第 15 条）'),
    (r'职能模块委托', 27, '6.2.2：「把整个职能模块委托」改为「把可标准化的职能模块委托」——同第 15 条，是同一矛盾的第三处'),
    (r'大区经理结合地区经理的反馈', 28,
     '6.1.1 第二阶段：「大区与地区经理施加约束」改为「大区经理结合地区经理的反馈施加约束」，与 6.1.2 节「地区经理只读」一致；图 6-1 不动（第 16 条）'),
    # 高优先级第 4 条：访谈 I5 被引错（改动 17）；第 7 条：试点形态（改动 20）；第 8 条：五大实证支柱（改动 21）
    (r'D4 城市数上限 \+ (访谈 I5|作者业务经验)', 17, '表 4-1：区县一行的依据删去「访谈 I5（区县是一线代表的实际走访单元）」——I5 问的是大医院共管的绩效分摊，与区县无关'),
    (r'鼓励同区县医院聚集', 17, '表 4-4：区县集中度的设计依据删去「访谈 I5」'),
    (r'区县集中度的触发点取 1 个区县', 17, '4.4.3：句末删去「（访谈 I5）」'),
    (r'每位受访者在完成问卷后', 17, '附录 A.3：访谈引用的指向改正——I5 实际被引用在 3.3.3、4.3.3 节，I2、I4、I7 在表 4-1（原写「4.4.1 节」）'),
    (r'^不足四', 20, '7.3 不足四：POC 试点形态由「SaaS 订阅」改为「垂类 Agent 外包」，与表 6-3 对本土创新药企的对应一致'),
    (r'本研究的核心结论可归纳为四点', 21, '7.1 开头：「回顾全篇五大实证支柱与一项管理论证」改为「回顾第三至六章的分析」——全文没有定义过五大实证支柱'),
    # 拍板第 1 条：Index 权重按实证数据改为 50:50（改动 15）
    (r'属于业务策略型参数', 15,
     '4.3.2：「第五章实证统一采用 0.6/0.4」改为实际口径——Index 由企业业务系统按等权（0.5/0.5）预先计算后输入；'
     '删去「与 B2 调研销量权重高于潜力一致」的论证，改为部署时可据 B2 调高销量权重'),
    (r'以一个具体的例子来说明', 15, '4.3.2 算例：「采用默认权重」改为「取」，算例本身是演示公式，数字不变'),
    (r'Index 构成：', 15, '5.1.2 参数披露：销量 60%、潜力 40% 改为等权各 50%，并注明由企业业务系统预先计算'),
    # 拍板第 2 条：第六章把未实现的功能写成现有产出（改动 16）
    (r'第一阶段：算法生成基线方案', 16,
     '6.1.1 第一阶段：默认参数里的销量潜力权重改为 50:50（同改动 15）；「因子归因」由「还包括」改为「还应包括」，'
     '示例里的「历史保留贡献」改为「Index 均衡贡献」（第一阶段不含历史项），并如实说明原型系统现有的是保留、调入、调出明细'),
    (r'第二阶段：业务侧解读与微调', 16,
     '6.1.1 第二阶段：锁定改为按代码实际能力描述（锁到指定地区经理名下的辖区范围）；注明强制拆分、区域排他尚待产品化实现'),
    (r'可解释性在三个阶段中贯穿始终', 16, '6.1.1：句首加「按这一设计，」，与上文因子归因尚待补齐的说法衔接'),
    # 逻辑审查第 1 条：一对一城市只是六层聚类里的成簇规则（改动 13）
    (r'力度更强', 13, '3.3.2：「硬性锁定」前加「由业务侧指定的」，与一对一城市的成簇规则区分开'),
    (r'在六层聚合正式开始之前', 13,
     '4.5.2.1：删去「同时被锁定在原辖区」和「以避免跨周期调整破坏已经稳定的客户关系」，只保留成簇规则本身'),
    (r'借助“亲和图”', 13, '亲和图：删去「或地理临近性」，代码只依据历史共属辖区'),
    # 逻辑审查第 2 条：保留率口径（改动 14）
    (r'保留医院的 Index 总和占全部医院|原代表仍参与覆盖即计为保留', 14, '表 5-2：写明 Index 加权保留率的口径，与脚本算法一致'),
    # 4.4 节去冗余：改动 11 = 公式与符号，改动 12 = 文字重复
    (r'线性惩罚项则(是|对应着)指数为 1 的特例|\(4-9\)|各辖区在各目标上的惩罚加总|公式 4-9 中不含任何与历史分配相关', 11,
     '公式 4-9 原为 C(π) = Σₖ Σⱼ penalty（与 4.4.4 节公式 4-10 的 Z(x) 是同一个目标函数），'
     '现改为线性惩罚模板 penaltyⱼ = violationⱼ / θⱼ × B：4-8 是二次形状、4-9 是线性形状、4-10 用两者组装出目标函数。'
     '前一句相应改为引出线性形式；后一段「公式 4-9 不含历史项」删去（4.4 导语与 4.4.4 已有），改为指向公式 4-10。'
     '公式本身的改动无法显示为修订，请直接看新公式'),
    (r'基于阈值的统一惩罚框架$', 11, '4.4.1 标题去掉「目标函数：」，真正的目标函数在 4.4.4 节（公式 4-10）'),
    (r'两种记法等价|即第一阶段目标函数（公式 4-10）|C\(π\)，Z\(x\)', 11,
     '表 4-2：代价函数只保留一个符号 Z(x)，删去「C(π)……两种记法等价」'),
    (r'评估代价变化', 11, '本段公式里的 ΔC 改为 ΔZ，与目标函数符号统一（公式内的改动无法显示为修订，见此说明）'),
    (r'以最常见的一对冲突为例|辖区分配问题的核心难点在于它是一个多目标优化问题', 12,
     '删去与 4.4 节导语重复的首句「多目标相互冲突」，保留冲突示例与对加权求和法的批评'),
    (r'需要补充说明一个例外：地理跨度', 12, '地理跨度「例外」段压成一句；两句理由移到 4.4.3 节末段（见下一条），内容未删'),
    (r'地理跨度惩罚项的设计需单独说明', 12, '接收 4.4.1 移来的两句理由：为何不设阈值、为何用二次形式；数值示例不变'),
    (r'代价函数中?纳入哪些维度', 12,
     'C1 调研到各惩罚项的映射压成两句（3.3.2 节已有逐项说明），保留「含重点大医院」未单独建模的解释'),
    (r'这正是本研究的出发点', 6,
     '1.1.2 末尾新增一句：研究对象落到一家企业，而非给出行业通解（回应评委意见 1）'),
    (r'可检验的企业案例|verifiable company case', 7,
     '「弥补了国内文献……双重缺失」改为「为……衔接提供了一个可检验的企业案例」（回应意见 1）。'
     '中文摘要、英文摘要、7.2 创新点二共 3 处同一改法'),
    (r'^结论四', 8,
     '结论四：主题句改为先讲 L 公司内部价值；「整个行业范式迁移中的算力承载层」改为条件句并指向'
     ' 7.3 不足四，消除与不足四（缺少 POC 验证）的矛盾（回应意见 1）'),
    (r'本研究要解决的问题可以更精确地表述为|本章先以简练笔触回顾', 9,
     '3.4 小结：原末句「下一章将把这些调研判断整理为……」删除，改为下方新增的一段问题界定'
     '（输入、产出、硬性规则、业务目标、难点），并附模型与实证的分工说明（回应评委意见 2）'),
    (r'对 L 公司自身而言', 10,
     '6.2 开头新增一段 L 公司内部价值（差旅、业绩两条线）。数字均取自表 5-3、5.4 节和已引用的'
     ' Zoltners 和 Lorimer（2000），没有新增数据'),
    (r'讨论算法在 L 公司之外', 10, '6.2.1 首句加「在 L 公司之外」，与上一段衔接'),
    (r'某跨国药企|药企 SFE|PHARMACEUTICAL|L 公司|Company L|COMPANY L', 1, ''),
]

# 改动 2 中相对作者已看过的初稿做过修正的英文题注
EN_FIXED = {
    'Figure 4-1': '补译「流程图」',
    'Figure 4-4': '删去多余的冠词 the',
    'Figure 5-2': '补译「散点图」',
    'Figure 5-4': '补译「对比」',
    'Table 5-3': '补译「横向对比」',
    'Figure 6-1': 'Human–Algorithm 改为与英文摘要一致的 Human-Machine，并补译「算法落地的」',
}

_rev_id = [90000]


def rev(tag):
    _rev_id[0] += 1
    el = OxmlElement(tag)
    el.set(qn('w:id'), str(_rev_id[0]))
    el.set(qn('w:author'), AUTHOR)
    el.set(qn('w:date'), STAMP)
    return el


def ptext(p_el):
    return ''.join(t.text or '' for t in p_el.iter(qn('w:t')))


M_T = '{http://schemas.openxmlformats.org/officeDocument/2006/math}t'


def mtext(p_el):
    """段内公式（OMML）的文字。公式改动无法做成修订，只能靠比对它来发现并挂批注。"""
    return ''.join(t.text or '' for t in p_el.iter(M_T))


def text_runs(p_el):
    """段内含文字的 run 及其在段落文字中的起止偏移。"""
    out, pos = [], 0
    for r in p_el.iter(qn('w:r')):
        ts = r.findall(qn('w:t'))
        if not ts:
            continue
        s = ''.join(t.text or '' for t in ts)
        out.append((r, pos, pos + len(s)))
        pos += len(s)
    return out


def simple_runs(p_el):
    """每个文字 run 只含一个 w:t 且无 tab/换行，才能安全地按字符切分。"""
    for r, _, _ in text_runs(p_el):
        kids = [c.tag for c in r if c.tag != qn('w:rPr')]
        if kids.count(qn('w:t')) != 1 or len(kids) != 1:
            return False
    return True


def set_text(t, s):
    t.text = s
    t.set(XML_SPACE, 'preserve')


def split_at(p_el, cuts):
    """在给定字符偏移处切开 run，使每个切点都落在 run 边界上。"""
    for c in sorted(set(cuts)):
        for r, a, b in text_runs(p_el):
            if a < c < b:
                t = r.find(qn('w:t'))
                r2 = copy.deepcopy(r)
                s = t.text
                set_text(t, s[:c - a])
                set_text(r2.find(qn('w:t')), s[c - a:])
                r.addnext(r2)
                break


def ensure_mark_rpr(p_el):
    """段落标记的 rPr（pPr/rPr），插在 sectPr / pPrChange 之前。"""
    ppr = p_el.find(qn('w:pPr'))
    if ppr is None:
        ppr = OxmlElement('w:pPr')
        p_el.insert(0, ppr)
    rpr = ppr.find(qn('w:rPr'))
    if rpr is None:
        rpr = OxmlElement('w:rPr')
        tail = [c for c in ppr if c.tag in (qn('w:sectPr'), qn('w:pPrChange'))]
        if tail:
            tail[0].addprevious(rpr)
        else:
            ppr.append(rpr)
    return rpr


def mark_para(p_el, kind):
    """整段标为新增（kind='ins'）或删除（kind='del'），段落标记一并标记。"""
    for r in [r for r, _, _ in text_runs(p_el)] + \
            [r for r in p_el.iter(qn('w:r')) if r.find(qn('w:t')) is None]:
        if r.getparent().tag in (qn('w:ins'), qn('w:del')):
            continue
        w = rev('w:' + kind)
        r.addprevious(w)
        w.append(r)
        if kind == 'del':
            for t in r.findall(qn('w:t')):
                t.tag = qn('w:delText')
    mark = ensure_mark_rpr(p_el)
    change = mark.find(qn('w:rPrChange'))
    if change is not None:
        change.addprevious(rev('w:' + kind))
    else:
        mark.append(rev('w:' + kind))


def del_run(template_r, text):
    """构造一个删除 run：沿用相邻 run 的字符格式。"""
    r = OxmlElement('w:r')
    rpr = template_r.find(qn('w:rPr'))
    if rpr is not None:
        r.append(copy.deepcopy(rpr))
    dt = OxmlElement('w:delText')
    set_text(dt, text)
    r.append(dt)
    w = rev('w:del')
    w.append(r)
    return w


def word_diff(p_el, old, new):
    """段内逐词修订。返回 [(删, 增), ...] 供批注使用；段落结构复杂时返回 None。"""
    if not simple_runs(p_el):
        return None
    ot, nt = TOKEN.findall(old), TOKEN.findall(new)
    o_off = [0]
    for t in ot:
        o_off.append(o_off[-1] + len(t))
    n_off = [0]
    for t in nt:
        n_off.append(n_off[-1] + len(t))
    ops = [(tag, o_off[i1], o_off[i2], n_off[j1], n_off[j2]) for tag, i1, i2, j1, j2 in
           difflib.SequenceMatcher(None, ot, nt, autojunk=False).get_opcodes() if tag != 'equal']
    split_at(p_el, [x for _, _, _, j1, j2 in ops for x in (j1, j2)])
    pieces = []
    for tag, a1, a2, b1, b2 in reversed(ops):
        runs = text_runs(p_el)
        if tag in ('insert', 'replace'):
            group = None
            for r, a, b in runs:
                if b1 <= a and b <= b2:
                    if group is None or r.getprevious() is not group:
                        group = rev('w:ins')
                        r.addprevious(group)
                    group.append(r)
        if tag in ('delete', 'replace'):
            runs = text_runs(p_el)
            at = [r for r, a, _ in runs if a == b1]
            if at:
                anchor = at[0]
                if anchor.getparent().tag == qn('w:ins'):
                    anchor = anchor.getparent()
                anchor.addprevious(del_run(at[0], old[a1:a2]))
            elif runs:                     # 删在段末
                last = runs[-1][0]
                anchor = last.getparent() if last.getparent().tag == qn('w:ins') else last
                anchor.addnext(del_run(last, old[a1:a2]))
            # 段内只剩公式等非文字内容时无处挂删除线，改动仍记入批注
        pieces.append((old[a1:a2], new[b1:b2]))
    return list(reversed(pieces))


def _fmt_key(p_el):
    """段落格式 + 首个文字 run 的字符格式，用于判断格式是否真的变了。"""
    ppr = p_el.find(qn('w:pPr'))
    ppr = copy.deepcopy(ppr) if ppr is not None else OxmlElement('w:pPr')
    for c in list(ppr):
        if c.tag in (qn('w:rPr'), qn('w:sectPr'), qn('w:pPrChange')):
            ppr.remove(c)
    runs = text_runs(p_el)
    rpr = runs[0][0].find(qn('w:rPr')) if runs else None
    return ppr.xml + (rpr.xml if rpr is not None else '')


def format_change(p_new, p_old):
    """把改前稿的段落/字符格式记为 pPrChange / rPrChange。"""
    old_ppr = p_old.find(qn('w:pPr'))
    old_ppr = copy.deepcopy(old_ppr) if old_ppr is not None else OxmlElement('w:pPr')
    for c in list(old_ppr):
        if c.tag in (qn('w:rPr'), qn('w:sectPr'), qn('w:pPrChange')):
            old_ppr.remove(c)
    new_ppr = p_new.find(qn('w:pPr'))
    ch = rev('w:pPrChange')
    ch.append(old_ppr)
    new_ppr.append(ch)
    old_runs = text_runs(p_old)
    old_rpr = old_runs[0][0].find(qn('w:rPr')) if old_runs else None
    for r, _, _ in text_runs(p_new):
        if r.getparent().tag == qn('w:del'):
            continue
        rpr = r.find(qn('w:rPr'))
        if rpr is None:
            rpr = OxmlElement('w:rPr')
            r.insert(0, rpr)
        ch = rev('w:rPrChange')
        ch.append(copy.deepcopy(old_rpr) if old_rpr is not None else OxmlElement('w:rPr'))
        rpr.append(ch)


def align(olds, news, b_txt, a_txt):
    """replace 块内部按相似度做保序配对，其余为纯增/纯删。"""
    n, m = len(olds), len(news)
    dp = [[0.0] * (m + 1) for _ in range(n + 1)]
    bt = [[None] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        for j in range(m + 1):
            if i == j == 0:
                continue
            best, move = -1.0, None
            if i and dp[i - 1][j] > best:
                best, move = dp[i - 1][j], 'del'
            if j and dp[i][j - 1] > best:
                best, move = dp[i][j - 1], 'ins'
            if i and j:
                s = difflib.SequenceMatcher(None, b_txt[olds[i - 1]], a_txt[news[j - 1]],
                                            autojunk=False).ratio()
                if s >= 0.5 and dp[i - 1][j - 1] + s > best:
                    best, move = dp[i - 1][j - 1] + s, 'pair'
            dp[i][j], bt[i][j] = best, move
    out, i, j = [], n, m
    while i or j:
        mv = bt[i][j]
        if mv == 'pair':
            out.append(('pair', olds[i - 1], news[j - 1])); i -= 1; j -= 1
        elif mv == 'del':
            out.append(('del', olds[i - 1], None)); i -= 1
        else:
            out.append(('ins', None, news[j - 1])); j -= 1
    # 两个配对之间的纯删、纯增按「旧 1、新 1、旧 2、新 2」交替排，删掉的旧段紧贴在替代它的新段前面
    res, buf = [], []
    for ev in list(reversed(out)) + [None]:
        if ev is not None and ev[0] != 'pair':
            buf.append(ev)
            continue
        dels = [e for e in buf if e[0] == 'del']
        inss = [e for e in buf if e[0] == 'ins']
        for k in range(max(len(dels), len(inss))):
            res += dels[k:k + 1] + inss[k:k + 1]
        buf = []
        if ev is not None:
            res.append(ev)
    return res


def anchor_run(p):
    """批注锚点：优先新增文字，其次段内普通 run；避开删除 run（锚在删除里批注会跟着被隐藏）。"""
    runs = list(p._element.iter(qn('w:r')))
    for want in (qn('w:ins'), None):
        for r in runs:
            parent = r.getparent().tag
            if (want and parent == want) or (not want and parent not in (qn('w:ins'), qn('w:del'))):
                return Run(r, p)
    return Run(runs[0], p) if runs else None   # 只有公式、没有文字 run 时由调用方另找锚点


def figure_images(doc):
    """图号 → (图片 run, 图片二进制)。图号取图片段之后第一条中文图题。"""
    out, pending = {}, None
    for p in doc.paragraphs:
        blips = p._element.findall('.//' + qn('a:blip'))
        if blips:
            rid = blips[0].get(qn('r:embed'))
            if rid not in doc.part.related_parts:   # 从旧稿搬来的已删图片段，关系不在新稿里
                continue
            run = next(r for r in p._element.iter(qn('w:r')) if r.find('.//' + qn('a:blip')) is not None)
            pending = (Run(run, p), doc.part.related_parts[rid].blob)
            continue
        m = CN_CAP.match(p.text.strip())
        if m and pending and m.group(1) == '图':
            out[m.group(2)] = pending
            pending = None
    return out


def header_texts(doc):
    out = []
    for s in doc.sections:
        t = ' '.join(p.text for p in s.header.paragraphs).strip()
        out.append(t)
    return out


# 评阅意见修改轮（REVIEW_ROUND=2）：旧规则是前几轮的专用说明，不再套用
ROUND2 = os.environ.get('REVIEW_ROUND') == '2'
NUM_LABEL = re.compile(r'^\s*\d+(?:-\d+)?\s*$')


def is_renumber(pieces):
    """段内改动只有图表编号（或编号旁的空格）时，归为机械改动。"""
    return bool(pieces) and all((not o.strip() or NUM_LABEL.match(o)) and (not n.strip() or NUM_LABEL.match(n))
                                and (o.strip() or n.strip()) for o, n in pieces)


def classify(old, new):
    if ROUND2:
        return 99, ''
    for pat, num, note in RULES:
        if re.search(pat, old) or re.search(pat, new):
            return num, note
    return 99, '未预期的改动，请重点看'


def short(s, n=30):
    return s if len(s) <= n else s[:n] + '…'


def section_labels(paras):
    """每段所属的最近一级标题编号，供整组批注列出位置。"""
    out, cur = [], '封面'
    for p in paras:
        t = p.text.strip()
        if t and p.style is not None and p.style.name.startswith('Heading'):
            m = re.match(r'(\d+(?:\.\d+)*)\s', t) or re.match(r'(第.章)', t)
            cur = m.group(1) if m else t[:10]
        out.append(cur)
    return out


def main():
    before_path, after_path, out_path = sys.argv[1:4]
    before, after = Document(before_path), Document(after_path)
    b_paras, a_paras = before.paragraphs, after.paragraphs
    b_txt = [ptext(p._element).strip() for p in b_paras]
    a_txt = [ptext(p._element).strip() for p in a_paras]
    loc = section_labels(a_paras)
    body_start = next(j for j, p in enumerate(a_paras) if p.style.name.startswith('Heading')
                      and p.text.strip().startswith(('第一章', '第 1 章')))

    # ── 1. 段落对齐 ────────────────────────────────────────────────────
    events = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(
            None, b_txt, a_txt, autojunk=False).get_opcodes():
        if tag == 'equal':
            events += [('equal', i1 + k, j1 + k) for k in range(i2 - i1)]
        else:
            events += align(list(range(i1, i2)), list(range(j1, j2)), b_txt, a_txt)
    old_of = {j: i for kind, i, j in events if kind in ('equal', 'pair')}

    # ── 2. 文字改动：打修订标记，并记下每处改动的归类 ────────────────────
    records = []           # dict(num, detail, anchor, desc, pieces, j)
    next_new, nxt = {}, None
    for kind, i, j in reversed(events):
        if j is not None:
            nxt = j
        elif kind == 'del':
            next_new[i] = nxt
    unexpected = []
    for kind, i, j in events:
        if kind == 'equal':
            mb, ma = mtext(b_paras[i]._element), mtext(a_paras[j]._element)
            if mb != ma:                  # 文字未变、公式变了
                p = a_paras[j]
                num, note = classify(b_txt[i] + mb, a_txt[j] + ma)
                has_run = next(p._element.iter(qn('w:r')), None) is not None
                records.append(dict(num=num, detail=True, anchor=anchor_run(p) if has_run else None,
                                    desc=note or '段内公式有改动', pieces=[], j=j))
                if num == 99:
                    unexpected.append('公式改动：' + short(ma, 60))
            continue
        if kind == 'pair':
            p = a_paras[j]
            # 用未去空格的原文比对：段首若是公式，紧随的文字常带前导空格，去掉会让偏移整体错位
            pieces = word_diff(p._element, ptext(b_paras[i]._element), ptext(p._element))
            if pieces is None:            # 结构复杂，退回整段替换
                d = copy.deepcopy(b_paras[i]._element)
                mark_para(d, 'del')
                p._element.addprevious(d)
                mark_para(p._element, 'ins')
                pieces = [(b_txt[i], a_txt[j])]
            diff = '；'.join(f'删「{short(o)}」→ 增「{short(n)}」' if o and n else
                            (f'删「{short(o)}」' if o else f'增「{short(n)}」') for o, n in pieces)
            num, note = classify(b_txt[i], a_txt[j])
            detail = num != 1 or j < body_start or '以下简称' in a_txt[j] \
                or bool(CN_CAP.match(a_txt[j]))
            if ROUND2 and is_renumber(pieces):
                num, note, detail = 1, '图表编号改为按章编号（图 4-1、表 5-2），正文引用与英文题注同步', False
            records.append(dict(num=num, detail=detail, anchor=anchor_run(p),
                                desc=note or diff, pieces=pieces, j=j))
            if num == 99:
                unexpected.append(diff)
        elif kind == 'ins':
            p = a_paras[j]
            mark_para(p._element, 'ins')
            if next(p._element.iter(qn('w:r')), None) is None:
                continue
            m = EN_CAP.match(a_txt[j])
            if m:
                fix = EN_FIXED.get(f'{m.group(1)} {m.group(2)}')
                cn = '图' if m.group(1) == 'Figure' else '表'
                desc = f'英文题注（对应「{cn} {m.group(2)}」）相对你看过的初稿有修正：{fix}' if fix else ''
                records.append(dict(num=2, detail=bool(fix), anchor=anchor_run(p),
                                    desc=desc, pieces=[], j=j))
            else:
                num, note = classify('', a_txt[j])
                records.append(dict(num=num, detail=True, anchor=anchor_run(p),
                                    desc=note or f'新增一段：{short(a_txt[j])}', pieces=[], j=j))
                if num == 99:
                    unexpected.append('新增整段：' + short(a_txt[j], 60))
        elif kind == 'del':
            d = copy.deepcopy(b_paras[i]._element)
            for tag in ('w:bookmarkStart', 'w:bookmarkEnd'):
                for el in d.findall('.//' + qn(tag)):
                    el.getparent().remove(el)
            mark_para(d, 'del')
            j2 = next_new.get(i)
            if j2 is not None:
                a_paras[j2]._element.addprevious(d)
            else:
                a_paras[-1]._element.addnext(d)
            num, note = classify(b_txt[i], '')
            # 排在其后新增段之前，便于与之合并成一条批注；锚点不放在删除文字里
            records.append(dict(num=num, detail=True, anchor=None,
                                desc=note or f'删除一段：{short(b_txt[i])}', pieces=[],
                                j=(j2 if j2 is not None else len(a_paras)) - 0.5))
            if num == 99:
                unexpected.append('删除整段：' + short(b_txt[i], 60))

    # ── 2b. 表格（doc.paragraphs 不含表格）：先按行对齐，增删整行标为修订，其余逐格比对 ──
    idx_of = {p._element: j for j, p in enumerate(a_paras)}

    def row_text(tr):
        return '｜'.join(ptext(tc).strip() for tc in tr.iter(qn('w:tc')))

    def mark_row(tr, kind):
        for para_el in tr.iter(qn('w:p')):
            mark_para(para_el, kind)
        trpr = tr.find(qn('w:trPr'))
        if trpr is None:
            trpr = OxmlElement('w:trPr')
            tr.insert(0, trpr)
        trpr.append(rev('w:' + kind))

    def cell_diff(eb, ea, j):
        ob, oa = ptext(eb).strip(), ptext(ea).strip()
        if ob == oa:
            return
        para = Paragraph(ea, after._body)
        pieces = word_diff(ea, ptext(eb), ptext(ea)) or []
        num, note = classify(ob, oa)
        diff = '；'.join(f'删「{short(o)}」→ 增「{short(n)}」' if o and n else
                        (f'删「{short(o)}」' if o else f'增「{short(n)}」') for o, n in pieces)
        records.append(dict(num=num, detail=True, anchor=anchor_run(para),
                            desc=note or diff or '表格内文字有改动', pieces=pieces, j=j))
        if num == 99:
            unexpected.append('表格改动：' + (diff or short(oa, 60)))

    # 按表头配对新旧表格：中间插入或删除整张表时，不会把后面的表错位比对
    def head(t):
        rows = t._tbl.findall(qn('w:tr'))
        return row_text(rows[0]) if rows else ''
    pairs = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(
            None, [head(t) for t in before.tables], [head(t) for t in after.tables],
            autojunk=False).get_opcodes():
        if tag == 'equal' or (tag == 'replace' and i2 - i1 == j2 - j1):
            pairs += list(zip(before.tables[i1:i2], after.tables[j1:j2]))
            continue
        for ta in after.tables[j1:j2]:             # 整张新增的表：所有行标为插入
            for a_tr in ta._tbl.findall(qn('w:tr')):
                mark_row(a_tr, 'ins')
            first = next(ta._tbl.iter(qn('w:p')))
            records.append(dict(num=99, detail=True, anchor=anchor_run(Paragraph(first, after._body)),
                                desc=f'新增表格：{short(head(ta))}', pieces=[], j=idx_of.get(ta._tbl.getprevious(), 0) + 0.5))
        for tb in before.tables[i1:i2]:
            unexpected.append('整张表被删除：' + short(head(tb), 40))

    for tb, ta in pairs:
        prev = ta._tbl.getprevious()
        while prev is not None and prev not in idx_of:
            prev = prev.getprevious()
        j = idx_of.get(prev, 0) + 0.5              # 排在表格前一段之后
        rb, ra = tb._tbl.findall(qn('w:tr')), ta._tbl.findall(qn('w:tr'))
        tb_txt, ta_txt = [row_text(r) for r in rb], [row_text(r) for r in ra]
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(
                None, tb_txt, ta_txt, autojunk=False).get_opcodes():
            if tag == 'equal':
                continue
            if tag == 'replace' and i2 - i1 == j2 - j1:
                for b_tr, a_tr in zip(rb[i1:i2], ra[j1:j2]):
                    pb, pa = list(b_tr.iter(qn('w:p'))), list(a_tr.iter(qn('w:p')))
                    if len(pb) != len(pa):
                        unexpected.append('表格行结构有变化，未逐格比对：' + short(row_text(a_tr), 20))
                        continue
                    for eb, ea in zip(pb, pa):
                        cell_diff(eb, ea, j)
                continue
            for b_tr in rb[i1:i2]:                 # 删除的行：复制到新表对应位置
                d = copy.deepcopy(b_tr)
                mark_row(d, 'del')
                (ra[j1].addprevious(d) if j1 < len(ra) else ra[-1].addnext(d))
                num, note = classify(row_text(b_tr), '')
                records.append(dict(num=num, detail=True, anchor=None,
                                    desc=note or f'表格删除一行：{short(row_text(b_tr))}', pieces=[], j=j))
                if num == 99:
                    unexpected.append('表格删行：' + short(row_text(b_tr), 60))
            for a_tr in ra[j1:j2]:                 # 新增的行
                mark_row(a_tr, 'ins')
                first = next(a_tr.iter(qn('w:p')))
                num, note = classify('', row_text(a_tr))
                records.append(dict(num=num, detail=True, anchor=anchor_run(Paragraph(first, after._body)),
                                    desc=note or f'表格新增一行：{short(row_text(a_tr))}', pieces=[], j=j))
                if num == 99:
                    unexpected.append('表格增行：' + short(row_text(a_tr), 60))

    def nearest_anchor(j):
        """公式段落没有文字 run，批注改挂在前面最近的正文段上。"""
        for k in range(int(j), -1, -1):
            if next(a_paras[k]._element.iter(qn('w:r')), None) is not None:
                return anchor_run(a_paras[k])

    comments = []          # (锚点 Run, 批注文字)

    # ── 3. 细看：每处一条；同一编号且相邻的段落合并（如 3.4「删末句 + 新增一段」）──
    merged = []
    for r in sorted((r for r in records if r['detail']), key=lambda r: r['j']):
        last = merged[-1] if merged else None
        if last and r['num'] >= 6 and last['num'] == r['num'] and r['j'] - last['j'] <= 1 \
                and r['desc'] == last['desc']:
            if r['anchor'] is not None:                  # 锚在后一段的新增文字上
                last['anchor'] = r['anchor']
            last['j'] = r['j']
            continue
        merged.append(dict(r))
    for r in merged:
        if r['anchor'] is None:
            r['anchor'] = nearest_anchor(r['j'])
    total = {}
    for r in merged:
        total[r['num']] = total.get(r['num'], 0) + 1
    seen = {}
    for r in sorted(merged, key=lambda r: (r['num'], r['j'])):
        n = r['num']
        seen[n] = seen.get(n, 0) + 1
        tag = f'{n}-{seen[n]}' if total[n] > 1 else f'{n}'
        comments.append((r['anchor'], f'【改动 {tag}｜细看】{r["desc"]}'))

    # ── 4. 整组：机械重复的改动只挂一条，列出全部位置 ────────────────────
    groups = {}
    for r in records:
        if not r['detail']:
            groups.setdefault(r['num'], []).append(r)
    for n, rs in sorted(groups.items()):
        locs = '、'.join(dict.fromkeys(loc[int(r['j'])] for r in rs))
        if n == 1:
            what = '；'.join(dict.fromkeys(f'「{o.strip()}」→「{w.strip()}」'
                                          for r in rs for o, w in r['pieces']))
            text = (f'【改动 1｜整组 {len(rs)} 处，可一并确认】同一替换 {what}，与标「细看」的几处是同一种改法。'
                    f'位置：{locs}')
        elif n == 2:
            n_fix = sum(1 for r in records if r['num'] == 2 and r['detail'])
            text = (f'【改动 2｜整组 {len(rs)} 条，可一并确认】英文题注，与你看过的初稿一致'
                    f'（另有 {n_fix} 条相对初稿有修正，单独标「细看」）。')
        else:
            text = f'【改动 {n}｜整组 {len(rs)} 处】' + '；'.join(dict.fromkeys(r['desc'] for r in rs))
        comments.append((rs[0]['anchor'], text))

    # ── 5. 格式改动：题注排版（改动 3）、Abstract 分页（改动 4）───────────
    first_caption, n_fmt = None, 0
    for j, t in enumerate(a_txt):
        if not CN_CAP.match(t) or len(t) > 120 or '。' in t or j not in old_of:
            continue
        if _fmt_key(a_paras[j]._element) == _fmt_key(b_paras[old_of[j]]._element):
            continue
        format_change(a_paras[j]._element, b_paras[old_of[j]]._element)
        n_fmt += 1
        first_caption = first_caption or a_paras[j]
    n_en = sum(1 for r in records if r['num'] == 2)
    if first_caption is not None:
        comments.append((anchor_run(first_caption),
                         f'【改动 3｜整组 {n_fmt + n_en} 条，可一并确认】全文 {n_fmt} 条中文题注 + {n_en} 条英文题注：'
                         '统一为五号、居中；中文楷体、英文 Times New Roman；去掉图题从模板继承的斜体；'
                         '表题与表格、中英文图题保持同页。每条中文题注在修订里显示为「已设置格式」。'
                         '依据：安泰格式样本「图题/表题五号楷体居中，必须中英文对照」。'))
    for j, t in enumerate(a_txt):
        if t == 'Abstract' and j in old_of:
            if _fmt_key(a_paras[j]._element) == _fmt_key(b_paras[old_of[j]]._element):
                break
            format_change(a_paras[j]._element, b_paras[old_of[j]]._element)
            comments.append((anchor_run(a_paras[j]),
                             '【改动 4】Abstract 另起一页，依据《评阅稿格式要求》第 4 条（中英文摘要各另起一页）。'
                             '原稿英文摘要紧接在中文关键词之后，没有分页。'))
            break

    # ── 6. 图片替换（改动 5）：整组一条，挂在第一张图上 ──────────────────
    b_imgs, a_imgs = figure_images(before), figure_images(after)
    changed = sorted((k for k in a_imgs if k in b_imgs and a_imgs[k][1] != b_imgs[k][1]),
                     key=lambda k: tuple(int(x) for x in k.split('-')))
    for k in [k for k in changed if k in REDRAWN]:      # 重画的图：逐张说明
        num, note = REDRAWN[k]
        comments.append((a_imgs[k][0], f'【改动 {num}｜细看】图 {k} 重画：{note}（图片改动无法显示为修订，请直接看图）'))
    changed = [k for k in changed if k not in REDRAWN]
    if changed:
        both = [k for k in changed if BAKED.get(k) == '中+英']
        notes = ''.join(f'图 {k}：{BAKED_NOTE[k]}' for k in changed if k in BAKED_NOTE)
        comments.append((a_imgs[changed[0]][0],
                         f'【改动 5｜整组 {len(changed)} 张，可一并确认】裁掉图片底部烧录的旧题注'
                         f'（与下方正文题注重复），图形主体未改动。涉及：图 {"、".join(changed)}。'
                         f'其中图 {"、".join(both)} 图内还带英文题注，不裁会与新加的英文题注重复。{notes}'))

    # ── 7. 页眉：不在正文流中，无法显示修订，并入第一条题目批注 ────────────
    hb, ha = header_texts(before), header_texts(after)
    n_hdr = sum(1 for x, y in zip(hb, ha) if x != y)
    for k, (run, text) in enumerate(comments):
        if n_hdr and text.startswith('【改动 1-1｜细看】'):
            comments[k] = (run, text + f'；另有 {n_hdr} 个节的页眉同步改为新题目'
                                       '（页眉不在正文流中，Word 无法显示为修订）')
            break

    for run, text in comments:
        after.add_comment(run, text=text, author=AUTHOR, initials=INITIALS)
    after.save(out_path)

    print(f'审阅版已生成：{out_path}')
    print(f'批注共 {len(comments)} 条：')
    for _, text in sorted(comments, key=lambda c: c[1]):
        print('   ', short(text, 70))
    if unexpected:
        print('⚠️ 未预期的改动：')
        for u in unexpected:
            print('   ', u)


if __name__ == '__main__':
    main()
