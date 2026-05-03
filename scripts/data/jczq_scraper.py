#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
竞彩足球爬虫 - 爬取500彩票网数据 (改进版)
功能：
  1. 获取未开赛的赔率数据
  2. 获取已结束比赛的赛果
改进：
  - 添加重试机制 (最多3次)
  - 统一编码处理 (gbk)
  - HTML结构验证
  - 数据验证 (赔率>1.0, 序号格式)
  - 请求间隔 (2秒)
用法:
  python3 jczq_scraper.py              # 默认获取今天/明天的赔率
  python3 jczq_scraper.py --result     # 获取已结束比赛结果
  python3 jczq_scraper.py --json       # JSON格式输出
"""

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup
import sys
import json
import re
import logging
import time
from datetime import datetime
from typing import List, Dict, Optional, Tuple

# 日志配置
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s'
)
logger = logging.getLogger('jczq_scraper')


class JczqScraper:
    """竞彩足球数据爬虫 (改进版)"""
    
    # URLs
    URL_RESULT = "https://zx.500.com/jczq/kaijiang.php"  # 赛果 (500.com)
    URL_ODDS = "https://trade.500.com/jczq/"              # 投注/赔率 (500.com)
    URL_OKOOO_ODDS = "https://www.okooo.com/jingcai/"    # 备用赔率 (okooo)
    URL_SPORTTERY_RESULT = "https://www.sporttery.cn/jc/jsq/kjgg/list.html"  # 备用赛果 (体彩网)

    HEADERS = {
        'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept-Language': 'zh-CN,zh;q=0.9',
    }

    # 配置
    MAX_RETRIES = 3
    FALLBACK_RETRIES = 2  # 备用源最多重试次数
    REQUEST_TIMEOUT = 15
    REQUEST_DELAY = 2.0  # 请求间隔秒数
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(self.HEADERS)
        
        # 配置重试策略
        retry_strategy = Retry(
            total=self.MAX_RETRIES,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
        
        self._last_request_time = 0
    
    def _wait_for_rate_limit(self):
        """请求间隔控制"""
        elapsed = time.time() - self._last_request_time
        if elapsed < self.REQUEST_DELAY:
            time.sleep(self.REQUEST_DELAY - elapsed)
        self._last_request_time = time.time()
    
    def _validate_seq(self, seq: str) -> bool:
        """验证序号格式: 周X001"""
        return bool(re.match(r'^周[一二三四五六日]\d{3}$', seq))
    
    def calc_return_rate(self, odds: Dict[str, float]) -> float:
        """计算庄家返还率: 1 / (1/胜赔 + 1/平赔 + 1/负赔)"""
        try:
            inv_sum = sum(1.0 / odds[k] for k in ['胜', '平', '负'] if odds.get(k, 0) > 1)
            return round(1.0 / inv_sum, 4) if inv_sum > 0 else 0
        except (ZeroDivisionError, KeyError):
            return 0
    
    def calc_kelly_indices(self, odds: Dict[str, float], bet_ratios: Dict[str, float]) -> Dict[str, Optional[float]]:
        """计算凯利指数 = 赔率 × 投注比例，保留4位小数"""
        kelly = {}
        for outcome in ['胜', '平', '负']:
            o = odds.get(outcome, 0)
            r = bet_ratios.get(outcome, 0)
            if o > 0 and r > 0:
                kelly[outcome] = round(o * r, 4)
            else:
                kelly[outcome] = None
        return kelly
    
    def analyze_kelly(self, kelly: Dict[str, Optional[float]], return_rate: float) -> Dict:
        """凯利偏离度分析: 偏离度 = 凯利指数 - 返还率"""
        analysis = {}
        for outcome in ['胜', '平', '负']:
            k = kelly.get(outcome)
            if k is not None and return_rate > 0:
                deviation = round(k - return_rate, 4)
                analysis[outcome] = {
                    '凯利指数': k,
                    '偏离度': deviation,
                    '信号': '价值' if deviation < -0.03 else ('过热' if deviation > 0.02 else '中性')
                }
        return analysis
    
    def _validate_odds(self, odds_str: str) -> Tuple[bool, str]:
        """验证赔率值，返回 (有效, 值)"""
        if not odds_str or odds_str == '-':
            return False, '-'
        try:
            val = float(odds_str)
            if val > 1.0:
                return True, f"{val:.2f}"
            logger.warning("赔率值异常: %s <= 1.0", odds_str)
            return False, '-'
        except ValueError:
            return False, '-'
    
    def fetch_odds(self) -> List[Dict]:
        """获取未开赛的赔率数据 (多源 fallback)"""
        # 源1: 500.com
        matches = self._fetch_odds_500()
        if matches:
            return matches

        # 源2: okooo.com
        logger.info("500.com 赔率为空，尝试 okooo.com")
        matches = self._fetch_odds_okooo()
        if matches:
            return matches

        logger.warning("所有赔率源均无数据")
        return []

    def _fetch_odds_500(self) -> List[Dict]:
        """从 500.com 获取赔率数据"""
        self._wait_for_rate_limit()
        
        try:
            resp = self.session.get(self.URL_ODDS, timeout=self.REQUEST_TIMEOUT)
            resp.raise_for_status()
        except requests.RequestException as e:
            logger.error("请求赔率页面失败: %s", e)
            return []
        
        # 统一用 gbk 解码（增强容错）
        try:
            # 先尝试常见编码
            for encoding in ['gbk', 'gb2312', 'gb18030', 'utf-8']:
                try:
                    text = resp.content.decode(encoding)
                    logger.debug(f"成功使用 {encoding} 解码")
                    break
                except (UnicodeDecodeError, LookupError):
                    continue
            else:
                # 所有编码都失败，使用替代字符
                text = resp.content.decode('gb18030', errors='replace')
                logger.warning("使用 gb18030 替代字符解码")
        except Exception as e:
            logger.warning(f"解码异常: {e}，使用 utf-8 替代字符")
            text = resp.content.decode('utf-8', errors='replace')
        
        
        soup = BeautifulSoup(text, 'html.parser')
        
        # HTML 结构验证
        tables = soup.find_all('table', class_='bet-tb')
        if len(tables) < 2:
            logger.error("页面结构变化：未找到足够的 bet-tb 表格 (找到 %d 个)", len(tables))
            return []
        table = tables[1]
        
        matches = []
        for row in table.find_all('tr'):
            cells = row.find_all('td')
            if len(cells) < 6:
                continue
            
            # 序号验证
            seq = cells[0].get_text(strip=True)
            if '周' not in seq:
                continue
            if not self._validate_seq(seq):
                logger.debug("序号格式异常: %s", seq)
            
            league = cells[1].get_text(strip=True)
            match_time = cells[2].get_text(strip=True)
            match_str = cells[3].get_text(strip=True)
            handicap = cells[4].get_text(strip=True)
            odds_cell = cells[5]
            
            # 解析对阵
            if 'VS' not in match_str:
                continue
            try:
                home, away = match_str.split('VS')
                home = home.replace('[', '').replace(']', '').strip()
                away = away.replace('[', '').replace(']', '').strip()
            except ValueError:
                logger.warning("对阵解析失败: %s", match_str)
                continue
            
            # 从 data-sp 属性提取赔率
            bet_btns = odds_cell.find_all('p', class_='betbtn')
            odds_raw = [btn.get('data-sp', '-') for btn in bet_btns]
            
            if len(odds_raw) < 6:
                continue
            
            # 赔率验证
            odds = []
            for o in odds_raw[:6]:
                valid, val = self._validate_odds(o)
                odds.append(val)
                if not valid and o != '-':
                    logger.warning("赔率验证失败: %s", o)
            
            match = {
                '序号': seq,
                '赛事': league,
                '时间': match_time,
                '主队': home,
                '客队': away,
                '让球': handicap,
                '胜': odds[0],
                '平': odds[1],
                '负': odds[2],
                '让胜': odds[3],
                '让平': odds[4],
                '让负': odds[5],
                '类型': '未开始'
            }
            matches.append(match)
        
        
        logger.info("[500.com] 获取赔率数据: %d 场", len(matches))
        return matches

    def _fetch_odds_okooo(self) -> List[Dict]:
        """从 okooo.com 获取赔率数据 (备用源)"""
        for attempt in range(1, self.FALLBACK_RETRIES + 1):
            self._wait_for_rate_limit()
            try:
                resp = self.session.get(self.URL_OKOOO_ODDS, timeout=self.REQUEST_TIMEOUT)
                resp.raise_for_status()
                text = resp.content.decode('utf-8', errors='ignore')
            except (requests.RequestException, UnicodeDecodeError) as e:
                logger.warning("[okooo] 请求失败 (尝试 %d/%d): %s", attempt, self.FALLBACK_RETRIES, e)
                continue

            try:
                soup = BeautifulSoup(text, 'html.parser')
                matches = []

                # okooo 竞彩页面: 查找赔率表格
                # 尝试多种选择器兼容页面结构变化
                rows = soup.select('table.datatable tr, table.match-table tr, .match-list tr')
                if not rows:
                    # 尝试从 script 中提取 JSON 数据
                    for script in soup.find_all('script'):
                        script_text = script.string or ''
                        if 'oddsData' in script_text or 'matchData' in script_text:
                            matches = self._parse_okooo_json(script_text)
                            if matches:
                                break
                    if not matches:
                        logger.warning("[okooo] 未找到赔率数据行 (尝试 %d/%d)", attempt, self.FALLBACK_RETRIES)
                        continue

                for row in rows:
                    cells = row.find_all('td')
                    if len(cells) < 6:
                        continue

                    seq = cells[0].get_text(strip=True)
                    if '周' not in seq:
                        continue

                    league = cells[1].get_text(strip=True)
                    match_time = cells[2].get_text(strip=True)
                    match_str = cells[3].get_text(strip=True)
                    handicap = cells[4].get_text(strip=True) if len(cells) > 4 else '-'

                    # 解析对阵
                    if 'VS' not in match_str.upper():
                        continue
                    try:
                        parts = re.split(r'\s*[Vv][Ss]\s*', match_str)
                        home = parts[0].strip()
                        away = parts[1].strip() if len(parts) > 1 else ''
                    except (ValueError, IndexError):
                        continue

                    # 提取赔率
                    odds_cells = cells[5:] if len(cells) > 5 else []
                    odds_values = []
                    for cell in odds_cells:
                        txt = cell.get_text(strip=True)
                        valid, val = self._validate_odds(txt)
                        odds_values.append(val)

                    # 至少需要6个赔率值
                    while len(odds_values) < 6:
                        odds_values.append('-')

                    match = {
                        '序号': seq,
                        '赛事': league,
                        '时间': match_time,
                        '主队': home,
                        '客队': away,
                        '让球': handicap,
                        '胜': odds_values[0],
                        '平': odds_values[1],
                        '负': odds_values[2],
                        '让胜': odds_values[3],
                        '让平': odds_values[4],
                        '让负': odds_values[5],
                        '类型': '未开始'
                    }
                    matches.append(match)

                if matches:
                    logger.info("[okooo] 获取赔率数据: %d 场", len(matches))
                    return matches
                else:
                    logger.warning("[okooo] 解析无数据 (尝试 %d/%d)", attempt, self.FALLBACK_RETRIES)

            except Exception as e:
                logger.warning("[okooo] 解析失败 (尝试 %d/%d): %s", attempt, self.FALLBACK_RETRIES, e)

        logger.error("[okooo] 获取赔率失败，已用尽重试次数")
        return []

    def _parse_okooo_json(self, script_text: str) -> List[Dict]:
        """从 okooo 页面的 script 中解析 JSON 赔率数据"""
        matches = []
        try:
            # 尝试提取 JSON 数组
            json_match = re.search(r'(?:oddsData|matchData)\s*=\s*(\[.*?\]);', script_text, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group(1))
                for item in data:
                    seq = item.get('matchId', item.get('seq', ''))
                    if '周' not in seq:
                        continue
                    odds_raw = [
                        item.get('winOdds', '-'),
                        item.get('drawOdds', '-'),
                        item.get('loseOdds', '-'),
                        item.get('rWinOdds', '-'),
                        item.get('rDrawOdds', '-'),
                        item.get('rLoseOdds', '-'),
                    ]
                    odds = []
                    for o in odds_raw:
                        valid, val = self._validate_odds(str(o))
                        odds.append(val)

                    match = {
                        '序号': seq,
                        '赛事': item.get('league', ''),
                        '时间': item.get('matchTime', ''),
                        '主队': item.get('homeTeam', ''),
                        '客队': item.get('awayTeam', ''),
                        '让球': item.get('handicap', '-'),
                        '胜': odds[0],
                        '平': odds[1],
                        '负': odds[2],
                        '让胜': odds[3],
                        '让平': odds[4],
                        '让负': odds[5],
                        '类型': '未开始'
                    }
                    matches.append(match)
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            logger.debug("[okooo] JSON 解析失败: %s", e)
        return matches

    def fetch_results(self) -> List[Dict]:
        """获取已结束比赛结果 (多源 fallback)"""
        # 源1: 500.com
        matches = self._fetch_results_500()
        if matches:
            return matches

        # 源2: sporttery.cn
        logger.info("500.com 赛果为空，尝试 sporttery.cn")
        matches = self._fetch_results_sporttery()
        if matches:
            return matches

        logger.warning("所有赛果源均无数据")
        return []

    def _fetch_results_500(self) -> List[Dict]:
        """从 500.com 获取赛果数据"""
        self._wait_for_rate_limit()
        
        try:
            resp = self.session.get(self.URL_RESULT, timeout=self.REQUEST_TIMEOUT)
            resp.raise_for_status()
        except requests.RequestException as e:
            logger.error("请求赛果页面失败: %s", e)
            return []
        
        
        # 统一用 gbk 解码
        try:
            text = resp.content.decode('gbk')
        except UnicodeDecodeError:
            text = resp.content.decode('gb2312', errors='ignore')
        
        
        soup = BeautifulSoup(text, 'html.parser')
        
        # HTML 结构验证
        table = soup.find('table', class_='ld_table')
        if not table:
            logger.error("页面结构变化：未找到 ld_table 表格")
            return []
        
        rows = table.find_all('tr')
        if len(rows) < 10:
            logger.warning("数据行数不足: %d", len(rows))
        
        
        matches = []
        for row in rows[9:]:  # 跳过表头
            cells = row.find_all('td')
            if len(cells) < 10:
                continue
            
            seq = cells[0].get_text(strip=True)
            if '周' not in seq:
                continue
            
            league = cells[1].get_text(strip=True)
            match_time = cells[2].get_text(strip=True)
            home = cells[3].get_text(strip=True)
            handicap = cells[4].get_text(strip=True)
            away = cells[5].get_text(strip=True)
            score_raw = cells[6].get_text(strip=True)
            
            half, full = self._parse_score(score_raw)
            result = self._get_result(full)
            
            match = {
                '序号': seq,
                '赛事': league,
                '时间': match_time,
                '主队': home,
                '客队': away,
                '让球': handicap,
                '半场': half,
                '全场': full,
                '结果': result,
                '类型': '已结束'
            }
            matches.append(match)
        
        
        logger.info("[500.com] 获取赛果数据: %d 场", len(matches))
        return matches

    def _fetch_results_sporttery(self) -> List[Dict]:
        """从中国体彩网获取赛果数据 (备用源)"""
        today = datetime.now().strftime('%Y%m%d')
        url = f"{self.URL_SPORTTERY_RESULT}?Lottery=0&startDate={today}&endDate={today}"

        for attempt in range(1, self.FALLBACK_RETRIES + 1):
            self._wait_for_rate_limit()
            try:
                resp = self.session.get(url, timeout=self.REQUEST_TIMEOUT)
                resp.raise_for_status()
                text = resp.content.decode('utf-8', errors='ignore')
            except (requests.RequestException, UnicodeDecodeError) as e:
                logger.warning("[sporttery] 请求失败 (尝试 %d/%d): %s", attempt, self.FALLBACK_RETRIES, e)
                continue

            try:
                soup = BeautifulSoup(text, 'html.parser')
                matches = []

                # sporttery.cn 页面: 查找赛果表格
                rows = soup.select('table tbody tr, .kjgg-table tr, table tr')

                for row in rows:
                    cells = row.find_all('td')
                    if len(cells) < 5:
                        continue

                    try:
                        seq = cells[0].get_text(strip=True)
                        if '周' not in seq:
                            # 可能不是标准竞彩格式，尝试其他列
                            league = cells[0].get_text(strip=True)
                            seq = ''
                        else:
                            league = cells[1].get_text(strip=True) if len(cells) > 1 else ''

                        # 队伍解析
                        home_away_text = ''
                        for cell in cells:
                            txt = cell.get_text(strip=True)
                            if 'vs' in txt.lower():
                                home_away_text = txt
                                break

                        if home_away_text:
                            parts = re.split(r'\s*[vV][sS]\s*', home_away_text)
                            home = parts[0].strip()
                            away = parts[1].strip() if len(parts) > 1 else ''
                        else:
                            continue

                        # 比分解析
                        score_text = ''
                        half_score = ''
                        for cell in cells:
                            txt = cell.get_text(strip=True)
                            if ':' in txt and txt not in (seq, league, home_away_text):
                                if not score_text:
                                    score_text = txt
                                elif not half_score:
                                    half_score = txt
                                if score_text and half_score:
                                    break

                        if not score_text or ':' not in score_text:
                            continue

                        result = self._get_result(score_text)
                        match_time = datetime.now().strftime('%m-%d')

                        match = {
                            '序号': seq,
                            '赛事': league,
                            '时间': match_time,
                            '主队': home,
                            '客队': away,
                            '让球': '-',
                            '半场': half_score or '-',
                            '全场': score_text,
                            '结果': result,
                            '类型': '已结束'
                        }
                        matches.append(match)

                    except Exception:
                        continue

                if matches:
                    logger.info("[sporttery] 获取赛果数据: %d 场", len(matches))
                    return matches
                else:
                    logger.warning("[sporttery] 解析无数据 (尝试 %d/%d)", attempt, self.FALLBACK_RETRIES)

            except Exception as e:
                logger.warning("[sporttery] 解析失败 (尝试 %d/%d): %s", attempt, self.FALLBACK_RETRIES, e)

        logger.error("[sporttery] 获取赛果失败，已用尽重试次数")
        return []
    
    def _parse_score(self, score_text: str) -> Tuple[str, str]:
        """解析比分，返回 (半场, 全场)"""
        if not score_text or score_text == '-':
            return '-', '-'
        try:
            if '(' in score_text and ')' in score_text:
                # 格式: (1:0)2:1
                parts = score_text.split(')')
                half = parts[0].strip('(').strip()
                full = parts[1].strip() if len(parts) > 1 else '-'
                return half, full
            elif ':' in score_text:
                return '-', score_text
        except (ValueError, IndexError) as e:
            logger.debug("比分解析失败: %s (%s)", score_text, e)
        return '-', score_text
    
    def _get_result(self, full: str) -> str:
        """判断胜平负"""
        if not full or ':' not in full:
            return '-'
        try:
            h, a = map(int, full.split(':'))
            if h > a: return '主胜'
            elif h == a: return '平'
            else: return '主负'
        except ValueError as e:
            logger.debug("结果判断失败: %s (%s)", full, e)
            return '-'
    
    def format_odds(self, matches):
        """格式化赔率输出"""
        output = []
        output.append("📊 竞彩足球 - 未开赛赔率")
        output.append("=" * 50)
        
        if not matches:
            output.append("未找到未开赛比赛")
            return '\n'.join(output)
        
        output.append(f"共 {len(matches)} 场比赛\n")
        
        for m in matches:
            output.append(f"{m['序号']} | {m['赛事']} | {m['时间']}")
            output.append(f"  {m['主队']} vs {m['客队']}")
            output.append(f"  让球: {m['让球']}")
            output.append(f"  胜平负: {m['胜']} {m['平']} {m['负']}")
            output.append(f"  让球: {m['让胜']} {m['让平']} {m['让负']}")
            output.append("")
        
        return '\n'.join(output)
    
    def format_results(self, matches):
        """格式化赛果输出"""
        output = []
        output.append("📊 竞彩足球 - 已结束赛果")
        output.append("=" * 50)
        
        if not matches:
            output.append("未找到已结束比赛")
            return '\n'.join(output)
        
        # 统计
        stats = {'主胜': 0, '平': 0, '主负': 0}
        for m in matches:
            if m['结果'] in stats:
                stats[m['结果']] += 1
        
        output.append(f"共 {len(matches)} 场 | {stats['主胜']}胜 {stats['平']}平 {stats['主负']}负\n")
        
        for m in matches:
            half_str = f"[半{m['半场']}]" if m['半场'] != '-' else ""
            output.append(f"{m['序号']} | {m['赛事']} | {m['时间']}")
            output.append(f"  {m['主队']} {m['全场']} {m['客队']} {half_str}")
            output.append("")
        
        return '\n'.join(output)
    
    def to_json(self, matches):
        return json.dumps(matches, ensure_ascii=False, indent=2)


def main():
    scraper = JczqScraper()
    
    try:
        if '--result' in sys.argv:
            # 获取已结束比赛
            matches = scraper.fetch_results()
            output = scraper.format_results(matches)
        else:
            # 默认获取未开赛赔率
            matches = scraper.fetch_odds()
            output = scraper.format_odds(matches)
        
        if '--json' in sys.argv:
            print(scraper.to_json(matches))
        else:
            print(output)
        
    except Exception as e:
        print(f"错误: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()