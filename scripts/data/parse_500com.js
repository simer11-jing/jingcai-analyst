#!/usr/bin/env node
/**
 * 500.com 竞彩XML解析器
 * 输出：赔率 + 投注比例 + 凯利指数
 * 
 * 用法: node parse_500com.js [日期]
 *       node parse_500com.js 2026-04-18
 */

const https = require('https');

function fetchXML(url) {
  return new Promise((resolve, reject) => {
    https.get(url, (res) => {
      let data = '';
      res.on('data', chunk => data += chunk);
      res.on('end', () => resolve(data));
      res.on('error', reject);
    }).on('error', reject);
  });
}

function parseXML(xmlString) {
  const matches = {};
  const matchRegex = /<match id="(\d+)"[^>]*processname="(\d+)"[^>]*>[\s\S]*?<europe[^>]*avg="([\d.]+,[\d.]+,[\d.]+)"[^>]*/g;
  const glRegex = /<gl[^>]*avg="([\d.]+,[\d.]+,[\d.]+)"/g;
  
  let europeMatch;
  while ((europeMatch = matchRegex.exec(xmlString)) !== null) {
    const id = europeMatch[1];
    const pid = europeMatch[2];
    const oddsStr = europeMatch[3];
    
    // 找对应的gl标签
    const before = xmlString.substring(0, europeMatch.index);
    const after = xmlString.substring(europeMatch.index);
    const glMatch = /<gl[^>]*avg="([\d.]+,[\d.]+,[\d.]+)"/.exec(after.substring(0, 2000));
    
    if (glMatch) {
      const [h, d, a] = oddsStr.split(',').map(Number);
      const [gh, gd, ga] = glMatch[1].split(',').map(Number);
      
      // 凯利指数
      const sumInv = 1/h + 1/d + 1/a;
      const kh = (1/h)/sumInv;
      const kd = (1/d)/sumInv;
      const ka = (1/a)/sumInv;
      
      matches[pid] = {
        h: +h.toFixed(2),
        d: +d.toFixed(2),
        a: +a.toFixed(2),
        gh: +gh.toFixed(1),
        gd: +gd.toFixed(1),
        ga: +ga.toFixed(1),
        kh: +kh.toFixed(3),
        kd: +kd.toFixed(3),
        ka: +ka.toFixed(3)
      };
    }
  }
  return matches;
}

function formatMatch(pid, data, names) {
  const n = names[pid] || `Match ${pid}`;
  const m = data;
  
  let hot = '';
  if (m.kh > 0.65) hot += '🔥主队热门';
  else if (m.ka > 0.55) hot += '🔥客队热门';
  if (m.kh < 0.35) hot += '💤主队冷门';
  else if (m.ka < 0.40 && m.kh < 0.50) hot += '💤客队冷门';
  
  return {
    pid,
    name: n,
    odds: { h: m.h, d: m.d, a: m.a },
    bet: { h: m.gh, d: m.gd, a: m.ga },
    kelly: { h: m.kh, d: m.kd, a: m.ka },
    hot
  };
}

// 队名映射（需要结合sporttery API数据补充）
const defaultNames = {};

async function main() {
  const targetDate = process.argv[2] || '2026-04-18';
  const dateMap = { '2026-04-18': '6', '2026-04-19': '7', '2026-04-20': '1' };
  const prefix = dateMap[targetDate] || '6';
  
  console.log(`Fetching 500.com odds data for ${targetDate}...`);
  
  try {
    const xml = await fetchXML('https://www.500.com/static/public/jczq/xml/odds/odds.xml');
    const matches = parseXML(xml);
    
    console.log(`\n=== 500.com 赔率+投注+凯利指数 ===`);
    console.log(`日期: ${targetDate} | 匹配到 ${Object.keys(matches).filter(k => k.startsWith(prefix)).length} 场比赛\n`);
    
    for (const pid of Object.keys(matches).sort()) {
      if (!pid.startsWith(prefix)) continue;
      const m = matches[pid];
      const n = defaultNames[pid] || `#${pid}`;
      
      let hot = '';
      if (m.kh > 0.65) hot = '🔥';
      else if (m.ka > 0.55) hot = '🔥';
      else if (m.kh < 0.35 || (m.ka < 0.40 && m.kh < 0.50)) hot = '💤';
      
      console.log(`${n} | H:${m.h} D:${m.d} A:${m.a} | 投注:${m.gh}% ${m.gd}% ${m.ga}% | 凯利:${m.kh} ${m.kd} ${m.ka} ${hot}`);
    }
  } catch (err) {
    console.error('Error:', err.message);
  }
}

main();
