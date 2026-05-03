#!/usr/bin/env python3
"""
500.com 历史数据抓取脚本
支持：球队历史交锋、近期战绩、联赛积分榜
"""

import sys
import json
from datetime import datetime
from urllib.parse import quote

try:
    from scrapling import Fetcher
except ImportError:
    print("请安装 scrapling: pip install scrapling[all]", file=sys.stderr)
    sys.exit(1)


BASE_URL = "https://www.500.com"


def scrape_team_history(home_team, away_team, limit=10):
    """
    抓取两队历史交锋记录
    """
    fetcher = Fetcher()
    
    # 搜索两队历史交锋
    search_url = f"{BASE_URL}/search/?q={quote(home_team)}+{quote(away_team)}"
    page = fetcher.stealthy_fetch(search_url)
    
    # 查找交锋记录链接
    history_link = page.css('a:contains("历史交锋")::attr(href)').get()
    
    if not history_link:
        # 尝试直接访问交锋页面
        history_url = f"{BASE_URL}/match/{home_team}-vs-{away_team}/history/"
        page = fetcher.stealthy_fetch(history_url)
    else:
        history_url = f"{BASE_URL}{history_link}"
        page = fetcher.stealthy_fetch(history_url)
    
    # 解析交锋记录
    matches = []
    for row in page.css('.history-table tbody tr, .h2h-table tbody tr')[:limit]:
        date = row.css('td:nth-child(1)::text, .date::text').get('')
        league = row.css('td:nth-child(2)::text, .league::text').get('')
        home = row.css('td:nth-child(3)::text, .home::text').get('')
        score = row.css('td:nth-child(4)::text, .score::text').get('')
        away = row.css('td:nth-child(5)::text, .away::text').get('')
        
        if date and score:
            matches.append({
                'date': date.strip() if date else '',
                'league': league.strip() if league else '',
                'home': home.strip() if home else '',
                'score': score.strip() if score else '',
                'away': away.strip() if away else ''
            })
    
    return {
        'home_team': home_team,
        'away_team': away_team,
        'history_url': history_url,
        'matches': matches,
        'count': len(matches),
        'scraped_at': datetime.now().isoformat()
    }


def scrape_team_recent_form(team_name, limit=10):
    """
    抓取球队近期战绩
    """
    fetcher = Fetcher()
    
    # 搜索球队页面
    search_url = f"{BASE_URL}/search/?q={quote(team_name)}"
    page = fetcher.stealthy_fetch(search_url)
    
    # 查找球队链接
    team_link = page.css(f'a:contains("{team_name}")::attr(href)').get()
    
    if not team_link:
        return {'error': f'未找到球队: {team_name}'}
    
    # 访问球队页面
    team_url = f"{BASE_URL}{team_link}"
    page = fetcher.stealthy_fetch(team_url)
    
    # 解析近期战绩
    matches = []
    for row in page.css('.recent-table tbody tr, .form-table tbody tr')[:limit]:
        date = row.css('td:nth-child(1)::text, .date::text').get('')
        league = row.css('td:nth-child(2)::text, .league::text').get('')
        opponent = row.css('td:nth-child(3)::text, .opponent::text').get('')
        score = row.css('td:nth-child(4)::text, .score::text').get('')
        result = row.css('td:nth-child(5)::text, .result::text').get('')
        
        if date:
            matches.append({
                'date': date.strip() if date else '',
                'league': league.strip() if league else '',
                'opponent': opponent.strip() if opponent else '',
                'score': score.strip() if score else '',
                'result': result.strip() if result else ''
            })
    
    return {
        'team': team_name,
        'team_url': team_url,
        'recent_form': matches,
        'count': len(matches),
        'scraped_at': datetime.now().isoformat()
    }


def scrape_league_table(league_name):
    """
    抓取联赛积分榜
    """
    fetcher = Fetcher()
    
    # 搜索联赛
    search_url = f"{BASE_URL}/search/?q={quote(league_name)}+积分榜"
    page = fetcher.stealthy_fetch(search_url)
    
    # 查找积分榜链接
    table_link = page.css('a:contains("积分榜")::attr(href)').get()
    
    if not table_link:
        return {'error': f'未��到联赛: {league_name}'}
    
    # 访问积分榜页面
    table_url = f"{BASE_URL}{table_link}"
    page = fetcher.stealthy_fetch(table_url)
    
    # 解析积分榜
    teams = []
    for row in page.css('.standings-table tbody tr, .ranking-table tbody tr'):
        rank = row.css('td:nth-child(1)::text, .rank::text').get('')
        name = row.css('td:nth-child(2)::text, .name::text').get('')
        played = row.css('td:nth-child(3)::text, .played::text').get('')
        won = row.css('td:nth-child(4)::text, .won::text').get('')
        drawn = row.css('td:nth-child(5)::text, .drawn::text').get('')
        lost = row.css('td:nth-child(6)::text, .lost::text').get('')
        points = row.css('td:nth-child(7)::text, .points::text').get('')
        
        if rank and name:
            teams.append({
                'rank': rank.strip() if rank else '',
                'name': name.strip() if name else '',
                'played': played.strip() if played else '',
                'won': won.strip() if won else '',
                'drawn': drawn.strip() if drawn else '',
                'lost': lost.strip() if lost else '',
                'points': points.strip() if points else ''
            })
    
    return {
        'league': league_name,
        'table_url': table_url,
        'standings': teams,
        'count': len(teams),
        'scraped_at': datetime.now().isoformat()
    }


def scrape_team_stats(team_name):
    """
    抓取球队详细统计（进球数、失球数、主客场表现）
    """
    fetcher = Fetcher()
    
    # 搜索球队
    search_url = f"{BASE_URL}/search/?q={quote(team_name)}"
    page = fetcher.stealthy_fetch(search_url)
    
    team_link = page.css(f'a:contains("{team_name}")::attr(href)').get()
    
    if not team_link:
        return {'error': f'未找到球队: {team_name}'}
    
    # 访问统计页面
    stats_url = f"{BASE_URL}{team_link}/stats/"
    page = fetcher.stealthy_fetch(stats_url)
    
    # 解析统计
    stats = {}
    
    # 主场/客场进球
    home_goals = page.css('.home-goals::text, .stats-home-goals::text').get('')
    away_goals = page.css('.away-goals::text, .stats-away-goals::text').get('')
    
    if home_goals:
        stats['home_goals'] = home_goals.strip()
    if away_goals:
        stats['away_goals'] = away_goals.strip()
    
    # 场均进球
    avg_goals = page.css('.avg-goals::text, .stats-avg-goals::text').get('')
    if avg_goals:
        stats['avg_goals'] = avg_goals.strip()
    
    # 场均失球
    avg_conceded = page.css('.avg-conceded::text, .stats-avg-conceded::text').get('')
    if avg_conceded:
        stats['avg_conceded'] = avg_conceded.strip()
    
    return {
        'team': team_name,
        'stats_url': stats_url,
        'stats': stats,
        'scraped_at': datetime.now().isoformat()
    }


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("用法:")
        print("  python scrape_500history.py head2head <主队> <客队>")
        print("  python scrape_500history.py recent <球队名>")
        print("  python scrape_500history.py table <联赛名>")
        print("  python scrape_500history.py stats <球队名>")
        sys.exit(1)
    
    command = sys.argv[1]
    
    if command == 'head2head':
        if len(sys.argv) < 4:
            print("请提供主队和客队名称")
            sys.exit(1)
        result = scrape_team_history(sys.argv[2], sys.argv[3])
    
    elif command == 'recent':
        if len(sys.argv) < 3:
            print("请提供球队名称")
            sys.exit(1)
        result = scrape_team_recent_form(sys.argv[2])
    
    elif command == 'table':
        if len(sys.argv) < 3:
            print("请提供联赛名称")
            sys.exit(1)
        result = scrape_league_table(sys.argv[2])
    
    elif command == 'stats':
        if len(sys.argv) < 3:
            print("请提供球队名称")
            sys.exit(1)
        result = scrape_team_stats(sys.argv[2])
    
    else:
        print(f"未知命令: {command}")
        sys.exit(1)
    
    print(json.dumps(result, ensure_ascii=False, indent=2))