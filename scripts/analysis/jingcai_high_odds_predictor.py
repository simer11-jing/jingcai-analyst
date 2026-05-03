#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
竞彩博单高倍预测策略
与稳单对冲的多玩法预测：胜平负、让球、半全场、比分
"""

import logging
from typing import Dict, List, Tuple
from itertools import product

logger = logging.getLogger('high_odds_predictor')


class HighOddsPredictor:
    """博单高倍预测器"""
    
    def __init__(self):
        # 平局高发联赛
        self.draw_leagues = ['意甲', '法甲', '德乙', '英冠']
        
        # 冷门高发联赛
        self.upset_leagues = ['法甲', '葡超', '美职', 'J联赛', '澳超']
        
        # 半全场组合
        self.half_full_options = [
            '胜-胜', '胜-平', '胜-负',
            '平-胜', '平-平', '平-负',
            '负-胜', '负-平', '负-负'
        ]
    
    def predict_high_odds(self, match: Dict) -> Dict:
        """
        预测高倍玩法
        返回：{
            '胜平负': [...],
            '让球': [...],
            '半全场': [...],
            '比分': [...],
            '推荐理由': ...
        }
        """
        try:
            win_odds = float(match.get('胜', 0))
            draw_odds = float(match.get('平', 0))
            lose_odds = float(match.get('负', 0))
            league = match.get('赛事', '')
            handicap = match.get('让球', '')
            
            if win_odds == 0:
                return {}
            
            result = {
                '胜平负': [],
                '让球': [],
                '半全场': [],
                '比分': [],
                '推荐理由': []
            }
            
            # 1. 胜平平高倍推荐
            # 平局高倍（赔率>3.0）
            if draw_odds > 3.0 and draw_odds < 4.0:
                if league in self.draw_leagues or (win_odds > 1.8 and lose_odds > 1.8):
                    result['胜平负'].append(f"平@{draw_odds:.2f}")
                    result['推荐理由'].append("平局高价值")
            
            # 冷门方向
            if win_odds > 2.5 and lose_odds < 2.0:
                result['胜平负'].append(f"主胜@{win_odds:.2f}(冷门)")
                result['推荐理由'].append("主胜冷门")
            elif lose_odds > 2.5 and win_odds < 2.0:
                result['胜平负'].append(f"客胜@{lose_odds:.2f}(冷门)")
                result['推荐理由'].append("客胜冷门")
            
            # 2. 让球高倍
            # 受让方打出
            if handicap.startswith('+'):
                # 主队受让
                if win_odds > 2.0:
                    result['让球'].append("让胜(受让方打出)")
            elif handicap.startswith('-'):
                # 主队让球
                if lose_odds > 2.0:
                    result['让球'].append("让负(受让方打出)")
            
            # 3. 半全场高倍
            # 领先后被追平/逆转
            if win_odds < 2.0 and draw_odds < 4.0:
                result['半全场'].append("胜-平@15+")
                result['半全场'].append("平-平@6+")
            if lose_odds < 2.0 and draw_odds < 4.0:
                result['半全场'].append("负-平@15+")
                result['半全场'].append("平-平@6+")
            
            # 半场平全场分胜负
            if draw_odds < 3.5:
                result['半全场'].append("平-胜@5+")
                result['半全场'].append("平-负@5+")
            
            # 4. 比分高倍
            # 平局比分
            if draw_odds < 4.0:
                result['比分'].append("1:1@6+")
                result['比分'].append("0:0@8+")
                result['比分'].append("2:2@12+")
            
            # 冷门比分
            if win_odds > 2.0:
                result['比分'].append(f"1:0@8+")
                result['比分'].append(f"2:1@8+")
            if lose_odds > 2.0:
                result['比分'].append(f"0:1@8+")
                result['比分'].append(f"1:2@8+")
            
            # 大比分冷门
            if league in self.upset_leagues:
                result['比分'].append("0:2@10+")
                result['比分'].append("2:0@10+")
            
            return result
            
        except Exception as e:
            logger.error(f"高倍预测失败: {e}")
            return {}
    
    def get_combo_recommendation(self, matches: List[Dict]) -> Dict:
        """
        获取稳单+博单组合推荐
        """
        safe_picks = []  # 稳胆
        high_odds_picks = []  # 高倍博单
        
        for m in matches:
            try:
                win_odds = float(m.get('胜', 0))
                lose_odds = float(m.get('负', 0))
                min_odds = min(win_odds, lose_odds)
                league = m.get('赛事', '')
                
                # 稳胆：赔率<1.50 + 高价值联赛
                if min_odds < 1.50 and league in ['英超', '英冠', '德甲', '瑞超', '挪超']:
                    safe_picks.append(m)
                
                # 高倍候选：赔率>2.0 或 平局高价值
                draw_odds = float(m.get('平', 0))
                if min_odds > 2.0 or (draw_odds > 3.0 and draw_odds < 4.0):
                    high_odds_picks.append(m)
                    
            except:
                continue
        
        return {
            'safe_picks': safe_picks[:3],  # 最多3个稳胆
            'high_odds_picks': high_odds_picks[:5],  # 最多5个高倍候选
        }


# 测试
if __name__ == '__main__':
    predictor = HighOddsPredictor()
    
    test_match = {
        '序号': '001', '赛事': '意甲', '主队': 'AC米兰', '客队': '尤文图斯',
        '胜': '2.60', '平': '3.00', '负': '2.43', '让球': '-1'
    }
    
    result = predictor.predict_high_odds(test_match)
    print(f"AC米兰 vs 尤文图斯 高倍预测:")
    for key, value in result.items():
        if value:
            print(f"  {key}: {value}")
