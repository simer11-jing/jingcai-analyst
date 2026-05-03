#!/usr/bin/env python3
"""
澳客(okooo.com)数据抓取脚本
支持：专家推荐、赔率分析、球队历史战绩
"""

import sys
import json
from datetime import datetime

try:
    from scrapling.fetchers import Fetcher
except ImportError:
    print("请安装 scrapling: pip install scrapling[all]", file=sys.stderr)
    sys.exit(1)


def scrape_okooo_expert_picks(match_url=None):
    """抓取澳客专家推荐"""
    
    if match_url:
        # 抓取特定比赛的专家推荐
        page = Fetcher.get(match_url)
        
        experts = []
        for item in page.css('.expert-item'):
            expert = {
                'name': item.css('.expert-name::text').get() or '',
                'recommend': item.css('.recommend-text::text').get() or '',
                'confidence': item.css('.confidence::text').get() or '',
            }
            if expert['name']:
                experts.append(expert)
        
        return {
            'url': match_url,
            'experts': experts,
            'count': len(experts)
        }
    else:
        # 抓取首页热门推荐
        page = Fetcher.get('https://www.okooo.com/')
        
        picks = []
        for item in page.css('.hot-pick, .match-item'):
            pick = {
                'league': item.css('.league::text').get() or '',
                'home': item.css('.home-team::text, .team-home::text').get() or '',
                'away': item.css('.away-team::text, .team-away::text').get() or '',
                'pick': item.css('.pick-result::text').get() or '',
            }
            if pick['home']:
                picks.append(pick)
        
        return {
            'source': 'okooo.com',
            'picks': picks,
            'count': len(picks),
            'scraped_at': datetime.now().isoformat()
        }


def scrape_okooo_odds_analysis(match_id):
    """抓取澳客赔率分析页面"""
    url = f"https://www.okooo.com/match/{match_id}/odds/"
    page = Fetcher.get(url)
    
    # 提取百家赔率
    odds_data = []
    for row in page.css('.odds-table tbody tr, .odds-row'):
        company = row.css('td:first-child::text, .company::text').get() or ''
        home = row.css('td:nth-child(2)::text, .home-odds::text').get() or ''
        draw = row.css('td:nth-child(3)::text, .draw-odds::text').get() or ''
        away = row.css('td:nth-child(4)::text, .away-odds::text').get() or ''
        
        if company:
            odds_data.append({
                'company': company.strip(),
                'home': home.strip(),
                'draw': draw.strip(),
                'away': away.strip()
            })
    
    return {
        'match_id': match_id,
        'url': url,
        'odds': odds_data,
        'scraped_at': datetime.now().isoformat()
    }


def scrape_team_history(team_name, limit=10):
    """抓取球队历史战绩"""
    search_url = f"https://www.okooo.com/search/{team_name}/"
    page = Fetcher.get(search_url)
    
    # 查找球队页面链接
    team_link = None
    for a in page.css('a'):
        href = a.css('::attr(href)').get() or ''
        text = a.css('::text').get() or ''
        if team_name in text and '/team/' in href:
            team_link = href
            break
    
    if not team_link:
        return {'error': f'未找到球队: {team_name}'}
    
    # 进入球队历史页面
    history_url = f"https://www.okooo.com{team_link}history/"
    page = Fetcher.get(history_url)
    
    matches = []
    for row in page.css('.history-table tbody tr, .match-row')[:limit]:
        match = {
            'date': row.css('td:first-child::text, .date::text').get() or '',
            'league': row.css('td:nth-child(2)::text, .league::text').get() or '',
            'home': row.css('td:nth-child(3)::text, .home::text').get() or '',
            'score': row.css('td:nth-child(4)::text, .score::text').get() or '',
            'away': row.css('td:nth-child(5)::text, .away::text').get() or '',
            'result': row.css('td:nth-child(6)::text, .result::text').get() or '',
        }
        if match['date']:
            matches.append(match)
    
    return {
        'team': team_name,
        'history_url': history_url,
        'matches': matches,
        'count': len(matches),
        'scraped_at': datetime.now().isoformat()
    }


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("用法:")
        print("  python scrape_okooo.py experts [match_url]")
        print("  python scrape_okooo.py odds <match_id>")
        print("  python scrape_okooo.py history <team_name>")
        sys.exit(1)
    
    command = sys.argv[1]
    
    if command == 'experts':
        url = sys.argv[2] if len(sys.argv) > 2 else None
        result = scrape_okooo_expert_picks(url)
    
    elif command == 'odds':
        if len(sys.argv) < 3:
            print("请提供 match_id")
            sys.exit(1)
        result = scrape_okooo_odds_analysis(sys.argv[2])
    
    elif command == 'history':
        if len(sys.argv) < 3:
            print("请提供球队名称")
            sys.exit(1)
        result = scrape_team_history(sys.argv[2])
    
    else:
        print(f"未知命令: {command}")
        sys.exit(1)
    
    print(json.dumps(result, ensure_ascii=False, indent=2))
