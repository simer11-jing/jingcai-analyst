#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
xG 预期进球数据模块
从 Understat 数据中提取球队 xG 统计
"""

import json
import logging
import pandas as pd
from pathlib import Path
from datetime import datetime, timedelta
from collections import defaultdict

logger = logging.getLogger('xg_predictor')


class XGPredictor:
    """基于 xG 的预测器"""
    
    def __init__(self, data_path: str = None):
        if data_path is None:
            data_path = '/home/jinghao/.openclaw/workspace/self-improving/jingcai/understat_schedule.json'
        self.data_path = data_path
        self.df = None
        self.team_xg = {}
        self.league_stats = {}
        self._load_data()
    
    def _load_data(self):
        """加载数据"""
        try:
            with open(self.data_path) as f:
                data = json.load(f)
            
            # 转换为 DataFrame
            self.df = pd.DataFrame(data)
            
            # 清理日期
            if 'date' in self.df.columns:
                self.df['date'] = pd.to_datetime(self.df['date'])
            
            logger.info(f"加载 {len(self.df)} 场比赛")
            
            # 计算球队 xG 统计
            self._calculate_team_xg()
            
            # 计算联赛统计
            self._calculate_league_stats()
            
        except Exception as e:
            logger.error(f"加载数据失败: {e}")
            self.df = pd.DataFrame()
    
    def _calculate_team_xg(self):
        """计算各球队 xG 统计"""
        if self.df is None or len(self.df) == 0:
            return
        
        # 按主队统计
        home_stats = self.df.groupby('home_team').agg({
            'home_xg': ['sum', 'mean', 'count'],
            'home_goals': ['sum', 'mean']
        }).reset_index()
        home_stats.columns = ['team', 'xg_home_sum', 'xg_home_avg', 'home_games', 'goals_home_sum', 'goals_home_avg']
        
        # 按客队统计
        away_stats = self.df.groupby('away_team').agg({
            'away_xg': ['sum', 'mean'],
            'away_goals': ['sum', 'mean']
        }).reset_index()
        away_stats.columns = ['team', 'xg_away_sum', 'xg_away_avg', 'goals_away_sum', 'goals_away_avg']
        
        # 合并
        team_stats = home_stats.merge(away_stats, on='team', how='outer').fillna(0)
        
        # 计算总场均 xG
        team_stats['total_games'] = team_stats['home_games'] + team_stats.get('away_games', 0)
        team_stats['xg_total_avg'] = (team_stats['xg_home_sum'] + team_stats['xg_away_sum']) / team_stats['total_games'].clip(lower=1)
        team_stats['goals_total_avg'] = (team_stats['goals_home_sum'] + team_stats['goals_away_sum']) / team_stats['total_games'].clip(lower=1)
        
        # xG 效率（实际进球 / 预期进球）
        team_stats['xg_efficiency'] = team_stats['goals_total_avg'] / team_stats['xg_total_avg'].clip(lower=0.1)
        
        # 转为字典
        for _, row in team_stats.iterrows():
            self.team_xg[row['team']] = {
                'xg_avg': round(row['xg_total_avg'], 2),
                'goals_avg': round(row['goals_total_avg'], 2),
                'xg_efficiency': round(row['xg_efficiency'], 2),
                'home_xg_avg': round(row['xg_home_avg'], 2) if row['xg_home_avg'] > 0 else None,
                'away_xg_avg': round(row['xg_away_avg'], 2) if row['xg_away_avg'] > 0 else None,
                'games': int(row['total_games'])
            }
        
        logger.info(f"计算了 {len(self.team_xg)} 支球队的 xG 统计")
    
    def _calculate_league_stats(self):
        """计算联赛统计"""
        if self.df is None or len(self.df) == 0:
            return
        
        # 联赛名称映射
        league_names = {
            '1': 'ENG-Premier League',
            '2': 'ESP-La Liga', 
            '3': 'FRA-Ligue 1',
            '4': 'GER-Bundesliga',
            '5': 'ITA-Serie A'
        }
        
        for league_id, league_name in league_names.items():
            league_df = self.df[self.df['league_id'].astype(str) == league_id]
            
            if len(league_df) == 0:
                continue
            
            home_xg_avg = league_df['home_xg'].mean()
            away_xg_avg = league_df['away_xg'].mean()
            
            self.league_stats[league_name] = {
                'home_xg_avg': round(home_xg_avg, 2),
                'away_xg_avg': round(away_xg_avg, 2),
                'total_games': len(league_df)
            }
        
        logger.info(f"计算了 {len(self.league_stats)} 个联赛的统计")
    
    def get_team_xg(self, team_name: str) -> dict:
        """获取球队 xG 统计"""
        # 尝试精确匹配
        if team_name in self.team_xg:
            return self.team_xg[team_name]
        
        # 尝试模糊匹配
        team_lower = team_name.lower()
        for team, stats in self.team_xg.items():
            if team_lower in team.lower() or team.lower() in team_lower:
                return stats
        
        return None
    
    def predict_with_xg(self, home_team: str, away_team: str, league: str = None) -> dict:
        """基于 xG 预测比赛"""
        home_stats = self.get_team_xg(home_team)
        away_stats = self.get_team_xg(away_team)
        
        result = {
            'home_team': home_team,
            'away_team': away_team,
            'has_xg_data': home_stats is not None and away_stats is not None
        }
        
        if home_stats and away_stats:
            # 主场 xG 优势
            home_advantage = 0.3  # 主场加成
            
            # 计算预期进球
            home_xg = (home_stats.get('home_xg_avg', 1.5) or 1.5) + home_advantage
            away_xg = away_stats.get('away_xg_avg', 1.2) or 1.2
            
            result['home_xg'] = round(home_xg, 2)
            result['away_xg'] = round(away_xg, 2)
            
            # 估算胜平负概率（简化模型）
            # xG 差值越大，胜率越高
            xg_diff = home_xg - away_xg
            
            if xg_diff > 0.5:
                home_win_prob = 0.45 + xg_diff * 0.1
                away_win_prob = 0.25 - xg_diff * 0.05
                draw_prob = 0.30
            elif xg_diff < -0.5:
                home_win_prob = 0.25 + xg_diff * 0.1
                away_win_prob = 0.45 - xg_diff * 0.1
                draw_prob = 0.30
            else:
                home_win_prob = 0.38
                draw_prob = 0.30
                away_win_prob = 0.32
            
            # 归一化
            total = home_win_prob + draw_prob + away_win_prob
            result['home_win_prob'] = round(home_win_prob / total, 3)
            result['draw_prob'] = round(draw_prob / total, 3)
            result['away_win_prob'] = round(away_win_prob / total, 3)
            
            # 估算赔率
            result['home_odds'] = round(1 / result['home_win_prob'] * 0.95, 2)
            result['draw_odds'] = round(1 / result['draw_prob'] * 0.95, 2)
            result['away_odds'] = round(1 / result['away_win_prob'] * 0.95, 2)
            
            # 预测比分
            import random
            # 基于 xG 用泊松分布模拟
            home_goals = min(int(home_xg + random.uniform(-0.5, 0.5)), 5)
            away_goals = min(int(away_xg + random.uniform(-0.5, 0.5)), 5)
            
            result['predicted_score'] = f"{home_goals}:{away_goals}"
            result['confidence'] = 'high' if abs(xg_diff) > 0.4 else 'medium'
        
        return result
    
    def get_top_scorers_xg(self, league: str = None, n: int = 10) -> list:
        """获取 xG 最高的球队"""
        if not self.team_xg:
            return []
        
        sorted_teams = sorted(self.team_xg.items(), key=lambda x: -x[1]['xg_avg'])
        
        if league:
            # 筛选特定联赛的球队（简化处理）
            pass
        
        return sorted_teams[:n]


def format_xg_report(predictor: XGPredictor, home: str, away: str, league: str = None) -> str:
    """格式化 xG 预测报告"""
    pred = predictor.predict_with_xg(home, away, league)
    
    lines = []
    
    if not pred.get('has_xg_data', False):
        lines.append(f"⚠️ {home} vs {away}: 暂无 xG 数据")
        return "\n".join(lines)
    
    lines.append(f"📊 **{home} vs {away}** xG分析")
    lines.append("")
    
    lines.append(f"  预期进球: {pred['home_team']} {pred['home_xg']} | {pred['away_team']} {pred['away_xg']}")
    lines.append("")
    
    lines.append(f"  胜平负概率:")
    lines.append(f"    主胜: {pred['home_win_prob']*100:.1f}% @ {pred['home_odds']}")
    lines.append(f"    平局: {pred['draw_prob']*100:.1f}% @ {pred['draw_odds']}")
    lines.append(f"    客胜: {pred['away_win_prob']*100:.1f}% @ {pred['away_odds']}")
    lines.append("")
    
    lines.append(f"  预测比分: {pred['predicted_score']} (置信度: {pred['confidence']})")
    
    return "\n".join(lines)


# 测试
if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    
    predictor = XGPredictor()
    
    # 测试预测
    test_matches = [
        ('Manchester City', 'Liverpool', 'ENG-Premier League'),
        ('Bayern Munich', 'Borussia Dortmund', 'GER-Bundesliga'),
        ('PSG', 'Olympique Marseille', 'FRA-Ligue 1'),
    ]
    
    print("=== xG 预测测试 ===\n")
    
    for home, away, league in test_matches:
        report = format_xg_report(predictor, home, away, league)
        print(report)
        print()
    
    # 显示 xG 最高的球队
    print("\n=== xG 最高的球队 TOP10 ===")
    top_teams = predictor.get_top_scorers_xg(n=10)
    for team, stats in top_teams:
        print(f"  {team}: xG场均{stats['xg_avg']} | 进球场均{stats['goals_avg']} | 效率{stats['xg_efficiency']}")