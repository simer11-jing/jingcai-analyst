#!/usr/bin/env python3
"""
竞彩自闭环管线 v2
流水线: track → stats → calibrate → backtest → feed back
"""

import json, logging, os, sys, argparse
from pathlib import Path
from datetime import datetime, timedelta
from collections import defaultdict
from typing import Dict

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger('closed_loop')

BASE = Path(os.path.expanduser('~/.openclaw/workspace/self-improving/jingcai'))
HISTORY_FILE = BASE / 'jingcai_history.json'
LEAGUE_STATS_FILE = BASE / 'league_stats.json'
LEAGUE_CONF_FILE = BASE / 'league_confidence.json'
BACKTEST_FILE = BASE / 'backtest_results.json'
TRAINING_FILE = BASE / 'openfootball/training-data-2022-2026.json'

LEAGUE_MAP = {
    'en.1': '英超', 'es.1': '西甲', 'it.1': '意甲', 'fr.1': '法甲',
    'de.1': '德甲', 'nl.1': '荷甲', 'pt.1': '葡超', 'en.2': '英冠',
    'se.1': '瑞超', 'no.1': '挪超',
}
def _cn(league):
    return LEAGUE_MAP.get(league, league)

DEFAULT_CONF = {
    '英超': {'base': 1.0, 'safeOdds': 1.35}, '德甲': {'base': 1.0, 'safeOdds': 1.35},
    '西甲': {'base': 1.0, 'safeOdds': 1.35}, '意甲': {'base': 1.0, 'safeOdds': 1.35},
    '法甲': {'base': 0.85, 'safeOdds': 1.25}, '葡超': {'base': 0.85, 'safeOdds': 1.50},
    '荷甲': {'base': 0.85, 'safeOdds': 1.45}, '挪超': {'base': 0.90, 'safeOdds': 1.40},
    '瑞超': {'base': 0.90, 'safeOdds': 1.40}, '英冠': {'base': 0.85, 'safeOdds': 1.50},
    '美职': {'base': 0.80, 'safeOdds': 1.30}, 'J联赛': {'base': 0.85, 'safeOdds': 1.45},
    'K联赛': {'base': 0.85, 'safeOdds': 1.45}, '澳超': {'base': 0.90, 'safeOdds': 1.40},
    '欧冠': {'base': 1.0, 'safeOdds': 1.35}, '欧联': {'base': 0.95, 'safeOdds': 1.40},
}


# ═══ 1. 赛果回填 ═══
def run_result_tracker(date_str: str = None):
    """从 sporttery.cn 抓取赛果 → jingcai_history.json"""
    import requests

    if date_str is None:
        date_str = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')

    history = json.loads(HISTORY_FILE.read_text()) if HISTORY_FILE.exists() else []
    existing_ids = {m.get('matchId') for m in history}

    url = f'https://webapi.sporttery.cn/gateway/uniform/football/getMatchCalculatorV1.qry?channel=0005&poolCode=HAD&matchDate={date_str}'
    try:
        resp = requests.get(url, timeout=15)
        data = resp.json()
        new_count = 0
        for item in data.get('value', {}).get('matchInfoList', []):
            for sub in item.get('subMatchList', []):
                mid = sub.get('matchId')
                if mid in existing_ids:
                    continue
                had = sub.get('had', {})
                home_score, away_score = sub.get('homeScore'), sub.get('awayScore')
                if home_score is None:  # 比赛未结束
                    continue
                history.append({
                    'matchId': mid, 'date': date_str,
                    'league': sub.get('leagueAbbName', ''),
                    'homeTeam': sub.get('homeTeamAllName', ''),
                    'awayTeam': sub.get('awayTeamAllName', ''),
                    'homeScore': home_score or 0,
                    'awayScore': away_score or 0,
                    'result': '3' if (home_score or 0) > (away_score or 0)
                              else '1' if (home_score or 0) == (away_score or 0) else '0',
                    'odds_h': had.get('h', 0), 'odds_d': had.get('d', 0), 'odds_a': had.get('a', 0),
                    'handicap': sub.get('had_handicap', ''),
                    'halfScore': f"{sub.get('homeHalfScore',0)}:{sub.get('awayHalfScore',0)}",
                })
                new_count += 1
        if new_count:
            with open(HISTORY_FILE, 'w') as f:
                json.dump(history, f, ensure_ascii=False, indent=2)
        logger.info(f'Track: {date_str} +{new_count} 场, 累计 {len(history)} 场')
        return new_count
    except Exception as e:
        logger.error(f'Track failed: {e}')
        return 0


# ═══ 2. 联赛统计 ═══
def build_league_stats():
    """从 jingcai_history.json 统计 → league_stats.json"""
    if not HISTORY_FILE.exists():
        return {}

    with open(HISTORY_FILE) as f:
        history = json.load(f)

    stats = {}
    for m in history:
        league = _cn(m.get('league', '') or '未知')
        s = stats.setdefault(league, {'total': 0, 'home': 0, 'draw': 0, 'away': 0,
                                       'ranges': defaultdict(lambda: {'total': 0, 'win': 0})})
        s['total'] += 1
        if m['result'] == '3': s['home'] += 1
        elif m['result'] == '1': s['draw'] += 1
        else: s['away'] += 1

        odds = float(m.get('odds_h', 0)) or 99
        band = '<1.35' if odds < 1.35 else '1.35-1.50' if odds < 1.50 else '1.50-2.00' if odds < 2.00 else '>2.00'
        s['ranges'][band]['total'] += 1
        if m['result'] == '3':
            s['ranges'][band]['win'] += 1

    result = {}
    for league, s in stats.items():
        t = s['total']
        ranges_out = {b: {'total': d['total'], 'win_rate': round(d['win']/d['total']*100,1) if d['total']>0 else 0}
                      for b, d in s['ranges'].items()}
        result[league] = {
            'total': t,
            'home_pct': round(s['home']/t*100,1), 'draw_pct': round(s['draw']/t*100,1),
            'away_pct': round(s['away']/t*100,1),
            'ranges': ranges_out
        }

    with open(LEAGUE_STATS_FILE, 'w') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    logger.info(f'Stats: {len(result)} 联赛')
    return result


# ═══ 3. 联赛校准 ═══
def calibrate_league_confidence():
    """基于真实数据校准 → league_confidence.json"""
    conf = DEFAULT_CONF.copy()
    if LEAGUE_CONF_FILE.exists():
        saved = json.loads(LEAGUE_CONF_FILE.read_text())
        conf.update(saved)

    if not LEAGUE_STATS_FILE.exists():
        return conf

    with open(LEAGUE_STATS_FILE) as f:
        stats_raw = json.load(f)

    # Normalize: merge codes (en.1→英超) and names, pick the one with most data
    merged = {}
    for k, v in stats_raw.items():
        if not isinstance(v, dict): continue
        name = v.get('name', _cn(k)) if 'name' in v else _cn(k)
        if name not in merged or v.get('total', 0) > merged[name].get('total', 0):
            merged[name] = v

    adjustments = []
    for league, s in merged.items():
        if league in ['未知', '']: continue
        if league not in conf:
            conf[league] = {'base': 0.90, 'safeOdds': 1.40}

        t = s.get('total', 0)
        if t < 10: continue

        # Support both formats: home_pct (new) or home_win (old)
        hp = s.get('home_pct', round(s.get('home_win', 0) * 100, 1))

        new_base = min(1.0, round(0.5 + hp / 100 * 1.1, 2))
        new_base = min(1.0, new_base + min(0.10, t / 5000))

        if hp > 48: new_safe = 1.50
        elif hp > 45: new_safe = 1.40
        elif hp > 42: new_safe = 1.35
        elif hp > 40: new_safe = 1.30
        else: new_safe = 1.25

        old_base = conf.get(league, {}).get('base', 0.90)
        old_safe = conf.get(league, {}).get('safeOdds', 1.35)
        changed = abs(new_base - old_base) > 0.01 or abs(new_safe - old_safe) > 0.01
        if changed:
            adjustments.append(f'{league}: safeOdds {old_safe}→{new_safe}, base {old_base:.2f}→{new_base:.2f}')

        conf[league] = {
            'base': new_base, 'safeOdds': new_safe,
            '_samples': t, '_home_pct': hp, '_updated': datetime.now().isoformat(),
        }

    # Filter: keep only entries where name starts with Chinese char (not codes)
    clean_conf = {}
    for k, v in conf.items():
        if k and ord(k[0]) > 127 and k not in ['未知', '']:
            clean_conf[k] = v

    with open(LEAGUE_CONF_FILE, 'w') as f:
        json.dump(clean_conf, f, ensure_ascii=False, indent=2)
    logger.info(f'Calibrate: {len(adjustments)} adjusted, {len(clean_conf)} leagues saved')
    for a in adjustments:
        logger.info(f'  {a}')
    return clean_conf


# ═══ 4. 回测 + 反哺 ═══
def run_backtest(feed_back: bool = True):
    """回测：按联赛统计主胜准确率，反馈到 league_confidence"""
    if not HISTORY_FILE.exists():
        logger.warning('No history')
        return {}

    with open(HISTORY_FILE) as f:
        history = json.load(f)

    conf = json.loads(LEAGUE_CONF_FILE.read_text()) if LEAGUE_CONF_FILE.exists() else DEFAULT_CONF.copy()

    # 按联赛统计主胜准确率
    by_league = defaultdict(lambda: {'total': 0, 'wins': 0})
    for m in history:
        league = _cn(m.get('league', '') or '未知')
        by_league[league]['total'] += 1
        if m['result'] == '3':
            by_league[league]['wins'] += 1

    # 构建回测报告
    league_acc = {l: round(d['wins']/d['total']*100,1) if d['total']>0 else 0
                  for l, d in by_league.items()}

    report = {
        'date': datetime.now().isoformat(),
        'total': len(history),
        'by_league': league_acc,
        'note': 'Score-based home-win accuracy. Odds-based: pending sporttery.cn data.'
    }

    with open(BACKTEST_FILE, 'w') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    # ✅ P0-1: 回测结果反哺 league_confidence
    if feed_back and LEAGUE_CONF_FILE.exists():
        with open(LEAGUE_CONF_FILE) as f:
            conf = json.load(f)
        for league, acc in league_acc.items():
            if league in conf and acc > 0:
                conf[league]['_backtest_accuracy'] = acc
                conf[league]['_backtest_date'] = datetime.now().isoformat()
        with open(LEAGUE_CONF_FILE, 'w') as f:
            json.dump(conf, f, ensure_ascii=False, indent=2)
        logger.info(f'Backtest feedback: {len(league_acc)} leagues → league_confidence')

    logger.info(f'Backtest: {len(history)} matches, {len(league_acc)} leagues')
    return report

    """P0-2: 将 jingcai_history 中未被训练数据覆盖的赛果追加到 training-data"""
    if not HISTORY_FILE.exists():
        return 0
    if not TRAINING_FILE.exists():
        logger.warning('training-data not found, skipping')
        return 0

    with open(HISTORY_FILE) as f:
        history = json.load(f)
    with open(TRAINING_FILE) as f:
        training = json.load(f)

    existing_ids = set()
    for m in training:
        if 'matchId' in m:
            existing_ids.add(m['matchId'])
        elif 'date' in m and 'homeTeam' in m and 'awayTeam' in m:
            existing_ids.add(f"{m['date']}_{m['homeTeam']}_{m['awayTeam']}")

    added = 0
    for m in history:
        mid = m.get('matchId', '')
        alt_id = f"{m['date']}_{m['homeTeam']}_{m['awayTeam']}"
        if mid in existing_ids or alt_id in existing_ids:
            continue

        # 转换为训练数据格式
        ft = [m.get('homeScore', 0), m.get('awayScore', 0)]
        ht = [int(x) for x in m.get('halfScore', '0:0').split(':')] if ':' in m.get('halfScore', '0:0') else [0, 0]
        training.append({
            'matchId': mid,
            'date': m['date'],
            'league': m.get('league', ''),
            'homeTeam': m.get('homeTeam', ''),
            'awayTeam': m.get('awayTeam', ''),
            'score': {'ft': ft, 'ht': ht},
            'odds': {'h': m.get('odds_h', 0), 'd': m.get('odds_d', 0), 'a': m.get('odds_a', 0)},
            'result': m['result'],
            'handicap': m.get('handicap', ''),
        })
        existing_ids.add(mid)
        added += 1

    if added > 0:
        TRAINING_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(TRAINING_FILE, 'w') as f:
            json.dump(training, f, ensure_ascii=False, indent=2)
        logger.info(f'Training: +{added} 场, total {len(training)} 场')

    return added


# ═══ 5. 赛果追加到训练数据 ═══
def append_to_training_data():
    """P0-2: 将 jingcai_history 中未被训练数据覆盖的赛果追加"""
    if not HISTORY_FILE.exists():
        return 0
    if not TRAINING_FILE.exists():
        logger.warning('training-data not found')
        return 0

    with open(HISTORY_FILE) as f:
        history = json.load(f)
    with open(TRAINING_FILE) as f:
        training = json.load(f)

    existing_ids = set()
    for m in training:
        mid = m.get('matchId', '') or f"{m.get('date','')}_{m.get('homeTeam','')}_{m.get('awayTeam','')}"
        existing_ids.add(mid)

    added = 0
    for m in history:
        mid = m.get('matchId', '') or f"{m['date']}_{m['homeTeam']}_{m['awayTeam']}"
        if mid in existing_ids:
            continue
        ft = [m.get('homeScore', 0), m.get('awayScore', 0)]
        training.append({
            'matchId': mid, 'date': m['date'],
            'league': m.get('league', ''),
            'homeTeam': m.get('homeTeam', ''),
            'awayTeam': m.get('awayTeam', ''),
            'score': {'ft': ft},
            'odds': {'h': m.get('odds_h', 0), 'd': m.get('odds_d', 0), 'a': m.get('odds_a', 0)},
            'result': m['result'],
        })
        existing_ids.add(mid)
        added += 1

    if added > 0:
        TRAINING_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(TRAINING_FILE, 'w') as f:
            json.dump(training, f, ensure_ascii=False, indent=2)
        logger.info(f'Training: +{added} 场, total {len(training)} 场')
    return added

# ═══ 全管线 ═══
def run_full_pipeline(date_str: str = None):
    """P0: 完整闭环"""
    logger.info('═══ P0 Closed Loop ═══')

    count = run_result_tracker(date_str)
    stats = build_league_stats()
    calibrate_league_confidence()
    backtest = run_backtest(feed_back=True)
    training_added = append_to_training_data()

    logger.info(f'═══ Done: +{count} results, {len(stats)} leagues, +{training_added} training ═══')
    return {'new_results': count, 'leagues': len(stats),
            'training_added': training_added}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description='竞彩闭环管线 v2')
    p.add_argument('action', choices=['track', 'stats', 'calibrate', 'backtest', 'full', 'append', 'status'])
    p.add_argument('--date', help='日期 YYYY-MM-DD')
    args = p.parse_args()

    if args.action == 'track':
        print(f'新增: {run_result_tracker(args.date)} 场')
    elif args.action == 'stats':
        s = build_league_stats()
        for league, d in sorted(s.items(), key=lambda x: -x[1]['total']):
            print(f'  {league}: {d["total"]}场 | 主{d["home_pct"]}% 平{d["draw_pct"]}%')
    elif args.action == 'calibrate':
        calibrate_league_confidence()
    elif args.action == 'backtest':
        run_backtest(feed_back=True)
    elif args.action == 'full':
        run_full_pipeline(args.date)
    elif args.action == 'append':
        print(f'追加: {append_to_training_data()} 场')
    elif args.action == 'status':
        n = len(json.loads(HISTORY_FILE.read_text())) if HISTORY_FILE.exists() else 0
        print(f'📊 赛果历史: {n} 场')
        if TRAINING_FILE.exists():
            t = len(json.loads(TRAINING_FILE.read_text()))
            print(f'📚 训练数据: {t} 场')
        if LEAGUE_CONF_FILE.exists():
            c = json.loads(LEAGUE_CONF_FILE.read_text())
            print(f'🎯 联赛置信度:')
            for league, d in sorted(c.items(), key=lambda x: -x[1].get('base', 0)):
                ranges = d.get('ranges', {})
                range_str = ' | '.join(f'{b}:{v}%' for b, v in sorted(ranges.items()))
                print(f'  {league}: base={d["base"]:.2f} safeOdds={d["safeOdds"]} ({d.get("_samples",0)}场) [{range_str}]')
        if BACKTEST_FILE.exists():
            bt = json.loads(BACKTEST_FILE.read_text())
            accs = [f'{l}:{a}%' for l,a in bt.get('by_league',{}).items() if a > 0]
            print(f'📈 回测准确率({bt.get("total",0)}场): ' + ' | '.join(accs[:10]))
