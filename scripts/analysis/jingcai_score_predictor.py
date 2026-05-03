#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
竞彩波胆预测策略
基于4190场历史数据（2022-2026）的统计模型

数据来源：
- 英超760场、西甲760场、意甲760场、法甲686场
- 荷甲612场、葡超612场
"""

import json
import logging
from pathlib import Path
from typing import Dict, List, Tuple, Optional

logger = logging.getLogger('score_predictor')


class ScorePredictor:
    """基于数据的波胆预测器"""
    
    def __init__(self):
        self._load_data()
        self._build_model()
    
    def _load_data(self):
        """加载历史数据"""
        data_path = Path('/home/jinghao/.openclaw/workspace/self-improving/jingcai/openfootball/training-data-2022-2026.json')
        if data_path.exists():
            with open(data_path) as f:
                self.data = json.load(f)
        else:
            self.data = []
            logger.warning(f"数据文件不存在: {data_path}")
    
    def _build_model(self):
        """基于数据构建模型"""
        if not self.data:
            return
        
        # 1. 全局比分频率
        score_counts = {}
        total = 0
        for m in self.data:
            ft = m.get('score', {}).get('ft', [])
            if ft and len(ft) == 2:
                score = f"{ft[0]}:{ft[1]}"
                score_counts[score] = score_counts.get(score, 0) + 1
                total += 1
        
        self.global_freq = {s: c/total for s, c in score_counts.items()} if total > 0 else {}
        
        # 2. 按联赛统计
        self.league_freq = {}
        for league in set(m.get('league', '') for m in self.data):
            league_scores = {}
            league_total = 0
            for m in self.data:
                if m.get('league') == league:
                    ft = m.get('score', {}).get('ft', [])
                    if ft and len(ft) == 2:
                        score = f"{ft[0]}:{ft[1]}"
                        league_scores[score] = league_scores.get(score, 0) + 1
                        league_total += 1
            self.league_freq[league] = {s: c/league_total for s, c in league_scores.items()} if league_total > 0 else {}
        
        # 3. 联赛名称映射
        self.league_names = {
            'en.1': '英超', 'de.1': '德甲', 'es.1': '西甲',
            'it.1': '意甲', 'fr.1': '法甲', 'nl.1': '荷甲', 'pt.1': '葡超'
        }
        
        # 4. 波胆推荐策略
        self.CONSERVATIVE_SCORES = ['1:1', '2:1', '1:0', '0:0', '2:0', '0:1']
        self.HIGH_ODDS_SCORES = ['2:2', '3:2', '2:3', '3:3', '4:0', '0:4', '4:2', '2:4']
        
        # 5. 各联赛高倍比分排名
        self.league_high_odds_ranking = {}
        for league, freqs in self.league_freq.items():
            high_odds = [(s, f) for s, f in freqs.items() if s in self.HIGH_ODDS_SCORES]
            high_odds.sort(key=lambda x: -x[1])
            self.league_high_odds_ranking[league] = high_odds[:5]
    
    def get_global_top_scores(self, n: int = 5) -> List[Tuple[str, float]]:
        """获取全局最常见比分"""
        sorted_scores = sorted(self.global_freq.items(), key=lambda x: -x[1])
        return sorted_scores[:n]
    
    def get_league_top_scores(self, league: str, n: int = 5) -> List[Tuple[str, float]]:
        """获取某联赛最常见比分"""
        if league not in self.league_freq:
            return self.get_global_top_scores(n)
        freqs = self.league_freq[league]
        sorted_scores = sorted(freqs.items(), key=lambda x: -x[1])
        return sorted_scores[:n]
    
    def get_conservative_recommendations(self, league: str = None) -> List[Dict]:
        """获取保守波胆推荐（低赔率但高频）"""
        recommendations = []
        top_scores = self.get_league_top_scores(league) if league else self.get_global_top_scores()
        
        for score, freq in top_scores:
            if score in self.CONSERVATIVE_SCORES:
                recommendations.append({
                    'score': score,
                    'frequency': freq,
                    'frequency_text': f"每{int(1/freq)}场出现1次",
                    'odds_estimate': self._estimate_odds(score),
                    'strategy': '保守'
                })
        
        return recommendations[:4]
    
    def get_high_odds_recommendations(self, league: str = None) -> List[Dict]:
        """获取高倍波胆推荐"""
        recommendations = []
        
        if league and league in self.league_high_odds_ranking:
            high_odds = self.league_high_odds_ranking[league]
        else:
            # 合并所有联赛的高倍比分
            all_high_odds = []
            for lfreq in self.league_freq.values():
                for score, freq in lfreq.items():
                    if score in self.HIGH_ODDS_SCORES:
                        all_high_odds.append((score, freq))
            all_high_odds.sort(key=lambda x: -x[1])
            high_odds = all_high_odds[:10]
        
        for score, freq in high_odds:
            recommendations.append({
                'score': score,
                'frequency': freq,
                'frequency_text': f"每{int(1/freq)}场出现1次",
                'odds_estimate': self._estimate_odds(score),
                'strategy': '进取'
            })
        
        return recommendations[:4]
    
    def _estimate_odds(self, score: str) -> str:
        """估算比分赔率"""
        freq = self.global_freq.get(score, 0.01)
        estimated = 1 / freq if freq > 0 else 20
        if estimated < 5:
            return f"{estimated:.1f}-{estimated*1.3:.1f}倍"
        elif estimated < 15:
            return f"{estimated:.0f}-{estimated*1.5:.0f}倍"
        else:
            return f"{estimated:.0f}-{estimated*1.8:.0f}倍"
    
    def predict_score(self, match: Dict) -> Tuple[str, List[str]]:
        """
        预测比分
        返回: (最可能比分, 前3可能比分列表)
        """
        try:
            league = match.get('赛事', '')
            league_code = self._league_name_to_code(league)
            
            # 获取联赛top比分
            top_scores = self.get_league_top_scores(league_code, 3)
            if not top_scores:
                top_scores = self.get_global_top_scores(3)
            
            if top_scores:
                top3 = [s[0] for s in top_scores]
                return top3[0], top3
            
            return '1:1', ['1:1', '2:1', '1:0']
            
        except Exception as e:
            logger.error(f"比分预测失败: {e}")
            return '1:1', ['1:1', '2:1', '1:0']
    
    def _league_name_to_code(self, league_name: str) -> Optional[str]:
        """联赛名转代码"""
        reverse_map = {v: k for k, v in self.league_names.items()}
        return reverse_map.get(league_name)
    
    def get_recommendations_for_match(self, match: Dict) -> Dict:
        """
        获取比赛推荐
        返回包含保守和进取两种策略
        """
        league = match.get('赛事', '')
        league_code = self._league_name_to_code(league)
        
        return {
            'league': league,
            'home': match.get('主队', ''),
            'away': match.get('客队', ''),
            'conservative': self.get_conservative_recommendations(league_code),
            'high_odds': self.get_high_odds_recommendations(league_code)
        }


# 测试
if __name__ == '__main__':
    predictor = ScorePredictor()
    
    print("=== 全局最常见比分 TOP5 ===")
    for score, freq in predictor.get_global_top_scores(5):
        print(f"  {score}: {freq*100:.1f}%")
    
    print("\n=== 英超最常见比分 TOP5 ===")
    for score, freq in predictor.get_league_top_scores('en.1', 5):
        print(f"  {score}: {freq*100:.1f}%")
    
    print("\n=== 意甲高倍波胆推荐 ===")
    for rec in predictor.get_high_odds_recommendations('it.1'):
        print(f"  {rec['score']} ({rec['odds_estimate']}) - {rec['frequency_text']}")
    
    print("\n=== 测试比赛推荐 ===")
    test_match = {'赛事': '意甲', '主队': '尤文', '客队': '国米'}
    rec = predictor.get_recommendations_for_match(test_match)
    print(f"联赛: {rec['league']}")
    print(f"保守: {[r['score'] for r in rec['conservative']]}")
    print(f"进取: {[r['score'] for r in rec['high_odds']]}")