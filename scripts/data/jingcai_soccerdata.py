#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
soccerdata 集成 - 完整测试
"""

import soccerdata as sd
import json
import logging
import pandas as pd

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger('soccerdata')


def get_understat_schedule():
    """获取 Understat 赛程"""
    logger.info("=== Understat 赛程 ===")
    try:
        understat = sd.Understat(no_cache=True)
        schedule = understat.read_schedule(include_matches_without_data=False)
        
        if schedule is not None and len(schedule) > 0:
            logger.info(f"赛程数据: {len(schedule)} 场")
            
            # 显示前5行
            print("\n前5场:")
            print(schedule[['date', 'home_team', 'away_team', 'home_goals', 'away_goals', 'home_xg', 'away_xg']].head(5))
            
            return schedule
        else:
            logger.warning("无数据")
            return None
            
    except Exception as e:
        logger.error(f"错误: {e}")
        return None


def get_team_stats():
    """获取球队比赛统计"""
    logger.info("\n=== Understat 球队统计 ===")
    try:
        understat = sd.Understat(no_cache=True)
        team_stats = understat.read_team_match_stats()
        
        if team_stats is not None and len(team_stats) > 0:
            logger.info(f"球队统计: {len(team_stats)} 条")
            
            print("\n前5条:")
            print(team_stats[['date', 'team', 'goals', 'xG', 'shots', 'shots_on_target']].head(5))
            
            return team_stats
        else:
            logger.warning("无数据")
            return None
            
    except Exception as e:
        logger.error(f"错误: {e}")
        return None


def analyze_leagues(schedule):
    """分析各联赛数据"""
    if schedule is None:
        return
    
    logger.info("\n=== 联赛分析 ===")
    
    # 各联赛比赛数
    league_counts = schedule['league_id'].value_counts()
    print("\n各联赛比赛数:")
    for league, count in league_counts.items():
        print(f"  {league}: {count} 场")
    
    # 筛选有结果的比赛
    results = schedule[schedule['is_result'] == True].copy()
    logger.info(f"已完成比赛: {len(results)} 场")
    
    # 按联赛统计
    print("\n各联赛主胜/平/客胜统计:")
    for league in league_counts.index[:5]:
        league_results = results[results['league_id'] == league]
        if len(league_results) > 0:
            home_wins = (league_results['home_goals'] > league_results['away_goals']).sum()
            draws = (league_results['home_goals'] == league_results['away_goals']).sum()
            away_wins = (league_results['home_goals'] < league_results['away_goals']).sum()
            total = len(league_results)
            
            print(f"  {league}: 主胜{home_wins/total*100:.1f}% 平{draws/total*100:.1f}% 客胜{away_wins/total*100:.1f}% ({total}场)")


def generate_xg_predictions(schedule, league_filter='ENG-Premier League'):
    """生成基于xG的预测"""
    if schedule is None:
        return []
    
    # 筛选联赛和未完成的比赛
    upcoming = schedule[(schedule['league_id'] == league_filter) & (schedule['is_result'] == False)]
    
    predictions = []
    for _, game in upcoming.head(10).iterrows():
        pred = {
            'date': str(game['date']),
            'home': game['home_team'],
            'away': game['away_team'],
            'home_xg': game.get('home_xg', 0),
            'away_xg': game.get('away_xg', 0),
        }
        
        # 基于xG估算胜率（简化模型）
        if pred['home_xg'] > pred['away_xg']:
            pred['predicted_winner'] = pred['home']
        elif pred['away_xg'] > pred['home_xg']:
            pred['predicted_winner'] = pred['away']
        else:
            pred['predicted_winner'] = '平局'
        
        predictions.append(pred)
    
    return predictions


def main():
    logger.info("soccerdata Understat 完整测试...")
    
    # 获取赛程
    schedule = get_understat_schedule()
    
    # 分析联赛
    analyze_leagues(schedule)
    
    # 生成xG预测
    predictions = generate_xg_predictions(schedule)
    
    if predictions:
        print("\n=== xG预测 (英超) ===")
        print("```")
        print(f"{'主队':<18} {'客队':<18} {'主xG':>6} {'客xG':>6} {'预测':<10}")
        print("-" * 65)
        for p in predictions:
            print(f"{p['home']:<18} {p['away']:<18} {p['home_xg']:>6.2f} {p['away_xg']:>6.2f} {p['predicted_winner']:<10}")
        print("```")
    
    # 保存赛程数据
    if schedule is not None:
        output_path = '/home/jinghao/.openclaw/workspace/self-improving/jingcai/understat_schedule.json'
        # 只保存需要的列
        save_cols = ['league_id', 'date', 'home_team', 'away_team', 'home_goals', 'away_goals', 'home_xg', 'away_xg', 'is_result']
        schedule[save_cols].to_json(output_path, orient='records')
        logger.info(f"赛程已保存到 {output_path}")


if __name__ == '__main__':
    main()