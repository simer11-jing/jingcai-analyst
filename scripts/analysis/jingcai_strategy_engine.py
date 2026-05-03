#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
竞彩策略引擎 - 核心策略模块
整合赔率分析、联赛筛选、xG预测、ML预测
用于所有竞彩定时任务
"""

import json
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Tuple, Optional

logger = logging.getLogger('strategy_engine')


class StrategyEngine:
    """竞彩策略引擎"""
    
    def __init__(self):
        self._load_data()
        self._build_strategies()
    
    def _load_data(self):
        """加载数据"""
        # 联赛统计
        league_stats_path = '/home/jinghao/.openclaw/workspace/self-improving/jingcai/league_stats.json'
        if Path(league_stats_path).exists():
            with open(league_stats_path) as f:
                self.league_stats = json.load(f)
        else:
            self.league_stats = {}
        
        # xG数据
        try:
            from jingcai_xg_predictor import XGPredictor
            self.xg_predictor = XGPredictor()
        except:
            self.xg_predictor = None
        
        # 比分预测
        try:
            from jingcai_score_predictor import ScorePredictor
            self.score_predictor = ScorePredictor()
        except:
            self.score_predictor = None
    
    def _load_dynamic_conf(self):
        """加载动态校准的联赛置信度（已被闭环管线调整过的）"""
        conf_path = Path('/home/jinghao/.openclaw/workspace/self-improving/jingcai/league_confidence.json')
        if conf_path.exists():
            try:
                with open(conf_path) as f:
                    return json.load(f)
            except:
                pass
        return {}

    def _build_strategies(self):
        """构建策略规则（优先使用动态校准数据）"""
        dynamic_conf = self._load_dynamic_conf()

        # 赔率区间策略
        self.ODDS_STRATEGY = {
            'safe': {'max': 1.35, 'label': '🟢稳胆', 'win_rate': 0.75},
            'high_value': {'max': 1.50, 'label': '🟡高价值', 'win_rate': 0.70},
            'risk': {'max': 2.00, 'label': '⚠️风险区', 'win_rate': 0.43},
            'cold': {'max': 100, 'label': '🔴冷门区', 'win_rate': 0.35}
        }
        
        # 联赛优先级（基础值，会被 league_confidence.json 动态覆盖）
        self.LEAGUE_PRIORITY = {
            '英超': {'score': 100, 'tag': '✅推荐', 'note': '主场稳定'},
            '德甲': {'score': 85, 'tag': '✅推荐', 'note': '主场强势'},
            '挪超': {'score': 100, 'tag': '✅推荐', 'note': '数据准确'},
            '瑞超': {'score': 100, 'tag': '✅推荐', 'note': '数据准确'},
            '荷兰杯': {'score': 100, 'tag': '✅推荐', 'note': '数据准确'},
            '英冠': {'score': 100, 'tag': '✅推荐', 'note': '主场强势'},
            '意甲': {'score': 60, 'tag': '⚠️注意', 'note': '平局多'},
            'K联赛': {'score': 60, 'tag': '⚠️注意', 'note': '平局多'},
            '西甲': {'score': 55, 'tag': '⚠️注意', 'note': '客场差'},
            '法甲': {'score': 30, 'tag': '❌避开', 'note': '冷门多'},
            '葡超': {'score': 30, 'tag': '❌避开', 'note': '冷门多'},
            '美职': {'score': 30, 'tag': '❌避开', 'note': '准确率低'},
            'J联赛': {'score': 30, 'tag': '❌避开', 'note': '准确率低'},
            '澳超': {'score': 30, 'tag': '❌避开', 'note': '准确率低'},
            '日职': {'score': 25, 'tag': '❌避开', 'note': '联赛特殊性'},
            '沙特联': {'score': 25, 'tag': '❌避开', 'note': '联赛特殊性'},
            '芬兰超': {'score': 20, 'tag': '❌避开', 'note': '数据不足'},
            '解放者杯': {'score': 20, 'tag': '❌避开', 'note': '外战因素'},
        }
        # 动态覆盖：用校准后的 base 值调整 score
        if dynamic_conf:
            for league, dc in dynamic_conf.items():
                if league in self.LEAGUE_PRIORITY and 'base' in dc:
                    dynamic_score = int(dc['base'] * 100)
                    old_score = self.LEAGUE_PRIORITY[league]['score']
                    # 只在动态分数比原始高时更新（数据驱动的乐观调整）
                    self.LEAGUE_PRIORITY[league]['score'] = max(old_score, dynamic_score)
                    self.LEAGUE_PRIORITY[league]['safeOdds'] = dc.get('safeOdds', 1.35)
                    self.LEAGUE_PRIORITY[league]['note'] += f' [auto: base={dc["base"]:.2f}]'
                elif 'base' in dc:
                    # 新增联赛
                    tag = '✅推荐' if dc['base'] > 0.90 else '⚠️注意' if dc['base'] > 0.80 else '❌避开'
                    self.LEAGUE_PRIORITY[league] = {
                        'score': int(dc['base'] * 100),
                        'tag': tag,
                        'note': f'自动校准 base={dc["base"]:.2f}',
                        'safeOdds': dc.get('safeOdds', 1.35)
                    }
        
        # 玩法推荐
        self.PLAY_STRATEGY = {
            '1x2': {
                'safe': '主胜',
                'high_value': '主胜/平',
                'risk': '谨慎',
                'cold': '博冷/平'
            },
            'score': {
                'conservative': ['1:1', '2:1', '1:0', '0:0'],
                'aggressive': ['2:2', '3:2', '3:3', '0:4']
            },
            'total': {
                'conservative': '2-3球',
                'aggressive': '4-6球'
            }
        }
    
    def get_odds_strategy(self, odds: float, is_home: bool = True) -> Dict:
        """根据赔率获取策略"""
        for key, strategy in self.ODDS_STRATEGY.items():
            if odds < strategy['max']:
                return {
                    'type': key,
                    'label': strategy['label'],
                    'win_rate': strategy['win_rate'],
                    'recommendation': '胜' if is_home else '负' if not is_home else '平'
                }
        return {'type': 'cold', 'label': '🔴冷门区', 'win_rate': 0.35}
    
    def get_league_strategy(self, league: str) -> Dict:
        """获取联赛策略"""
        return self.LEAGUE_PRIORITY.get(league, {
            'score': 50, 'tag': '❓未知', 'note': '请确认联赛'
        })
    
    def analyze_match(self, match: Dict) -> Dict:
        """完整分析一场比赛"""
        league = match.get('赛事', '')
        home = match.get('主队', '')
        away = match.get('客队', '')
        
        try:
            odds_home = float(match.get('胜', 0))
            odds_draw = float(match.get('平', 0))
            odds_away = float(match.get('负', 0))
        except:
            return {'error': '赔率数据异常'}
        
        # 赔率分析
        min_odds = min(odds_home, odds_draw, odds_away)
        
        # 确定投注方向和赔率
        if odds_home <= odds_away:
            bet_direction = '主胜'
            bet_odds = odds_home
            is_home_bet = True
        else:
            bet_direction = '客胜'
            bet_odds = odds_away
            is_home_bet = False
        
        # 赔率策略分类
        odds_strategy = self.get_odds_strategy(bet_odds, is_home_bet)
        
        # 联赛策略
        league_strategy = self.get_league_strategy(league)
        
        # xG预测
        xg_prediction = None
        if self.xg_predictor:
            xg_prediction = self.xg_predictor.predict_with_xg(home, away)
        
        # 比分预测
        score_prediction = None
        if self.score_predictor:
            score_prediction = self.score_predictor.predict_score({
                '赛事': league, '主队': home, '客队': away
            })
        
        # ========== 综合评分 ==========
        # 赔率隐含概率 (庄家抽水后)
        implied_prob = (1 / bet_odds) * 0.92 if bet_odds > 0 else 0
        
        # 联赛历史准确率
        league_accuracy = league_strategy['score'] / 100
        
        # 赔率区间历史表现
        odds_accuracy = odds_strategy['win_rate']
        
        # 综合评分 = 赔率隐含概率 * 联赛准确率 * 赔率区间历史表现 * 100
        # 这反映的是：考虑到联赛特点和赔率区间的历史表现，这个投注的预期价值
        
        # 简化评分：联赛权重 + 赔率价值
        # 赔率价值：赔率越高潜在回报越大，但历史准确率越低
        odds_value_score = min(implied_prob * 1.5, 1.0)  # 赔率价值，1.5倍权重因为赔率比准确率重要
        
        # 综合评分
        final_score = (odds_value_score * 0.4 + league_accuracy * 0.6) * 100
        
        # 投注建议级别
        if final_score >= 75 and odds_strategy['type'] in ['safe', 'high_value']:
            bet_level = '🟢强烈推荐'
        elif final_score >= 60 and odds_strategy['type'] != 'cold':
            bet_level = '🟡可以关注'
        elif final_score >= 45:
            bet_level = '⚠️谨慎投注'
        else:
            bet_level = '🔴建议避开'
        
        return {
            'match': f"{home} vs {away}",
            'league': league,
            'league_strategy': league_strategy,
            'odds': {'home': odds_home, 'draw': odds_draw, 'away': odds_away},
            'odds_strategy': odds_strategy,
            'bet_direction': bet_direction,
            'bet_odds': bet_odds,
            'xg_prediction': xg_prediction,
            'score_prediction': score_prediction,
            'final_score': final_score,
            'bet_level': bet_level,
            'recommendations': self._generate_recommendations(match, odds_strategy, league_strategy)
        }
    
    def _generate_recommendations(self, match: Dict, odds_strategy: Dict, league_strategy: Dict) -> List[Dict]:
        """生成投注建议"""
        recommendations = []
        
        league = match.get('赛事', '')
        try:
            odds_home = float(match.get('胜', 0))
            odds_draw = float(match.get('平', 0))
            odds_away = float(match.get('负', 0))
        except:
            return recommendations
        
        # 胜平负建议
        if odds_strategy['type'] in ['safe', 'high_value']:
            recommendations.append({
                'play': '胜平负',
                'bet': '主胜' if odds_home < odds_away else '客胜',
                'odds': odds_home if odds_home < odds_away else odds_away,
                'strategy': odds_strategy['label']
            })
        
        # 波胆建议
        if league_strategy['score'] >= 60:
            recommendations.append({
                'play': '比分',
                'bet': '1:1',
                'odds': '~8倍',
                'strategy': '保守'
            })
            if odds_strategy['type'] in ['risk', 'cold']:
                recommendations.append({
                    'play': '比分',
                    'bet': '2:2',
                    'odds': '~15倍',
                    'strategy': '进取'
                })
        
        return recommendations
    
    def analyze_all_matches(self, matches: List[Dict]) -> Dict:
        """分析所有比赛"""
        results = []
        
        for match in matches:
            analysis = self.analyze_match(match)
            if 'error' not in analysis:
                results.append(analysis)
        
        # 按综合评分排序
        results.sort(key=lambda x: -x['final_score'])
        
        # 分类
        strong_recommend = [r for r in results if r['final_score'] >= 70]
        medium_recommend = [r for r in results if 50 <= r['final_score'] < 70]
        risky = [r for r in results if r['final_score'] < 50]
        
        return {
            'total': len(results),
            'strong_recommend': strong_recommend,
            'medium_recommend': medium_recommend,
            'risky': risky,
            'all': results
        }
    
    def generate_strategy_report(self, matches: List[Dict]) -> str:
        """生成策略驱动报告"""
        analysis = self.analyze_all_matches(matches)
        
        lines = []
        lines.append("📊 **竞彩策略分析报告**")
        lines.append("")
        lines.append(f"总比赛数: {analysis['total']}")
        lines.append(f"🟢强烈推荐: {len(analysis['strong_recommend'])}场")
        lines.append(f"🟡可关注: {len(analysis['medium_recommend'])}场")
        lines.append(f"⚠️谨慎投注: {len(analysis['risky'])}场")
        lines.append("")
        
        # 强烈推荐
        if analysis['strong_recommend']:
            lines.append("🟢 **强烈推荐**")
            for r in analysis['strong_recommend']:
                lines.append(f"  {r['match']} ({r['league']})")
                lines.append(f"    赔率: {r['bet_direction']}@{r['bet_odds']}")
                lines.append(f"    评分: {r['final_score']:.0f}/100 | {r['bet_level']}")
                lines.append(f"    {r['league_strategy']['tag']} {r['league_strategy']['note']}")
                if r.get('xg_prediction', {}).get('has_xg_data'):
                    xg = r['xg_prediction']
                    lines.append(f"    xG: {xg.get('home_xg', '?')}-{xg.get('away_xg', '?')}")
                lines.append("")
        
        # 可关注
        if analysis['medium_recommend']:
            lines.append("🟡 **可以关注**")
            for r in analysis['medium_recommend'][:5]:
                lines.append(f"  {r['match']} ({r['league']}) - {r['bet_direction']}@{r['bet_odds']}")
            lines.append("")
        
        # 投注组合建议
        if analysis['strong_recommend']:
            lines.append("💡 **投注组合建议**")
            
            # 2串1稳单
            if len(analysis['strong_recommend']) >= 1:
                legs = []
                total_odds = 1.0
                for r in analysis['strong_recommend'][:2]:
                    legs.append(f"{r['bet_direction']}@{r['bet_odds']}")
                    total_odds *= r['bet_odds']
                lines.append(f"  🟢 稳单2串1: {' + '.join(legs)} = {total_odds:.2f}倍")
            
            # 高倍3串1
            if len(analysis['all']) >= 3:
                legs = []
                total_odds = 1.0
                for r in analysis['all'][:3]:
                    legs.append(f"{r['bet_direction']}@{r['bet_odds']}")
                    total_odds *= r['bet_odds']
                lines.append(f"  🔴 高倍3串1: {' + '.join(legs)} = {total_odds:.2f}倍")
            
            lines.append("")
        
        return "\n".join(lines)


def main():
    """测试"""
    from jczq_scraper import JczqScraper
    
    engine = StrategyEngine()
    
    scraper = JczqScraper()
    matches = scraper.fetch_odds()
    
    if matches:
        report = engine.generate_strategy_report(matches)
        print(report)


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    main()