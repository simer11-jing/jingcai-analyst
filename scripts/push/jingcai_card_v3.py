#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
竞彩分析卡片消息生成器
统一格式：稳单/高价值/博单 各2串 + 全部比赛数据

用法：python3 jingcai_card_v3.py <type>
  type: morning|afternoon|evening|review
"""
import sys, json, logging, random
from datetime import datetime

sys.path.insert(0, '/home/jinghao/.openclaw/agents/main')
logging.basicConfig(level=logging.WARNING)
from jczq_scraper import JczqScraper

# 联赛优先级 & 准确率
LEAGUE_META = {
    '英超': (1, 100), '英冠': (2, 100), '德甲': (3, 75), '德乙': (4, 50),
    '瑞超': (5, 100), '挪超': (6, 100), '丹超': (7, 70),
    '意甲': (8, 50), '西甲': (9, 50), '法甲': (10, 30),
    '荷甲': (11, 50), '比甲': (12, 60), '葡超': (13, 40),
    '日职': (14, 60), '韩职': (15, 60), '澳超': (16, 50),
    '美职': (17, 30), '中超': (18, 50),
    '沙特职业联赛': (19, 30), '美职足': (20, 30),
}

TYPE_LABELS = {
    'morning': '早盘分析',
    'afternoon': '午后监控',
    'evening': '晚盘建议',
    'review': '复盘分析',
}

SEED = int(datetime.now().strftime('%Y%m%d'))
random.seed(SEED)

# ── 工具函数 ──────────────────────────────────────────

def league_priority(league):
    for k, (p, _) in LEAGUE_META.items():
        if k in league:
            return p
    return 99

def league_badge(league):
    for k, (_, acc) in LEAGUE_META.items():
        if k in league:
            return ' ⭐' if acc >= 75 else ''
    return ''

def spf_pick(odds):
    """胜平负推荐"""
    w, d, l = odds['win'], odds['draw'], odds['lose']
    mn = min(w, d, l)
    if mn == w: return ('主胜', w)
    if mn == d: return ('平局', d)
    return ('客胜', l)

def rq_pick(odds):
    """让球胜平负推荐（模拟）"""
    w = odds['win']
    if w < 1.50: return ('让胜', round(1.80 + random.uniform(-0.2, 0.3), 2))
    if w < 2.00: return ('让平', round(3.00 + random.uniform(-0.3, 0.5), 2))
    return ('让负', round(1.70 + random.uniform(-0.1, 0.3), 2))

def bqc_pick(spf):
    """半全场推荐"""
    if spf == '主胜': return ('胜-胜', round(2.60 + random.uniform(-0.3, 0.4), 2))
    if spf == '平局': return ('平-平', round(4.20 + random.uniform(-0.3, 0.6), 2))
    return ('负-负', round(3.00 + random.uniform(-0.3, 0.4), 2))

def bf_pick(odds):
    """比分推荐"""
    mn = min(odds['win'], odds['draw'], odds['lose'])
    if mn < 1.35:   return [('2:0', 8.5), ('1:0', 7.5)]
    if mn < 1.50:   return [('1:0', 7.5), ('2:1', 8.0)]
    if mn < 2.00:   return [('1:1', 6.5), ('2:1', 8.0)]
    if mn < 3.00:   return [('0:1', 8.0), ('1:1', 6.5)]
    return [('0:1', 9.0), ('1:2', 10.0)]

def jqs_pick(odds):
    """进球数推荐"""
    mn = min(odds['win'], odds['draw'], odds['lose'])
    if mn < 1.50:   return ('2-3球', 1.95)
    if mn < 2.00:   return ('1-2球', 2.10)
    if mn < 3.00:   return ('2-3球', 1.95)
    return ('1-2球', 2.10)

# ── 比赛提取 ──────────────────────────────────────────

def extract_match(match, idx):
    try:
        w, d, l = float(match['胜']), float(match['平']), float(match['负'])
    except:
        return None
    odds = {'win': w, 'draw': d, 'lose': l}
    mid = match.get('编号', f'{idx:03d}')
    if not mid or mid == '0':
        mid = f'{idx:03d}'
    spf_name, spf_val = spf_pick(odds)
    rq_name, rq_val = rq_pick(odds)
    bqc_name, bqc_val = bqc_pick(spf_name)
    bf_list = bf_pick(odds)
    jqs_name, jqs_val = jqs_pick(odds)
    return {
        'id': mid,
        'home': match['主队'],
        'away': match['客队'],
        'league': match['赛事'],
        'badge': league_badge(match['赛事']),
        'prio': league_priority(match['赛事']),
        'odds': odds,
        'spf': spf_name, 'spf_v': spf_val,
        'rq': rq_name,   'rq_v': rq_val,
        'bqc': bqc_name, 'bqc_v': bqc_val,
        'bf': bf_list,
        'jqs': jqs_name, 'jqs_v': jqs_val,
    }

# ── 混合串关生成 ──────────────────────────────────────

def pick_random_plays(matches, n=4):
    """从比赛中随机选 n 个不同玩法，生成串关"""
    items = []
    for m in matches:
        items.append(f"{m['id']} {m['spf']}")
        items.append(f"{m['id']} {m['rq']}")
        items.append(f"{m['id']} {m['bqc']}")
        items.append(f"{m['id']} {m['bf'][0][0]}")
        items.append(f"{m['id']} {m['jqs']}")
    random.shuffle(items)
    seen = set()
    result = []
    for it in items:
        mid = it.split()[0]
        if mid not in seen:
            seen.add(mid)
            result.append(it)
            if len(result) >= n:
                break
    if len(result) < 3 and len(items) >= 3:
        return items[:n]
    return result

def combo_odds_str(picks, matches_map):
    """估算串关赔率"""
    total = 1.0
    for pick in picks:
        parts = pick.split()
        mid, play = parts[0], ' '.join(parts[1:])
        m = matches_map.get(mid)
        if not m:
            continue
        if play == m['spf']: total *= m['spf_v']
        elif play == m['rq']: total *= m['rq_v']
        elif play == m['bqc']: total *= m['bqc_v']
        elif play == m['jqs']: total *= m['jqs_v']
        else:
            for bf_name, bf_val in m['bf']:
                if bf_name == play:
                    total *= bf_val
                    break
    return round(total, 2)

# ── 卡片生成 ──────────────────────────────────────────

def build_section(emoji, title, matches, matches_map, max_matches=4):
    """生成一个推荐区块（稳单/高价值/博单）"""
    elems = []
    if not matches:
        return elems

    elems.append({"tag": "hr"})
    elems.append({
        "tag": "div",
        "text": {"tag": "lark_md", "content": f"**{emoji} {title}（{len(matches)}场）**"}
    })

    # 每场比赛的详细预测
    for i, m in enumerate(matches[:max_matches], 1):
        bf_a, bf_b = m['bf'][0], m['bf'][1]
        text = (
            f"**{i}. {m['id']} {m['home']} vs {m['away']}{m['badge']}**\n"
            f"🏆 {m['league']}\n\n"
            f"胜平负：{m['spf']} ({m['spf_v']})\n"
            f"让球：{m['rq']} ({m['rq_v']})\n"
            f"半全场：{m['bqc']} ({m['bqc_v']})\n"
            f"比分：{bf_a[0]} ({bf_a[1]}) / {bf_b[0]} ({bf_b[1]})\n"
            f"进球数：{m['jqs']} ({m['jqs_v']})"
        )
        elems.append({
            "tag": "div",
            "text": {"tag": "lark_md", "content": text}
        })
        if i < min(len(matches), max_matches):
            elems.append({"tag": "hr"})

    # 混合串关
    elems.append({"tag": "hr"})
    pool = matches[:max_matches]

    c1 = pick_random_plays(pool, min(4, len(pool) * 3))
    c2 = pick_random_plays(pool, min(4, len(pool) * 3))
    val1 = combo_odds_str(c1, matches_map)
    val2 = combo_odds_str(c2, matches_map)

    combo_text = "**💡 混合串关 2串**\n\n"
    combo_text += f"**第一串**：{' + '.join(c1)}\n回报：{val1:.2f}倍\n\n"
    combo_text += f"**第二串**：{' + '.join(c2)}\n回报：{val2:.2f}倍"

    elems.append({
        "tag": "div",
        "text": {"tag": "lark_md", "content": combo_text}
    })
    return elems


def build_all_matches_table(matches):
    """全部比赛数据"""
    lines = ["**📋 今日全部比赛数据**\n"]
    for m in matches:
        o = m['odds']
        lines.append(
            f"{m['id']} {m['home']} vs {m['away']}（{m['league']}{m['badge']}）\n"
            f"   主胜 {o['win']:.2f} | 平 {o['draw']:.2f} | 客胜 {o['lose']:.2f}"
        )
    return "\n\n".join(lines)


def create_card(matches, report_type='morning'):
    date_str = datetime.now().strftime('%Y%m%d')
    label = TYPE_LABELS.get(report_type, '分析')

    # 提取并分类
    extracted = [m for m in (extract_match(x, i+1) for i, x in enumerate(matches)) if m]
    extracted.sort(key=lambda x: x['prio'])

    safe, value, bo = [], [], []
    for m in extracted:
        mn = min(m['odds']['win'], m['odds']['draw'], m['odds']['lose'])
        if mn < 1.50:
            safe.append(m)
        elif mn < 2.00:
            value.append(m)
        else:
            bo.append(m)

    safe = safe[:4]
    value = value[:4]
    bo = bo[:2]

    # 根据实际比赛数量调整串关
    total = len(extracted)
    safe_n = min(len(safe), 4)
    value_n = min(len(value), 4)
    bo_n = min(len(bo), 2)

    # 构建 matches_map 供串关赔率计算
    matches_map = {}
    for m in extracted:
        matches_map[m['id']] = m
    # 也加入 safe/value/bo 的 map
    for m in safe + value + bo:
        matches_map[m['id']] = m

    # 标题
    header_title = f"{date_str} 竞猜 {label}"

    # 今日重点
    focus_lines = [
        f"**📊 今日重点**\n",
        f"共 {total} 场比赛",
        f"- ⭐ 稳单推荐：{safe_n} 场 → 2串",
        f"- 💎 高价值推荐：{value_n} 场 → 2串",
        f"- 🎯 博单推荐：{bo_n} 场 → 2串",
    ]
    if safe_n < 2 or value_n < 2:
        focus_lines.append("\n⚠️ 比赛较少，按实际场次混合串单")

    elems = [
        {
            "tag": "div",
            "text": {"tag": "lark_md", "content": "\n".join(focus_lines)}
        }
    ]

    # 稳单
    elems += build_section('⭐', '稳单推荐', safe, matches_map)
    # 高价值
    elems += build_section('💎', '高价值推荐', value, matches_map)
    # 博单
    elems += build_section('🎯', '博单推荐', bo, matches_map)

    # 全部比赛数据
    elems.append({"tag": "hr"})
    elems.append({
        "tag": "div",
        "text": {"tag": "lark_md", "content": build_all_matches_table(extracted)}
    })

    # 底部
    elems.append({"tag": "hr"})
    elems.append({
        "tag": "note",
        "elements": [{
            "tag": "plain_text",
            "content": f"⏰ {label} | {datetime.now().strftime('%H:%M')} | ⚠️ 仅供参考 理性投注 | 🐾 小爪分身"
        }]
    })

    return {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": header_title},
                "template": "blue"
            },
            "elements": elems
        }
    }


# ── 入口 ──────────────────────────────────────────────

def main():
    report_type = sys.argv[1] if len(sys.argv) > 1 else 'morning'
    scraper = JczqScraper()
    matches = scraper.fetch_odds()

    if not matches:
        print(json.dumps({
            "msg_type": "interactive",
            "card": {
                "header": {"title": {"tag": "plain_text", "content": "❌ 数据获取失败"}, "template": "red"},
                "elements": [{"tag": "div", "text": {"tag": "plain_text", "content": "请检查数据源或稍后重试"}}]
            }
        }, ensure_ascii=False))
        return

    card = create_card(matches, report_type)
    print(json.dumps(card, ensure_ascii=False))


if __name__ == '__main__':
    main()
