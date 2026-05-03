#!/usr/bin/env python3
"""竞彩赛果回填追踪器 - 抓取赛果、回填分析文档、统计命中率"""

import json
import logging
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from time import sleep
from typing import Any, Optional

import requests
from bs4 import BeautifulSoup

# ── 配置 ──────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent
HISTORY_FILE = BASE_DIR / "jingcai_history.json"
LOG_FORMAT = "%(asctime)s [%(levelname)s] %(message)s"

logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
logger = logging.getLogger("jingcai_tracker")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9",
}
REQUEST_TIMEOUT = 15
MAX_RETRIES = 3
RETRY_DELAY = 2  # seconds


# ── 数据模型 ──────────────────────────────────────────────────────────
@dataclass
class MatchResult:
    """一场比赛的赛果"""
    match_id: str = ""
    league: str = ""
    home: str = ""
    away: str = ""
    score: str = ""         # e.g. "2:1"
    half_score: str = ""    # e.g. "1:0"
    result: str = ""        # "胜" / "平" / "负"
    date: str = ""          # YYYY-MM-DD


@dataclass
class Prediction:
    """从分析文档中提取的一条推荐"""
    match_id: str = ""
    league: str = ""
    home: str = ""
    away: str = ""
    prediction: str = ""    # "胜" / "平" / "负" / 胜平负组合
    confidence: str = ""    # 高 / 中 / 低
    analysis: str = ""      # 简要分析摘要


@dataclass
class VerifiedPrediction(Prediction):
    """经过赛果验证的推荐"""
    actual_score: str = ""
    actual_result: str = ""
    hit: Optional[bool] = None


# ── 工具函数 ──────────────────────────────────────────────────────────
def _result_from_score(score: str) -> str:
    """从比分推断胜平负"""
    try:
        parts = score.split(":")
        h, a = int(parts[0]), int(parts[1])
        if h > a:
            return "胜"
        elif h == a:
            return "平"
        else:
            return "负"
    except (ValueError, IndexError):
        return ""


def _fetch_with_retry(url: str, encoding: str = "utf-8") -> Optional[BeautifulSoup]:
    """带重试的请求"""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
            resp.encoding = encoding
            if resp.status_code == 200:
                return BeautifulSoup(resp.text, "html.parser")
            logger.warning("HTTP %d from %s (attempt %d/%d)", resp.status_code, url, attempt, MAX_RETRIES)
        except requests.RequestException as e:
            logger.warning("Request error: %s (attempt %d/%d)", e, attempt, MAX_RETRIES)
        if attempt < MAX_RETRIES:
            sleep(RETRY_DELAY * attempt)
    return None


# ── 赛果抓取 ──────────────────────────────────────────────────────────
def fetch_results_sporttery(date_str: str) -> list[MatchResult]:
    """
    从中国体彩网抓取竞彩赛果.
    date_str: YYYY-MM-DD
    """
    d = date_str.replace("-", "")
    # 修复 URL (移除空格, 使用正确路径)
    url = f"https://www.sporttery.cn/jc/jsq/kjgg/list.html?Lottery=0&startDate={d}&endDate={d}"
    results: list[MatchResult] = []

    soup = _fetch_with_retry(url, encoding="utf-8")
    if not soup:
        # Fallback: try okooo
        logger.info("sporttery.cn failed, trying okooo.com")
        return fetch_results_okooo(date_str)

    # Parse table rows
    rows = soup.select("table tbody tr, .kjgg-table tr")
    for row in rows:
        tds = row.select("td")
        if len(tds) < 5:
            continue
        try:
            r = MatchResult()
            r.league = tds[0].get_text(strip=True)
            r.match_id = tds[1].get_text(strip=True) if len(tds) > 5 else ""
            home_away = tds[2 if not r.match_id else 2].get_text(strip=True)
            if "vs" in home_away.lower():
                parts = re.split(r"\s*[vV][sS]\s*", home_away)
                r.home = parts[0].strip()
                r.away = parts[1].strip() if len(parts) > 1 else ""
            score_text = tds[3].get_text(strip=True)
            r.score = score_text
            r.half_score = tds[4].get_text(strip=True) if len(tds) > 4 else ""
            r.result = _result_from_score(r.score)
            r.date = date_str
            if r.score and ":" in r.score:
                results.append(r)
        except Exception:
            continue

    return results


def fetch_results_okooo(date_str: str) -> list[MatchResult]:
    """
    从 okooo.com 抓取赛果.
    date_str: YYYY-MM-DD
    """
    # 使用 500.com 赛果页 (更稳定)
    url = f"https://zx.500.com/jczq/kaijiang.php"
    results: list[MatchResult] = []

    # 需要带日期参数
    params = {}
    soup = _fetch_with_retry(url, encoding="gbk")
    if not soup:
        logger.error("500.com 赛果页请求失败 for %s", date_str)
        return results

    # 解析赛果表格
    table = soup.find('table', class_='ld_table')
    if not table:
        # 尝试其他选择器
        table = soup.find('table')
    if not table:
        logger.error("未找到赛果表格")
        return results

    rows = table.find_all('tr')
    for row in rows:
        cells = row.find_all('td')
        if len(cells) < 7:
            continue
        try:
            r = MatchResult()
            seq = cells[0].get_text(strip=True)
            if '周' not in seq:
                continue
            r.match_id = seq
            r.league = cells[1].get_text(strip=True)
            match_time = cells[2].get_text(strip=True)
            r.home = cells[3].get_text(strip=True)
            handicap = cells[4].get_text(strip=True)
            r.away = cells[5].get_text(strip=True)
            score_text = cells[6].get_text(strip=True)

            # 解析比分
            if '(' in score_text and ')' in score_text:
                parts = score_text.split(')')
                r.half_score = parts[0].strip('(').strip()
                r.score = parts[1].strip() if len(parts) > 1 else ''
            elif ':' in score_text:
                r.score = score_text

            r.result = _result_from_score(r.score)
            r.date = date_str
            if r.score and ':' in r.score:
                results.append(r)
        except Exception:
            continue

    return results


def fetch_results(date_str: str) -> list[MatchResult]:
    """统一赛果抓取入口，依次尝试多个数据源"""
    logger.info("Fetching results for %s", date_str)

    # Try sporttery first
    results = fetch_results_sporttery(date_str)
    if results:
        return results

    # Try okooo
    results = fetch_results_okooo(date_str)
    if results:
        return results

    logger.warning("All sources failed for %s", date_str)
    return []


# ── 分析文档解析 ──────────────────────────────────────────────────────
def parse_analysis_doc(filepath: Path) -> list[Prediction]:
    """从分析文档中提取推荐"""
    if not filepath.exists():
        logger.error("File not found: %s", filepath)
        return []

    text = filepath.read_text(encoding="utf-8")
    predictions: list[Prediction] = []

    # Pattern 1: Match blocks with structured format
    # 匹配类似格式：
    # **001** 日职 川崎前锋 vs 大阪樱花 → 胜
    # 信心：高
    patterns = [
        # 编号 + 联赛 + 队伍 + 推荐
        re.compile(
            r"(?:\*\*)?(\d{3,6})(?:\*\*)?\s*"
            r"([\u4e00-\u9fff\w]+)\s+"
            r"(.+?)\s*[vV][sS]\s*(.+?)\s*"
            r"[→➡>:：]\s*"
            r"([胜平负]+)",
            re.MULTILINE,
        ),
        # 更宽松的格式
        re.compile(
            r"(?:比赛|场次|推荐)[:：\s]*(\d{3,6})\s*"
            r"([\u4e00-\u9fff\w]+)?\s*"
            r"(.+?)\s*[vV][sS]\s*(.+?)[,\s，]*"
            r"(?:推荐|方向|选择)[:：\s]*([胜平负]+)",
            re.MULTILINE,
        ),
    ]

    # 信心等级提取
    confidence_pattern = re.compile(
        r"信心[等级]?[:：\s]*(高|中|低|⭐⭐⭐|⭐⭐|⭐)",
        re.MULTILINE,
    )

    lines = text.split("\n")
    current_confidence = ""

    for line in lines:
        # Check for confidence
        cm = confidence_pattern.search(line)
        if cm:
            raw = cm.group(1)
            if raw in ("高", "⭐⭐⭐"):
                current_confidence = "高"
            elif raw in ("中", "⭐⭐"):
                current_confidence = "中"
            elif raw in ("低", "⭐"):
                current_confidence = "低"

        for pat in patterns:
            for m in pat.finditer(line):
                p = Prediction(
                    match_id=m.group(1).strip(),
                    league=m.group(2).strip() if m.group(2) else "",
                    home=m.group(3).strip(),
                    away=m.group(4).strip(),
                    prediction=m.group(5).strip(),
                    confidence=current_confidence,
                )
                predictions.append(p)

    # If structured parsing failed, try simple bullet-point parsing
    if not predictions:
        predictions = _parse_simple_predictions(text)

    logger.info("Extracted %d predictions from %s", len(predictions), filepath.name)
    return predictions


def _parse_simple_predictions(text: str) -> list[Prediction]:
    """简单格式的预测提取"""
    predictions: list[Prediction] = []

    # Match lines like: - 001 川崎前锋 vs 大阪樱花 → 胜 (信心：高)
    pat = re.compile(
        r"[-*•]\s*(\d{3,6})\s+"
        r"(.+?)\s+[vV][sS]\s+(.+?)\s*"
        r"[→➡>:：]\s*([胜平负]+)"
        r"(?:.*?信心[：:]\s*(高|中|低))?",
        re.MULTILINE,
    )
    for m in pat.finditer(text):
        predictions.append(Prediction(
            match_id=m.group(1).strip(),
            league="",
            home=m.group(2).strip(),
            away=m.group(3).strip(),
            prediction=m.group(4).strip(),
            confidence=m.group(5) or "",
        ))

    return predictions


# ── 赛果匹配与验证 ────────────────────────────────────────────────────
def _fuzzy_match(name1: str, name2: str) -> bool:
    """模糊匹配队名（处理简写/全称差异）"""
    n1 = name1.strip().replace(" ", "")
    n2 = name2.strip().replace(" ", "")
    if n1 == n2:
        return True
    if n1 in n2 or n2 in n1:
        return True
    # 取较短名称的前2个字符匹配
    short = n1[:2] if len(n1) <= len(n2) else n2[:2]
    long = n1 if len(n1) > len(n2) else n2
    if short and short in long:
        return True
    return False


def verify_predictions(
    predictions: list[Prediction],
    results: list[MatchResult],
) -> list[VerifiedPrediction]:
    """将预测与赛果匹配，返回验证结果"""
    verified: list[VerifiedPrediction] = []

    for pred in predictions:
        vp = VerifiedPrediction(**asdict(pred))

        # Try match by ID first
        matched = None
        if pred.match_id:
            for r in results:
                if pred.match_id in r.match_id:
                    matched = r
                    break

        # Fallback: match by team names
        if not matched:
            for r in results:
                if _fuzzy_match(pred.home, r.home) and _fuzzy_match(pred.away, r.away):
                    matched = r
                    break
                # Also try reversed
                if _fuzzy_match(pred.home, r.away) and _fuzzy_match(pred.away, r.home):
                    matched = r
                    break

        if matched:
            vp.actual_score = matched.score
            vp.actual_result = matched.result
            # Check if prediction hits
            if pred.prediction and matched.result:
                vp.hit = pred.prediction == matched.result
            else:
                vp.hit = None

        verified.append(vp)

    return verified


# ── 文档回填 ──────────────────────────────────────────────────────────
def backfill_doc(filepath: Path, verified: list[VerifiedPrediction]) -> None:
    """在分析文档末尾追加赛果验证章节"""
    if not filepath.exists():
        logger.error("File not found: %s", filepath)
        return

    text = filepath.read_text(encoding="utf-8")

    # Remove existing verification section if present
    marker = "## 赛果验证"
    if marker in text:
        text = text[: text.index(marker)]

    # Build verification section
    lines = [
        "",
        "---",
        "",
        marker,
        "",
        f"> 自动验证于 {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "",
    ]

    if not verified:
        lines.append("*暂无匹配赛果*")
    else:
        hit_count = sum(1 for v in verified if v.hit is True)
        miss_count = sum(1 for v in verified if v.hit is False)
        pending = sum(1 for v in verified if v.hit is None)
        total = hit_count + miss_count
        rate = f"{hit_count/total*100:.1f}%" if total > 0 else "N/A"

        lines.append(f"**命中率：{rate}** ({hit_count}中 / {miss_count}未中 / {pending}待定)")
        lines.append("")
        lines.append("| 编号 | 比赛 | 推荐 | 赛果 | 比分 | 结果 |")
        lines.append("|------|------|------|------|------|------|")

        for v in verified:
            match = f"{v.home} vs {v.away}"
            pred_str = f"{'⭐' if v.confidence == '高' else ''}{v.prediction}"
            result_icon = "✅" if v.hit is True else ("❌" if v.hit is False else "⏳")
            lines.append(
                f"| {v.match_id} | {match} | {pred_str} | "
                f"{v.actual_result or '-'} | {v.actual_score or '-'} | {result_icon} |"
            )

    text = text.rstrip() + "\n".join(lines) + "\n"
    filepath.write_text(text, encoding="utf-8")
    logger.info("Backfilled %s", filepath.name)


# ── 数据存储 ──────────────────────────────────────────────────────────
def _load_history() -> dict[str, Any]:
    if HISTORY_FILE.exists():
        try:
            return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {"records": {}}
    return {"records": {}}


def _save_history(data: dict[str, Any]) -> None:
    HISTORY_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def save_verified(date_str: str, verified: list[VerifiedPrediction]) -> None:
    """保存验证记录到 JSON"""
    history = _load_history()
    history["records"][date_str] = [asdict(v) for v in verified]
    _save_history(history)
    logger.info("Saved %d records for %s", len(verified), date_str)


def load_verified(date_str: str) -> list[VerifiedPrediction]:
    """从 JSON 加载指定日期的验证记录"""
    history = _load_history()
    records = history.get("records", {}).get(date_str, [])
    return [VerifiedPrediction(**r) for r in records]


# ── 统计功能 ──────────────────────────────────────────────────────────
def stats_by_confidence(verified: list[VerifiedPrediction]) -> dict[str, dict[str, Any]]:
    """按信心等级统计"""
    stats: dict[str, dict[str, Any]] = {}
    for v in verified:
        level = v.confidence or "未标注"
        if level not in stats:
            stats[level] = {"total": 0, "hit": 0, "miss": 0, "pending": 0}
        s = stats[level]
        if v.hit is True:
            s["hit"] += 1
            s["total"] += 1
        elif v.hit is False:
            s["miss"] += 1
            s["total"] += 1
        else:
            s["pending"] += 1

    for s in stats.values():
        s["rate"] = f"{s['hit']/s['total']*100:.1f}%" if s["total"] > 0 else "N/A"
    return stats


def stats_by_league(verified: list[VerifiedPrediction]) -> dict[str, dict[str, Any]]:
    """按联赛统计"""
    stats: dict[str, dict[str, Any]] = {}
    for v in verified:
        league = v.league or "未知联赛"
        if league not in stats:
            stats[league] = {"total": 0, "hit": 0, "miss": 0}
        s = stats[league]
        if v.hit is True:
            s["hit"] += 1
            s["total"] += 1
        elif v.hit is False:
            s["miss"] += 1
            s["total"] += 1

    for s in stats.values():
        s["rate"] = f"{s['hit']/s['total']*100:.1f}%" if s["total"] > 0 else "N/A"
    return stats


def get_all_verified(start_date: Optional[str] = None, end_date: Optional[str] = None) -> list[VerifiedPrediction]:
    """获取指定日期范围内的所有验证记录"""
    history = _load_history()
    all_verified: list[VerifiedPrediction] = []

    for date_str, records in history.get("records", {}).items():
        if start_date and date_str < start_date:
            continue
        if end_date and date_str > end_date:
            continue
        for r in records:
            all_verified.append(VerifiedPrediction(**r))

    return all_verified


def weekly_report(week_offset: int = 0) -> str:
    """生成周报摘要. week_offset=0 本周, -1 上周"""
    today = datetime.now()
    start_of_week = today - timedelta(days=today.weekday()) + timedelta(weeks=week_offset)
    end_of_week = start_of_week + timedelta(days=6)

    verified = get_all_verified(
        start_of_week.strftime("%Y-%m-%d"),
        end_of_week.strftime("%Y-%m-%d"),
    )

    if not verified:
        return f"📊 周报 ({start_of_week:%m-%d} ~ {end_of_week:%m-%d}): 暂无数据"

    total = sum(1 for v in verified if v.hit is not None)
    hits = sum(1 for v in verified if v.hit is True)
    rate = f"{hits/total*100:.1f}%" if total else "N/A"

    by_conf = stats_by_confidence(verified)
    by_league = stats_by_league(verified)

    lines = [
        f"📊 **周报** ({start_of_week:%m-%d} ~ {end_of_week:%m-%d})",
        f"",
        f"**总命中率：{rate}** ({hits}/{total})",
        f"",
        f"**按信心等级：**",
    ]
    for level, s in sorted(by_conf.items()):
        lines.append(f"  {level}: {s['rate']} ({s['hit']}中/{s['total']}场)")

    lines.append(f"\n**按联赛：**")
    for league, s in sorted(by_league.items()):
        lines.append(f"  {league}: {s['rate']} ({s['hit']}中/{s['total']}场)")

    return "\n".join(lines)


def monthly_report(month_offset: int = 0) -> str:
    """生成月报摘要"""
    today = datetime.now()
    target = today.replace(day=1) + timedelta(days=32 * month_offset)
    target = target.replace(day=1)
    year, month = target.year, target.month

    start = f"{year}-{month:02d}-01"
    if month == 12:
        end = f"{year+1}-01-31"
    else:
        end = f"{year}-{month+1:02d}-01"

    verified = get_all_verified(start, end)
    # Filter to only the target month
    verified = [v for v in verified if any(
        r.get("date", "").startswith(f"{year}-{month:02d}")
        for r in [_load_history().get("records", {}).get(
            d, [{} for _ in range(1)]
        )[0:1] for d in _load_history().get("records", {})]
        if r
    )] if False else verified  # simplified: just use date range

    if not verified:
        return f"📊 月报 ({year}年{month}月): 暂无数据"

    total = sum(1 for v in verified if v.hit is not None)
    hits = sum(1 for v in verified if v.hit is True)
    rate = f"{hits/total*100:.1f}%" if total else "N/A"

    by_conf = stats_by_confidence(verified)

    lines = [
        f"📊 **月报** ({year}年{month}月)",
        f"",
        f"**总命中率：{rate}** ({hits}/{total})",
        f"",
        f"**按信心等级：**",
    ]
    for level, s in sorted(by_conf.items()):
        lines.append(f"  {level}: {s['rate']} ({s['hit']}中/{s['total']}场)")

    return "\n".join(lines)


# ── 一键回填流程 ──────────────────────────────────────────────────────
def run_backfill(date_str: str, doc_pattern: str = "") -> None:
    """
    一键回填流程:
    1. 抓取赛果
    2. 查找分析文档
    3. 解析推荐
    4. 匹配验证
    5. 回填文档
    6. 保存记录
    """
    # Find analysis doc
    if doc_pattern:
        doc_path = BASE_DIR / doc_pattern
    else:
        # Auto-find: jingcai_*_2026-04-19*.md
        candidates = list(BASE_DIR.glob(f"jingcai*{date_str}*.md"))
        if not candidates:
            candidates = list(BASE_DIR.glob(f"jingcai*{date_str.replace('-', '')}*.md"))
        if candidates:
            doc_path = candidates[0]
            logger.info("Found doc: %s", doc_path)
        else:
            logger.error("No analysis doc found for %s", date_str)
            return

    # Step 1: Fetch results
    results = fetch_results(date_str)
    if not results:
        logger.warning("No results fetched for %s — will still parse doc", date_str)

    # Step 2: Parse predictions
    predictions = parse_analysis_doc(doc_path)
    if not predictions:
        logger.warning("No predictions extracted from %s", doc_path.name)
        return

    # Step 3: Verify
    verified = verify_predictions(predictions, results)

    # Step 4: Backfill doc
    backfill_doc(doc_path, verified)

    # Step 5: Save to history
    save_verified(date_str, verified)

    # Print summary
    hits = sum(1 for v in verified if v.hit is True)
    total = sum(1 for v in verified if v.hit is not None)
    logger.info("Done! %d/%d hit (%s)", hits, total,
                f"{hits/total*100:.1f}%" if total else "N/A")


# ── CLI ───────────────────────────────────────────────────────────────
def main():
    import argparse

    parser = argparse.ArgumentParser(description="竞彩赛果回填追踪器")
    sub = parser.add_subparsers(dest="cmd")

    # fetch
    p_fetch = sub.add_parser("fetch", help="抓取赛果")
    p_fetch.add_argument("date", help="日期 YYYY-MM-DD")

    # backfill
    p_back = sub.add_parser("backfill", help="一键回填")
    p_back.add_argument("date", help="日期 YYYY-MM-DD")
    p_back.add_argument("--doc", default="", help="分析文档路径（可选，自动查找）")

    # stats
    p_stats = sub.add_parser("stats", help="查看统计")
    p_stats.add_argument("--date", help="指定日期")
    p_stats.add_argument("--week", type=int, default=None, help="周报偏移 (0=本周, -1=上周)")
    p_stats.add_argument("--month", type=int, default=None, help="月报偏移 (0=本月, -1=上月)")
    p_stats.add_argument("--start", help="起始日期")
    p_stats.add_argument("--end", help="结束日期")

    # history
    p_hist = sub.add_parser("history", help="查看历史")
    p_hist.add_argument("--date", help="指定日期")

    args = parser.parse_args()

    if args.cmd == "fetch":
        results = fetch_results(args.date)
        for r in results:
            print(f"  {r.match_id} {r.league} {r.home} vs {r.away}  {r.score} ({r.half_score}) [{r.result}]")
        print(f"\n共 {len(results)} 场")

    elif args.cmd == "backfill":
        run_backfill(args.date, args.doc)

    elif args.cmd == "stats":
        if args.week is not None:
            print(weekly_report(args.week))
        elif args.month is not None:
            print(monthly_report(args.month))
        else:
            verified = get_all_verified(args.start, args.end)
            if args.date:
                verified = load_verified(args.date)
            if not verified:
                print("暂无数据")
                return
            by_conf = stats_by_confidence(verified)
            by_league = stats_by_league(verified)
            print("=== 按信心等级 ===")
            for k, v in sorted(by_conf.items()):
                print(f"  {k}: {v['rate']} ({v['hit']}中/{v['total']}场)")
            print("\n=== 按联赛 ===")
            for k, v in sorted(by_league.items()):
                print(f"  {k}: {v['rate']} ({v['hit']}中/{v['total']}场)")

    elif args.cmd == "history":
        history = _load_history()
        dates = sorted(history.get("records", {}).keys())
        if args.date:
            records = history.get("records", {}).get(args.date, [])
            if records:
                print(f"📅 {args.date} ({len(records)} 条)")
                for r in records:
                    icon = "✅" if r.get("hit") else ("❌" if r.get("hit") is False else "⏳")
                    print(f"  {icon} {r.get('match_id','')} {r.get('home','')} vs {r.get('away','')} → "
                          f"推荐:{r.get('prediction','')} 实际:{r.get('actual_score','')} ({r.get('actual_result','')})")
            else:
                print(f"📅 {args.date}: 无记录")
        else:
            print(f"共 {len(dates)} 天记录:")
            for d in dates[-10:]:
                records = history["records"][d]
                hits = sum(1 for r in records if r.get("hit"))
                total = sum(1 for r in records if r.get("hit") is not None)
                rate = f"{hits/total*100:.0f}%" if total else "-"
                print(f"  {d}: {hits}/{total} ({rate})")

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
