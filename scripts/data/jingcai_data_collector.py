#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
竞彩数据收集器 - 每天自动保存赔率和赛果数据
用法: python3 jingcai_data_collector.py
Cron: 每天凌晨1点收集前一天赛果，下午3点收集当天赔率
"""

import sys
import json
import os
import logging
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, '/home/jinghao/.openclaw/agents/main')
from jczq_scraper import JczqScraper

# 配置
DATA_DIR = Path('/home/jinghao/.openclaw/workspace/self-improving/jingcai/history')
DATA_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s'
)
logger = logging.getLogger('data_collector')


def collect_odds():
    """收集当前赔率数据"""
    logger.info("开始收集赔率数据...")
    
    scraper = JczqScraper()
    odds = scraper.fetch_odds()
    
    if not odds:
        logger.warning("未获取到赔率数据")
        return
    
    date_str = datetime.now().strftime('%Y-%m-%d')
    filename = DATA_DIR / f'odds-{date_str}.json'
    
    # 如果文件已存在，合并数据
    existing_data = []
    if filename.exists():
        with open(filename, 'r', encoding='utf-8') as f:
            raw_data = json.load(f)
            # 支持两种格式：直接是列表 或 {"matches": [...], "date": ...}
            if isinstance(raw_data, list):
                existing_data = raw_data
            elif isinstance(raw_data, dict):
                existing_data = raw_data.get('matches', raw_data.get('data', []))
    
    # 去重合并
    existing_ids = {m.get('序号') for m in existing_data}
    new_matches = [m for m in odds if m.get('序号') not in existing_ids]
    
    all_matches = existing_data + new_matches
    
    # 保存
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump({
            'date': date_str,
            'collected_at': datetime.now().isoformat(),
            'count': len(all_matches),
            'matches': all_matches
        }, f, ensure_ascii=False, indent=2)
    
    logger.info(f"保存 {len(all_matches)} 场赔率数据到 {filename}")


def collect_results():
    """收集赛果数据"""
    logger.info("开始收集赛果数据...")
    
    scraper = JczqScraper()
    results = scraper.fetch_results()
    
    if not results:
        logger.warning("未获取到赛果数据")
        return
    
    date_str = datetime.now().strftime('%Y-%m-%d')
    filename = DATA_DIR / f'results-{date_str}.json'
    
    # 如果文件已存在，合并数据
    existing_data = []
    if filename.exists():
        with open(filename, 'r', encoding='utf-8') as f:
            raw_data = json.load(f)
            # 处理不同格式
            if isinstance(raw_data, list):
                existing_data = raw_data
            elif isinstance(raw_data, dict):
                existing_data = raw_data.get('results', raw_data.get('data', raw_data.get('matches', [])))
    
    # 去重合并
    existing_ids = {m.get('序号') for m in existing_data}
    new_results = [m for m in results if m.get('序号') not in existing_ids]
    
    all_results = existing_data + new_results
    
    # 保存
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump({
            'date': date_str,
            'collected_at': datetime.now().isoformat(),
            'count': len(all_results),
            'results': all_results
        }, f, ensure_ascii=False, indent=2)
    
    logger.info(f"保存 {len(all_results)} 场赛果数据到 {filename}")


def consolidate_monthly():
    """合并月度数据"""
    logger.info("开始合并月度数据...")
    
    current_month = datetime.now().strftime('%Y-%m')
    monthly_file = DATA_DIR / f'monthly-{current_month}.json'
    
    # 收集当月所有数据
    all_odds = []
    all_results = []
    
    for file in DATA_DIR.glob('odds-*.json'):
        if current_month in file.name:
            with open(file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                all_odds.extend(data.get('matches', []))
    
    for file in DATA_DIR.glob('results-*.json'):
        if current_month in file.name:
            with open(file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                all_results.extend(data.get('results', []))
    
    # 去重
    unique_odds = {m['序号']: m for m in all_odds}.values()
    unique_results = {m['序号']: m for m in all_results}.values()
    
    # 保存月度汇总
    with open(monthly_file, 'w', encoding='utf-8') as f:
        json.dump({
            'month': current_month,
            'generated_at': datetime.now().isoformat(),
            'odds_count': len(unique_odds),
            'results_count': len(unique_results),
            'odds': list(unique_odds),
            'results': list(unique_results)
        }, f, ensure_ascii=False, indent=2)
    
    logger.info(f"月度汇总: {len(unique_odds)} 场赔率, {len(unique_results)} 场赛果")


def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='竞彩数据收集器')
    parser.add_argument('--odds', action='store_true', help='收集赔率数据')
    parser.add_argument('--results', action='store_true', help='收集赛果数据')
    parser.add_argument('--consolidate', action='store_true', help='合并月度数据')
    
    args = parser.parse_args()
    
    if args.odds:
        collect_odds()
    elif args.results:
        collect_results()
    elif args.consolidate:
        consolidate_monthly()
    else:
        # 默认：收集赔率和赛果
        collect_odds()
        collect_results()


if __name__ == '__main__':
    main()
