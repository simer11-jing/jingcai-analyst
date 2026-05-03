#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
竞彩临场赔率监控 (Python版)
替代 jingcai-realtime-monitor.js（Playwright 已被反爬拦截）
使用 JczqScraper (requests) 获取赔率，对比历史数据，检测异常变化
"""

import json
import os
import sys
from datetime import datetime
from typing import List, Dict, Optional, Tuple

# 添加当前目录到 path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from jczq_scraper import JczqScraper

# === 配置 ===
ODDS_HISTORY_DIR = os.path.expanduser('~/.openclaw/workspace/self-improving/jingcai/odds-history')

# 通用阈值
ALERT_THRESHOLD_UP = 0.15    # 上涨15% = 警告
ALERT_THRESHOLD_DOWN = -0.10  # 下跌10% = 主队强势
CRITICAL_THRESHOLD = 0.30     # 上涨30% = 严重，避开

# 联赛专属阈值
LEAGUE_ALERT_THRESHOLD = {
    '英超': 0.18, '意甲': 0.18, '德甲': 0.18, '西甲': 0.18,
    '法甲': 0.12, '葡超': 0.12, '美职': 0.10, '澳超': 0.15,
    'J联赛': 0.12, 'K联赛': 0.12, '瑞典超': 0.15, '挪超': 0.15,
    '英冠': 0.12, '亚冠': 0.10, '欧冠': 0.18, '欧联': 0.15,
}

# 临场分析窗口（距开赛分钟数）
WINDOW_MIN = 30
WINDOW_MAX = 180

# 历史最大保留条数
MAX_HISTORY = 10


def ensure_dir(path: str):
    os.makedirs(path, exist_ok=True)


def get_today_str() -> str:
    return datetime.now().strftime('%Y-%m-%d')


def load_odds_history(match_key: str) -> List[Dict]:
    fpath = os.path.join(ODDS_HISTORY_DIR, f'{match_key}.json')
    if os.path.exists(fpath):
        with open(fpath, 'r', encoding='utf-8') as f:
            return json.load(f)
    return []


def save_odds_history(match_key: str, history: List[Dict]):
    ensure_dir(ODDS_HISTORY_DIR)
    fpath = os.path.join(ODDS_HISTORY_DIR, f'{match_key}.json')
    with open(fpath, 'w', encoding='utf-8') as f:
        json.dump(history, f, ensure_ascii=False, indent=2)


def parse_match_time(time_str: str) -> Optional[datetime]:
    """解析比赛时间，返回今天的 datetime。格式: '04-21 02:45' 或 '02:45'"""
    now = datetime.now()
    try:
        if '-' in time_str and ' ' in time_str:
            # "04-21 02:45"
            dt = datetime.strptime(time_str.strip(), '%m-%d %H:%M')
            return dt.replace(year=now.year)
        else:
            # "02:45"
            dt = datetime.strptime(time_str.strip(), '%H:%M')
            return dt.replace(year=now.year, month=now.month, day=now.day)
    except ValueError:
        return None


def analyze_odds_change(
    current_odds: List[float],
    history: List[Dict]
) -> Optional[Dict]:
    """对比当前赔率和上次赔率，返回变化分析"""
    if len(history) < 1:
        return None

    last = history[-1]
    last_odds = last['odds']
    if isinstance(last_odds[0], str):
        last_odds = [float(x) for x in last_odds]

    if len(last_odds) < 3 or len(current_odds) < 3:
        return None

    changes = {
        'h': (current_odds[0] - last_odds[0]) / last_odds[0] if last_odds[0] > 0 else 0,
        'd': (current_odds[1] - last_odds[1]) / last_odds[1] if last_odds[1] > 0 else 0,
        'a': (current_odds[2] - last_odds[2]) / last_odds[2] if last_odds[2] > 0 else 0,
    }

    max_change = max(abs(changes['h']), abs(changes['d']), abs(changes['a']))
    direction = '主胜涨' if changes['h'] > 0.05 else ('客胜涨' if changes['a'] > 0.05 else '稳定')

    return {
        'changes': changes,
        'max_change': max_change,
        'direction': direction,
        'last_odds': last_odds,
    }


def format_alert(match: Dict, alert_type: str, analysis: Dict, recommendation: str) -> str:
    """格式化告警消息"""
    league = match.get('赛事', '')
    home = match.get('主队', '')
    away = match.get('客队', '')
    time_ = match.get('时间', '')
    seq = match.get('序号', '')
    ch = analysis['changes']

    return (
        f"🚨 【临场赔率警报】\n"
        f"{league} {seq} {home} vs {away}\n"
        f"时间: {time_}\n"
        f"变化: 胜{ch['h']*100:+.1f}% | 平{ch['d']*100:+.1f}% | 负{ch['a']*100:+.1f}%\n"
        f"建议: {recommendation}\n"
        f"理性投注，量力而行 ⚠️"
    )


def main():
    scraper = JczqScraper()
    today = get_today_str()
    now = datetime.now()

    print(f"=== 临场赔率监控 (Python) - {now.isoformat()} ===")

    # 获取当前赔率
    print("抓取赔率数据...")
    try:
        matches = scraper.fetch_odds()
    except Exception as e:
        print(f"❌ 抓取失败: {e}")
        return
    print(f"当前比赛数: {len(matches)}")

    if not matches:
        print("无比赛数据")
        return

    alerts = []

    for match in matches:
        seq = match.get('序号', '')
        if not seq:
            continue

        match_key = f"{today}_{seq}"
        history = load_odds_history(match_key)

        # 当前赔率（胜平负）
        try:
            current_odds = [float(match.get('胜', 0)), float(match.get('平', 0)), float(match.get('负', 0))]
        except (ValueError, TypeError):
            continue

        if any(o <= 1.0 for o in current_odds):
            continue

        # 计算距开赛分钟数
        time_str = match.get('时间', '')
        match_dt = parse_match_time(time_str)
        minutes_to_start = None
        if match_dt:
            delta = match_dt - now
            minutes_to_start = int(delta.total_seconds() / 60)

        # 记录当前赔率到历史
        entry = {
            'time': now.isoformat(),
            'odds': [f"{o:.2f}" for o in current_odds],
        }
        if minutes_to_start is not None:
            entry['minutesToStart'] = minutes_to_start

        history.append(entry)
        if len(history) > MAX_HISTORY:
            history = history[-MAX_HISTORY:]

        save_odds_history(match_key, history)

        # 只分析临场窗口内的比赛
        if minutes_to_start is None or minutes_to_start > WINDOW_MAX or minutes_to_start < WINDOW_MIN:
            if minutes_to_start is not None and 0 <= minutes_to_start <= WINDOW_MIN:
                print(f"[{seq}] {match.get('主队','')} vs {match.get('客队','')} {time_str} ⏰投注即将截止")
            continue

        league = match.get('赛事', '')
        home = match.get('主队', '')
        away = match.get('客队', '')
        print(f"[{seq}] {home} vs {away} {time_str} ({minutes_to_start}分钟后) ⏰临场关键期")

        # 需要至少2条历史才能对比
        if len(history) < 2:
            print(f"   ℹ️ 首次记录，跳过对比")
            continue

        analysis = analyze_odds_change(current_odds, history)
        if not analysis:
            continue

        threshold = LEAGUE_ALERT_THRESHOLD.get(league, ALERT_THRESHOLD_UP)
        max_change = analysis['max_change']

        if max_change > CRITICAL_THRESHOLD:
            msg = format_alert(match, 'critical', analysis, '🚨 果断避开！赔率异常波动')
            print(msg)
            alerts.append(msg)
        elif max_change > threshold:
            rec = '客胜/平局为主' if analysis['changes']['h'] > 0 else '主胜为主'
            msg = format_alert(match, 'warning', analysis, f'⚠️ 谨慎观望 | {rec}')
            print(msg)
            alerts.append(msg)
        elif analysis['changes']['h'] < ALERT_THRESHOLD_DOWN:
            msg = format_alert(match, 'bullish_home', analysis, '📈 主队赔率下跌，关注主胜')
            print(msg)
            alerts.append(msg)
        else:
            print(f"   ✅ 赔率稳定 (最大变化{max_change*100:.1f}%)")

        print(f"   赔率: {' / '.join(f'{o:.2f}' for o in current_odds)} | 方向: {analysis['direction']}")

    print(f"\n=== 监控完成 ===")
    print(f"告警数: {len(alerts)}")

    if alerts:
        print("\n告警汇总:")
        for a in alerts:
            print(a)
            print()
    else:
        print("临场赔率无异常")


if __name__ == '__main__':
    main()
