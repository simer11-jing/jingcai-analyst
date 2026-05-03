#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
竞彩多玩法混合预测模块
支持：胜平负、比分、让球胜平负、半全场、总进球
输出：稳单（低赔率组合）+ 高倍博单（高赔率组合）
"""

import json
import random
import logging
from pathlib import Path
from typing import Dict, List, Tuple, Optional
from datetime import datetime

logger = logging.getLogger('multi_predictor')


class MultiPlayPredictor:
    """多玩法混合预测器"""
    
    def __init__(self):
        self._load_data()
        self._build_models()
    
    def _load_data(self):
        """加载历史数据"""
        data_path = Path('/home/jinghao/.openclaw/workspace/self-improving/jingcai/openfootball/training-data-2022-2026.json')
        if data_path.exists():
            with open(data_path) as f:
                self.data = json.load(f)
            logger.info(f"加载 {len(self.data)} 场比赛数据")
        else:
            self.data = []
            logger.warning(f"数据文件不存在: {data_path}")
    
    def _build_models(self):
        """构建各玩法模型"""
        if not self.data:
            return
        
        # 1. 比分频率统计
        self.score_freq = {}
        self.total_matches = 0
        for m in self.data:
            ft = m.get('score', {}).get('ft', [])
            if ft and len(ft) == 2:
                score = f"{ft[0]}:{ft[1]}"
                self.score_freq[score] = self.score_freq.get(score, 0) + 1
                self.total_matches += 1
        
        # 计算频率
        self.score_prob = {s: c/self.total_matches for s, c in self.score_freq.items()}
        
        # 2. 总进球分布
        self.total_goals_freq = {}
        for m in self.data:
            ft = m.get('score', {}).get('ft', [])
            if ft and len(ft) == 2:
                total = ft[0] + ft[1]
                self.total_goals_freq[total] = self.total_goals_freq.get(total, 0) + 1
        
        self.total_goals_prob = {t: c/self.total_matches for t, c in self.total_goals_freq.items()}
        
        # 3. 联赛名称映射
        self.league_names = {
            'en.1': '英超', 'de.1': '德甲', 'es.1': '西甲',
            'it.1': '意甲', 'fr.1': '法甲', 'nl.1': '荷甲', 'pt.1': '葡超',
            'be.1': '比甲', 'tr.1': '土超', 'ru.1': '俄超',
            'br.1': '巴甲', 'ar.1': '阿甲'
        }
        
        # 4. 胜平负概率（基于赔率统计的简化模型）
        self.h2h_freq = {'3': 0, '1': 0, '0': 0}  # 胜平负
        for m in self.data:
            ft = m.get('score', {}).get('ft', [])
            if ft and len(ft) == 2:
                if ft[0] > ft[1]:
                    self.h2h_freq['3'] += 1
                elif ft[0] == ft[1]:
                    self.h2h_freq['1'] += 1
                else:
                    self.h2h_freq['0'] += 1
        
        self.h2h_prob = {k: v/self.total_matches for k, v in self.h2h_freq.items()}
        
        # 5. 半全场频率
        self.half_full_freq = {}
        for m in self.data:
            ht = m.get('score', {}).get('ht', [])
            ft = m.get('score', {}).get('ft', [])
            if ht and ft and len(ht) == 2 and len(ft) == 2:
                hf = f"{'3' if ht[0] > ht[1] else ('1' if ht[0] == ht[1] else '0')}" \
                     f"{'3' if ft[0] > ft[1] else ('1' if ft[0] == ft[1] else '0')}"
                self.half_full_freq[hf] = self.half_full_freq.get(hf, 0) + 1
        
        self.half_full_prob = {k: v/self.total_matches for k, v in self.half_full_freq.items()}
        
        # 6. 联赛胜率差异
        self.league_h2h = {}
        for league in set(m.get('league', '') for m in self.data):
            h2h = {'3': 0, '1': 0, '0': 0}
            count = 0
            for m in self.data:
                if m.get('league') == league:
                    ft = m.get('score', {}).get('ft', [])
                    if ft and len(ft) == 2:
                        if ft[0] > ft[1]:
                            h2h['3'] += 1
                        elif ft[0] == ft[1]:
                            h2h['1'] += 1
                        else:
                            h2h['0'] += 1
                        count += 1
            if count > 0:
                self.league_h2h[league] = {k: v/count for k, v in h2h.items()}
    
    def _league_to_code(self, league_name: str) -> Optional[str]:
        """联赛名转代码"""
        reverse_map = {v: k for k, v in self.league_names.items()}
        return reverse_map.get(league_name)
    
    def _estimate_odds(self, probability: float) -> Tuple[float, float]:
        """概率转赔率区间"""
        if probability <= 0:
            return 20.0, 30.0
        odds = 1 / probability
        # 庄家抽水
        margin = 1.1
        adjusted = odds * margin
        return round(adjusted * 0.9, 2), round(adjusted * 1.2, 2)
    
    def predict_1x2(self, league: str = None, home_odds: float = None) -> Dict:
        """预测胜平负"""
        prob = self.h2h_prob.copy()
        
        if league:
            code = self._league_to_code(league)
            if code and code in self.league_h2h:
                prob = self.league_h2h[code].copy()
        
        # 如果有赔率数据，调整概率
        if home_odds and home_odds > 0:
            implied = 1 / home_odds
            prob['3'] = min(prob['3'], implied * 1.1)
        
        return {
            '玩法': '胜平负',
            '选项': [
                {'bet': '胜', 'code': '3', 'prob': round(prob['3'], 3), 'odds_range': self._estimate_odds(prob['3'])},
                {'bet': '平', 'code': '1', 'prob': round(prob['1'], 3), 'odds_range': self._estimate_odds(prob['1'])},
                {'bet': '负', 'code': '0', 'prob': round(prob['0'], 3), 'odds_range': self._estimate_odds(prob['0'])},
            ]
        }
    
    def predict_score(self, league: str = None, n: int = 5) -> Dict:
        """预测比分"""
        freq = self.score_prob.copy()
        
        if league:
            code = self._league_to_code(league)
            if code:
                league_scores = {}
                league_total = 0
                for m in self.data:
                    if m.get('league') == code:
                        ft = m.get('score', {}).get('ft', [])
                        if ft and len(ft) == 2:
                            score = f"{ft[0]}:{ft[1]}"
                            league_scores[score] = league_scores.get(score, 0) + 1
                            league_total += 1
                if league_total > 0:
                    freq = {s: c/league_total for s, c in league_scores.items()}
        
        sorted_scores = sorted(freq.items(), key=lambda x: -x[1])[:n]
        
        return {
            '玩法': '比分',
            '选项': [
                {
                    'score': s,
                    'prob': round(p, 3),
                    'odds_range': self._estimate_odds(p),
                    'freq_text': f"每{int(1/p)}场1次"
                }
                for s, p in sorted_scores
            ]
        }
    
    def predict_handicap(self, league: str = None, handicap: float = 0.0) -> Dict:
        """预测让球胜平负（简化模型）"""
        # 让球盘概率与胜平负类似，但会偏移
        base = self.predict_1x2(league)
        
        # 简化处理：让球对主队不利为正，对主队有利为负
        if handicap > 0:
            # 主队让球（主队需踢得更好）
            adjusted = {'3': base['选项'][0]['prob'] * 0.85, 
                       '1': base['选项'][1]['prob'] * 1.0,
                       '3': base['选项'][2]['prob'] * 1.2}
        else:
            adjusted = base
        
        return {
            '玩法': '让球胜平负',
            '选项': base['选项'].copy()
        }
    
    def predict_half_full(self, league: str = None, n: int = 5) -> Dict:
        """预测半全场"""
        freq = self.half_full_prob.copy()
        
        if league:
            code = self._league_to_code(league)
            if code:
                league_hf = {}
                league_total = 0
                for m in self.data:
                    if m.get('league') == code:
                        ht = m.get('score', {}).get('ht', [])
                        ft = m.get('score', {}).get('ft', [])
                        if ht and ft and len(ht) == 2 and len(ft) == 2:
                            hf = f"{'3' if ht[0] > ht[1] else ('1' if ht[0] == ht[1] else '0')}" \
                                 f"{'3' if ft[0] > ft[1] else ('1' if ft[0] == ft[1] else '0')}"
                            league_hf[hf] = league_hf.get(hf, 0) + 1
                            league_total += 1
                if league_total > 0:
                    freq = {k: v/league_total for k, v in league_hf.items()}
        
        sorted_hf = sorted(freq.items(), key=lambda x: -x[1])[:n]
        
        labels = {'33': '胜胜', '31': '胜平', '30': '胜负',
                  '13': '平胜', '11': '平平', '10': '平负',
                  '03': '负胜', '01': '平负', '00': '负负'}
        
        return {
            '玩法': '半全场',
            '选项': [
                {
                    'bet': labels.get(hf, hf),
                    'code': hf,
                    'prob': round(p, 3),
                    'odds_range': self._estimate_odds(p)
                }
                for hf, p in sorted_hf
            ]
        }
    
    def predict_total_goals(self, league: str = None) -> Dict:
        """预测总进球数"""
        freq = self.total_goals_prob.copy()
        
        if league:
            code = self._league_to_code(league)
            if code:
                league_goals = {}
                league_total = 0
                for m in self.data:
                    if m.get('league') == code:
                        ft = m.get('score', {}).get('ft', [])
                        if ft and len(ft) == 2:
                            total = ft[0] + ft[1]
                            league_goals[total] = league_goals.get(total, 0) + 1
                            league_total += 1
                if league_total > 0:
                    freq = {t: c/league_total for t, c in league_goals.items()}
        
        # 合并为区间
        ranges = [
            ('0-1球', lambda t: t <= 1, 0),
            ('2-3球', lambda t: 2 <= t <= 3, 0),
            ('4-6球', lambda t: 4 <= t <= 6, 0),
            ('7+球', lambda t: t >= 7, 0)
        ]
        
        options = []
        for name, check, _ in ranges:
            prob = sum(p for t, p in freq.items() if check(t))
            if prob > 0:
                options.append({
                    'bet': name,
                    'prob': round(prob, 3),
                    'odds_range': self._estimate_odds(prob)
                })
        
        return {
            '玩法': '总进球',
            '选项': options
        }
    
    def generate_parlays(self, league: str = None, confidence: str = 'both') -> Dict:
        """生成混合投注组合"""
        result = {
            '稳单推荐': [],
            '高倍博单': []
        }
        
        # 获取各玩法预测
        predictions = {
            '1x2': self.predict_1x2(league),
            'score': self.predict_score(league, 8),
            'hf': self.predict_half_full(league, 6),
            'total': self.predict_total_goals(league)
        }
        
        # 稳单策略：选择概率最高的选项组合
        stable_parlay = []
        
        # 胜平负选胜（最高概率）
        for opt in predictions['1x2']['选项']:
            if opt['code'] == '3':
                stable_parlay.append({
                    '玩法': '胜平负',
                    '选择': '胜',
                    '赔率': f"{opt['odds_range'][0]:.2f}"
                })
                break
        
        # 比分选1:1或2:1
        for opt in predictions['score']['选项']:
            if opt['score'] in ['1:1', '2:1', '1:0']:
                stable_parlay.append({
                    '玩法': '比分',
                    '选择': opt['score'],
                    '赔率': f"{opt['odds_range'][0]:.2f}"
                })
                break
        
        # 总进球选2-3球
        for opt in predictions['total']['选项']:
            if opt['bet'] == '2-3球':
                stable_parlay.append({
                    '玩法': '总进球',
                    '选择': '2-3球',
                    '赔率': f"{opt['odds_range'][0]:.2f}"
                })
                break
        
        result['稳单推荐'] = stable_parlay
        
        # 高倍博单策略：选择冷门但有数据支撑的组合
        risky_parlay = []
        
        # 胜平负博平局或负
        h2h_opts = predictions['1x2']['选项']
        if len(h2h_opts) >= 2:
            # 选择赔率较高的（平或负）
            chosen = sorted(h2h_opts, key=lambda x: x['odds_range'][0], reverse=True)[1]
            risky_parlay.append({
                '玩法': '胜平负',
                '选择': chosen['bet'],
                '赔率': f"{chosen['odds_range'][0]:.2f}"
            })
        
        # 比分博2:2或3:2
        for opt in predictions['score']['选项']:
            if opt['score'] in ['2:2', '3:2', '3:3']:
                risky_parlay.append({
                    '玩法': '比分',
                    '选择': opt['score'],
                    '赔率': f"{opt['odds_range'][0]:.2f}"
                })
                break
        
        # 半全场博胜负或负胜
        hf_opts = predictions['hf']['选项']
        for opt in hf_opts:
            if opt['code'] in ['03', '30', '01', '10']:  # 胜负/负胜等
                risky_parlay.append({
                    '玩法': '半全场',
                    '选择': opt['bet'],
                    '赔率': f"{opt['odds_range'][0]:.2f}"
                })
                break
        
        # 总进球博4-6球或7+
        for opt in predictions['total']['选项']:
            if opt['bet'] in ['4-6球', '7+球']:
                risky_parlay.append({
                    '玩法': '总进球',
                    '选择': opt['bet'],
                    '赔率': f"{opt['odds_range'][0]:.2f}"
                })
                break
        
        result['高倍博单'] = risky_parlay[:4]  # 最多4场
        
        # 计算组合赔率
        def calc_combined_odds(legs):
            if not legs:
                return 0
            total = 1.0
            for leg in legs:
                try:
                    total *= float(leg['赔率'])
                except:
                    pass
            return round(total, 2)
        
        result['稳单赔率'] = f"{calc_combined_odds(stable_parlay)} 倍"
        result['高倍赔率'] = f"{calc_combined_odds(risky_parlay)} 倍"
        
        return result
    
    def predict_all(self, league: str = None) -> Dict:
        """输出完整预测报告"""
        return {
            '胜平负': self.predict_1x2(league),
            '比分': self.predict_score(league),
            '半全场': self.predict_half_full(league),
            '总进球': self.predict_total_goals(league),
            '混合投注': self.generate_parlays(league)
        }


def format_report(predictor: MultiPlayPredictor, league: str = None) -> str:
    """格式化预测报告"""
    report_lines = []
    report_lines.append("📊 **竞彩多玩法预测报告**")
    report_lines.append("")
    
    if league:
        report_lines.append(f"联赛: {league}")
        report_lines.append("")
    
    all_pred = predictor.predict_all(league)
    
    # 各玩法预测
    for play_type in ['胜平负', '比分', '半全场', '总进球']:
        data = all_pred[play_type]
        report_lines.append(f"**【{data['玩法']}】**")
        for opt in data['选项'][:3]:  # 只显示前3
            if 'odds_range' in opt:
                report_lines.append(f"  {opt.get('bet', opt.get('score', ''))}: 概率{opt['prob']*100:.1f}% | 赔率{opt['odds_range'][0]:.2f}-{opt['odds_range'][1]:.2f}")
            else:
                report_lines.append(f"  {opt.get('bet', opt.get('score', ''))}: 概率{opt['prob']*100:.1f}%")
        report_lines.append("")
    
    # 混合投注
    parlays = all_pred['混合投注']
    report_lines.append("**【混合投注推荐】**")
    report_lines.append("")
    
    report_lines.append("🟢 稳单（低风险）:")
    for leg in parlays['稳单推荐']:
        report_lines.append(f"  {leg['玩法']} {leg['选择']} @ {leg['赔率']}")
    report_lines.append(f"  → 组合赔率: {parlays['稳单赔率']}")
    report_lines.append("")
    
    report_lines.append("🔴 高倍博单（高回报）:")
    for leg in parlays['高倍博单']:
        report_lines.append(f"  {leg['玩法']} {leg['选择']} @ {leg['赔率']}")
    report_lines.append(f"  → 组合赔率: {parlays['高倍赔率']}")
    
    return "\n".join(report_lines)


# 测试
if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    
    predictor = MultiPlayPredictor()
    
    print("=== 英超多玩法预测 ===")
    print(format_report(predictor, '英超'))
    
    print("\n=== 意甲多玩法预测 ===")
    print(format_report(predictor, '意甲'))
    
    print("\n=== 高倍博单示例 ===")
    parlays = predictor.generate_parlays('意甲')
    print(f"稳单: {parlays['稳单赔率']}")
    print(f"高倍: {parlays['高倍赔率']}")