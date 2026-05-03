# 竞彩 API 参考文档

## sporttery.cn API

### 1. 比赛列表（按日期）

```
GET https://webapi.sporttery.cn/gateway/uniform/football/getMatchCalculatorV1.qry
参数:
  channel=0005
  poolCode=HAD
  matchDate=YYYY-MM-DD

响应:
{
  "value": {
    "matchInfoList": [{
      "businessDate": "2026-04-18",
      "subMatchList": [{
        "matchId": 2039154,
        "leagueAbbName": "日职",
        "homeTeamAllName": "大阪樱花",
        "awayTeamAllName": "京都不死鸟",
        "matchTime": "2026-04-18 15:00:00",
        "had": {"h": "2.04", "d": "3.35", "a": "2.94"},
        "homeRank": "[West6]",
        "awayRank": "[West2]"
      }]
    }]
  }
}
```

### 2. 赔率历史

```
GET https://webapi.sporttery.cn/gateway/uniform/football/getOddsHistoryV1.qry
参数:
  matchId=2039154
  poolCode=HAD
  channel=0005

响应:
{
  "value": {
    "oddsHistoryList": [{
      "confirmDate": "2026-04-17 09:30:02",
      "homeOdds": "2.37",
      "drawOdds": "3.25",
      "awayOdds": "2.50"
    }]
  }
}
```

## 500.com XML 数据

### XML 结构

```
URL: https://www.500.com/static/public/jczq/xml/odds/odds.xml

<match id="164211" processdate="2026-04-18" processname="6001">
  <europe avg="2.12,3.81,2.98" wl="..." am="..." lb="..." bet365="..." hg="..."/>
  <!-- europe: 赔率，avg=百家平均，bet365/...
  <gl avg="44.07,24.51,31.42" .../>
  <!-- gl: 投注比例(%)，avg=平均
  <kl avg="0.92,0.94,0.95" .../>
  <!-- kl: 凯利指数
  <asian .../>
  <!-- 亚盘数据
  <rq .../>
  <!-- 让球数据
</match>
```

### 500编号 vs 竞彩编号对照

| 日期前缀 | 500编号 | 示例 |
|---------|---------|------|
| 周六 | 6xxx | 6001-6027 |
| 周日 | 7xxx | 7001-7028 |
| 周一 | 1xxx | 1001-1004 |

## okooo.com 赛果查询

```
URL: https://www.okooo.com/jingcai/kaijiang/

说明：需要 Playwright 浏览器渲染抓取文本
赛果解析脚本：scripts/parse_results_pw.js

输出格式：
周五001 | 联赛 | 主队 vs 客队 | 半场:X-X 全场:X-X
```
