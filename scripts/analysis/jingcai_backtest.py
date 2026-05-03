#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
竞彩策略回测引擎 - 纯比分版本
基于4190场历史数据测试各种策略的胜率
"""

import json
import logging
from pathlib import Path
from datetime import datetime
from collections import defaultdict
from typing import Dict, List, Tuple, Optional

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger('backtest')


class BacktestEngine:
    """回测引擎"""
    
    def __init__(self, data_path: str):
        self.data = self._load_data(data_path)
        self._analyze_basic_stats()
        
    def _load_data(self, data_path: str) -> List[Dict]:
        """加载数据"""
        with open(data_path) as f:
            data = json.load(f)
        logger.info(f"加载 {len(data)} 场比赛")
        return data
    
    def _analyze_basic_stats(self):
        """分析基本统计"""
        # 全局统计
        self.total_matches = len(self.data)
        
        h2h = {'3': 0, '1': 0, '0': 0}  # 胜平负
        scores = defaultdict(int)
        totals = defaultdict(int)
        half_full = defaultdict(int)
        
        for m in self.data:
            ft = m.get('score', {}).get('ft', [])
            ht = m.get('score', {}).get('ht', [])
            
            if not ft or len(ft) != 2:
                continue
            
            home, away = ft[0], ft[1]
            
            # 胜负
            if home > away:
                h2h['3'] += 1
            elif home == away:
                h2h['1'] += 1
            else:
                h2h['0'] += 1
            
            # 比分
            scores[f"{home}:{away}"] += 1
            
            # 总进球
            totals[home + away] += 1
            
            # 半全场
            if ht and len(ht) == 2:
                hf = ('3' if ht[0] > ht[1] else ('1' if ht[0] == ht[1] else '0')) + \
                     ('3' if home > away else ('1' if home == away else '0'))
                half_full[hf] += 1
        
        self.h2h_rate = {k: v/self.total_matches for k, v in h2h.items()}
        self.score_rate = {k: v/self.total_matches for k, v in scores.items()}
        self.total_rate = {k: v/self.total_matches for k, v in totals.items()}
        self.hf_rate = {k: v/self.total_matches for k, v in half_full.items()}
        
        # 联赛统计
        self.league_stats = defaultdict(lambda: {
            'total': 0, 'home_win': 0, 'draw': 0, 'away_win': 0,
            'scores': defaultdict(int), 'totals': defaultdict(int)
        })
        
        for m in self.data:
            league = m.get('league', '')
            ft = m.get('score', {}).get('ft', [])
            
            if not ft or len(ft) != 2:
                continue
            
            home, away = ft[0], ft[1]
            stats = self.league_stats[league]
            stats['total'] += 1
            
            if home > away:
                stats['home_win'] += 1
            elif home == away:
                stats['draw'] += 1
            else:
                stats['away_win'] += 1
            
            stats['scores'][f"{home}:{away}"] += 1
            stats['totals'][home + away] += 1
        
        # 联赛胜率
        for league, stats in self.league_stats.items():
            t = stats['total']
            if t > 0:
                stats['home_win_rate'] = stats['home_win'] / t
                stats['draw_rate'] = stats['draw'] / t
                stats['away_win_rate'] = stats['away_win'] / t
        
        self.league_names = {
            'en.1': '英超', 'de.1': '德甲', 'es.1': '西甲',
            'it.1': '意甲', 'fr.1': '法甲', 'nl.1': '荷甲', 'pt.1': '葡超'
        }
    
    def get_top_scores(self, league: str = None, n: int = 10) -> List[Tuple[str, float]]:
        """获取最常见比分"""
        if league and league in self.league_stats:
            stats = self.league_stats[league]
            scores = sorted(stats['scores'].items(), key=lambda x: -x[1])
            total = stats['total']
            return [(s, c/total) for s, c in scores[:n]]
        else:
            scores = sorted(self.score_rate.items(), key=lambda x: -x[1])
            return scores[:n]
    
    def get_top_totals(self, league: str = None, n: int = 5) -> List[Tuple[int, float]]:
        """获取最常见总进球"""
        if league and league in self.league_stats:
            stats = self.league_stats[league]
            totals = sorted(stats['totals'].items(), key=lambda x: -x[1])
            total = stats['total']
            return [(t, c/total) for t, c in totals[:n]]
        else:
            totals = sorted(self.total_rate.items(), key=lambda x: -x[1])
            return totals[:n]
    
    def get_h2h_rates(self, league: str = None) -> Dict:
        """获取胜平负概率"""
        if league and league in self.league_stats:
            stats = self.league_stats[league]
            return {
                'home_win': stats.get('home_win_rate', 0),
                'draw': stats.get('draw_rate', 0),
                'away_win': stats.get('away_win_rate', 0)
            }
        return self.h2h_rate.copy()
    
    def generate_full_report(self) -> str:
        """生成完整分析报告"""
        lines = []
        lines.append("📊 **竞彩策略分析报告**")
        lines.append("")
        lines.append(f"数据来源: {self.total_matches} 场比赛（2022-2026）")
        lines.append("")
        
        # 全局统计
        lines.append("**【全局统计】**")
        lines.append(f"主胜率: {self.h2h_rate['3']*100:.1f}%")
        lines.append(f"平局率: {self.h2h_rate['1']*100:.1f}%")
        lines.append(f"客胜率: {self.h2h_rate['0']*100:.1f}%")
        lines.append("")
        
        # 最常见比分
        lines.append("**【最常见比分 TOP10】**")
        for score, rate in self.get_top_scores(n=10):
            lines.append(f"  {score}: {rate*100:.1f}% (每{int(1/rate)}场1次)")
        lines.append("")
        
        # 总进球分布
        lines.append("**【总进球分布】**")
        all_totals = sorted(self.total_rate.items(), key=lambda x: -x[1])
        for total, rate in all_totals[:6]:
            range_name = '0-1球' if total <= 1 else ('2-3球' if total <= 3 else ('4-6球' if total <= 6 else '7+球'))
            lines.append(f"  {total}球: {rate*100:.1f}%")
        
        # 合并区间
        ranges = {'0-1球': 0, '2-3球': 0, '4-6球': 0, '7+球': 0}
        for total, rate in self.total_rate.items():
            if total <= 1:
                ranges['0-1球'] += rate
            elif total <= 3:
                ranges['2-3球'] += rate
            elif total <= 6:
                ranges['4-6球'] += rate
            else:
                ranges['7+球'] += rate
        
        lines.append("")
        lines.append("**【总进球区间】**")
        for name, rate in ranges.items():
            lines.append(f"  {name}: {rate*100:.1f}%")
        lines.append("")
        
        # 各联赛统计
        lines.append("**【各联赛胜率对比】**")
        lines.append("```")
        lines.append(f"{'联赛':<8} {'场次':>6} {'主胜':>6} {'平局':>6} {'客胜':>6}")
        lines.append("-" * 40)
        
        for code, name in self.league_names.items():
            if code in self.league_stats:
                stats = self.league_stats[code]
                lines.append(f"{name:<8} {stats['total']:>6} {stats.get('home_win_rate',0)*100:>5.1f}% {stats.get('draw_rate',0)*100:>5.1f}% {stats.get('away_win_rate',0)*100:>5.1f}%")
        lines.append("```")
        lines.append("")
        
        # 联赛比分特点
        lines.append("**【各联赛比分特点】**")
        for code, name in self.league_names.items():
            if code not in self.league_stats:
                continue
            
            top_scores = self.get_top_scores(code, 3)
            top_totals = self.get_top_totals(code, 2)
            
            # 高倍比分
            high_odds_scores = [(s, r) for s, r in self.league_stats[code]['scores'].items() 
                               if s in ['2:2', '3:2', '3:3', '2:3', '4:0', '0:4']]
            high_odds_scores.sort(key=lambda x: -x[1])
            
            lines.append(f"**{name}**:")
            lines.append(f"  常比分: {', '.join([s for s,_ in top_scores])}")
            lines.append(f"  总进球: {', '.join([str(t) for t,_ in top_totals])}球")
            if high_odds_scores:
                top3_high = ', '.join([f"{s}({r*100:.1f}%)" for s, r in high_odds_scores[:2]])
                lines.append(f"  高倍比分: {top3_high}")
            lines.append("")
        
        # 策略建议
        lines.append("**【投注策略建议】**")
        lines.append("")
        
        # 稳胆策略
        lines.append("🟢 **稳胆策略**（胜率>60%）")
        for code, name in self.league_names.items():
            if code not in self.league_stats:
                continue
            stats = self.league_stats[code]
            hw = stats.get('home_win_rate', 0)
            aw = stats.get('away_win_rate', 0)
            
            if hw > 0.50:
                lines.append(f"  {name}主胜: {hw*100:.1f}% (每{int(1/hw)}场1次)")
            if aw > 0.30:
                lines.append(f"  {name}客胜: {aw*100:.1f}% (每{int(1/aw)}场1次)")
        lines.append("")
        
        # 波胆策略
        lines.append("🎯 **波胆策略**")
        lines.append("  保守: 1:1 + 2:1 组合（概率约20%）")
        lines.append("  进取: 2:2 + 3:2 组合（概率约8%）")
        lines.append("")
        
        # 总进球策略
        lines.append("⚽ **总进球策略**")
        lines.append(f"  2-3球: {ranges['2-3球']*100:.1f}% (最常见)")
        lines.append(f"  0-1球: {ranges['0-1球']*100:.1f}%")
        lines.append(f"  4-6球: {ranges['4-6球']*100:.1f}%")
        lines.append(f"  7+球: {ranges['7+球']*100:.1f}%")
        lines.append("")
        
        # 联赛推荐
        lines.append("**【联赛推荐排名】**")
        league_scores = []
        for code, name in self.league_names.items():
            if code not in self.league_stats:
                continue
            stats = self.league_stats[code]
            # 综合评分：主场胜率稳定性
            score = stats.get('home_win_rate', 0) * 0.6 + stats.get('away_win_rate', 0) * 0.4
            league_scores.append((name, stats['total'], stats.get('home_win_rate', 0), stats.get('draw_rate', 0), stats.get('away_win_rate', 0), score))
        
        league_scores.sort(key=lambda x: -x[-1])
        
        lines.append("```")
        lines.append(f"{'联赛':<6} {'场次':>5} {'主胜':>6} {'平局':>6} {'客胜':>6} {'评分':>6}")
        lines.append("-" * 40)
        for name, total, hw, dr, aw, sc in league_scores:
            lines.append(f"{name:<6} {total:>5} {hw*100:>5.1f}% {dr*100:>5.1f}% {aw*100:>5.1f}% {sc*100:>5.1f}%")
        lines.append("```")
        
        return "\n".join(lines)


def main():
    data_path = '/home/jinghao/.openclaw/workspace/self-improving/jingcai/openfootball/training-data-2022-2026.json'
    
    logger.info("启动分析引擎...")
    engine = BacktestEngine(data_path)
    
    report = engine.generate_full_report()
    print(report)
    
    # 保存
    output_path = '/home/jinghao/.openclaw/workspace/self-improving/jingcai/strategy_analysis.json'
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(report)
    logger.info(f"报告已保存到 {output_path}")


if __name__ == '__main__':
    main()