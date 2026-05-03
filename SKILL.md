---
name: jingcai-analyst
description: |
  竞彩足球数据分析技能。当用户提到以下场景时触发：
  - 分析竞彩足球比赛
  - 查询今日/明日比赛赔率
  - 生成竞彩分析报告
  - 获取投注比例/凯利指数
  - 抓取500.com或sporttery.cn数据
  - 赛前情报分析
  - 竞彩复盘
---

# 竞彩足球分析

## 目录结构

```
jingcai-analyst/
├── SKILL.md                        ← 本文件
├── scripts/
│   ├── data/                       ← 数据抓取
│   │   ├── jczq_scraper.py         ← 主抓取器
│   │   ├── parse_500com.js         ← 500.com 解析
│   │   ├── scrape_500history.py    ← 500.com 历史
│   │   ├── scrape_okooo.py         ← okokoo 数据
│   │   ├── scrape_flashscore.py    ← FlashScore
│   │   └── ...
│   ├── analysis/                   ← 分析预测
│   │   ├── jingcai_score_predictor.py
│   │   ├── jingcai_strategy_engine.py
│   │   └── ...
│   ├── push/                       ← 定时推送
│   │   ├── jingcai_card_v3.py      ← 卡片生成器
│   │   └── jingcai_push_v3.sh      ← 统一推送脚本
│   └── monitor/                    ← 监控回测
│       ├── jingcai-realtime-monitor.js
│       ├── jingcai-backtester.js
│       └── ...
└── references/                     ← 参考文档
    ├── api_reference.md
    └── report_template.md
```

## 定时推送

| 时间 | 任务 | 推送方式 |
|------|------|----------|
| 11:20 | 早盘分析 | message 工具 → 飞书群 |
| 15:00 | 午后监控 | message 工具 → 飞书群 |
| 17:00 | 复盘分析 | message 工具 → 飞书群 |
| 20:55 | 晚盘建议 | message 工具 → 飞书群 |

**推送脚本**: `scripts/push/jingcai_push_v3.sh <morning|afternoon|review|evening>`

## 数据获取

### 1. sporttery.cn 官方赔率

```bash
curl -s "https://webapi.sporttery.cn/gateway/uniform/football/getMatchCalculatorV1.qry?channel=0005&poolCode=HAD&matchDate=2026-04-18"
```

### 2. 500.com 投注比例 + 凯利指数

```bash
curl -s "https://www.500.com/static/public/jczq/xml/odds/odds.xml"
```

解析脚本：`scripts/data/parse_500com.js`

### 3. okooo.com 赛果查询

赛果解析脚本：`scripts/data/parse_results.js`

## 报告格式（卡片消息）

**标题**: `20260504 竞猜 早盘分析`

**结构**:
1. 📊 今日重点
2. ⭐ 稳单推荐 + 混合串关 2串
3. 💎 高价值推荐 + 混合串关 2串
4. 🎯 博单推荐 + 混合串关 2串
5. 📋 全部比赛数据

**分类标准**: 稳单 <1.50 / 高价值 1.50-2.00 / 博单 >2.00

**混合串关**: 同一串可混合胜平负/让球/半全场/比分/进球数

## 凯利指数计算

```
胜隐含概率 = 1/胜赔
归一化和 = 胜隐含 + 平隐含 + 客隐含
凯利胜 = 胜隐含 / 归一化和
```

## 参考文档

- API 详细格式：`references/api_reference.md`
- 报告模板：`references/report_template.md`
