#!/usr/bin/env python3
"""
FlashScore 历史数据抓取脚本
支持：全球比赛历史、球队统计、联赛排名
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


BASE_URL = "https://www.flashscore.com"


def scrape_match_history(team_name, limit=10):
    """
    抓取球队近期比赛历史（FlashScore 数据最全）
    """
    fetcher = Fetcher()
    
    # 搜索球队
    search_url = f"{BASE_URL}/search/?q={quote(team_name)}"
    page = fetcher.stealthy_fetch(search_url)
    
    # 查找球队链接
    team_link = page.css(f'a:contains("{team_name}")::attr(href)').get()
    
    if not team_link:
        return {'error': f'未找到球队: {team_name}'}
    
    # 访问球队结果页面
    results_url = f"{BASE_URL}{team_link}/results/"
    page = fetcher.stealthy_fetch(results_url)
    
    # 解析比赛结果
    matches = []
    for row in page.css('.event__match, .result-row')[:limit]:
        date = row.css('.event__time::text, .date::text').get('')
        league = row.css('.event__tournament::text, .league::text').get('')
        home = row.css('.event__participant--home::text, .home::text').get('')
        score = row.css('.event__scores::text, .score::text').get('')
        away = row.css('.event__participant--away::text, .away::text').get('')
        
        if home and away:
            matches.append({
                'date': date.strip() if date else '',
                'league': league.strip() if league else '',
                'home': home.strip() if home else '',
                'score': score.strip() if score else '',
                'away': away.strip() if away else ''
            })
    
    return {
        'team': team_name,
        'source': 'flashscore.com',
        'results_url': results_url,
        'matches': matches,
        'count': len(matches),
        'scraped_at': datetime.now().isoformat()
    }


def scrape_head2head(home_team, away_team, limit=10):
    """
    抓取两队历史交锋（FlashScore H2H 数据最权威）
    """
    fetcher = Fetcher()
    
    # 搜索比赛
    search_url = f"{BASE_URL}/search/?q={quote(home_team)}+{quote(away_team)}"
    page = fetcher.stealthy_fetch(search_url)
    
    # 查找 H2H 链接
    h2h_link = page.css('a:contains("H2H")::attr(href)').get()
    
    if not h2h_link:
        return {'error': f'未找到交锋记录: {home_team} vs {away_team}'}
    
    # 访问 H2H 页面
    h2h_url = f"{BASE_URL}{h2h_link}"
    page = fetcher.stealthy_fetch(h2h_url)
    
    # 解析交锋记录
    matches = []
    for row in page.css('.h2h-match, .event__match')[:limit]:
        date = row.css('.event__time::text, .date::text').get('')
        league = row.css('.event__tournament::text, .league::text').get('')
        home = row.css('.event__participant--home::text, .home::text').get('')
        score = row.css('.event__scores::text, .score::text').get('')
        away = row.css('.event__participant--away::text, .away::text').get('')
        
        if home and away:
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
        'source': 'flashscore.com',
        'h2h_url': h2h_url,
        'matches': matches,
        'count': len(matches),
        'scraped_at': datetime.now().isoformat()
    }


def scrape_league_standings(league_id, season=None):
    """
    抓取联赛积分榜
    常用 league_id:
      - EPL: /football/england/premier-league/
      - LaLiga: /football/spain/laliga/
      - Bundesliga: /football/germany/bundesliga/
      - SerieA: /football/italy/serie-a/
      - Ligue1: /football/france/ligue-1/
    """
    fetcher = Fetcher()
    
    url = f"{BASE_URL}{league_id}standings/"
    if season:
        url += f"?season={season}"
    
    page = fetcher.stealthy_fetch(url)
    
    # 解析积分榜
    teams = []
    for row in page.css('.standings-table tbody tr, .tableRow')[:20]:
        rank = row.css('.rank::text, td:nth-child(1)::text').get('')
        name = row.css('.team-name::text, .participant_name::text').get('')
        played = row.css('.played::text, td:nth-child(3)::text').get('')
        won = row.css('.won::text, td:nth-child(4)::text').get('')
        drawn = row.css('.drawn::text, td:nth-child(5)::text').get('')
        lost = row.css('.lost::text, td:nth-child(6)::text').get('')
        gf = row.css('.goals-for::text, td:nth-child(7)::text').get('')
        ga = row.css('.goals-against::text, td:nth-child(8)::text').get('')
        points = row.css('.points::text, td:nth-child(9)::text').get('')
        
        if rank and name:
            teams.append({
                'rank': rank.strip() if rank else '',
                'name': name.strip() if name else '',
                'played': played.strip() if played else '',
                'won': won.strip() if won else '',
                'drawn': drawn.strip() if drawn else '',
                'lost': lost.strip() if lost else '',
                'gf': gf.strip() if gf else '',
                'ga': ga.strip() if ga else '',
                'points': points.strip() if points else ''
            })
    
    return {
        'league_id': league_id,
        'source': 'flashscore.com',
        'url': url,
        'standings': teams,
        'count': len(teams),
        'scraped_at': datetime.now().isoformat()
    }


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("用法:")
        print("  python scrape_flashscore.py history <球队名>")
        print("  python scrape_flashscore.py h2h <主队> <客队>")
        print("  python scrape_flashscore.py standings <league_id> [season]")
        print()
        print("常用 league_id:")
        print("  EPL:      /football/england/premier-league/")
        print("  LaLiga:   /football/spain/laliga/")
        print("  Bundesliga: /football/germany/bundesliga/")
        print("  SerieA:   /football/italy/serie-a/")
        print("  Ligue1:   /football/france/ligue-1/")
        sys.exit(1)
    
    command = sys.argv[1]
    
    if command == 'history':
        if len(sys.argv) < 3:
            print("请提供球队名称")
            sys.exit(1)
        result = scrape_match_history(sys.argv[2])
    
    elif command == 'h2h':
        if len(sys.argv) < 4:
            print("请提供主队和客队名称")
            sys.exit(1)
        result = scrape_head2head(sys.argv[2], sys.argv[3])
    
    elif command == 'standings':
        if len(sys.argv) < 3:
            print("请提供 league_id")
            sys.exit(1)
        season = sys.argv[3] if len(sys.argv) > 3 else None
        result = scrape_league_standings(sys.argv[2], season)
    
    else:
        print(f"未知命令: {command}")
        sys.exit(1)
    
    print(json.dumps(result, ensure_ascii=False, indent=2))