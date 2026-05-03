#!/usr/bin/env node
/**
 * okooo.com 赛果解析器（Playwright版本）
 * 用于需要浏览器渲染的页面抓取
 * 
 * 用法: node parse_results_pw.js [日期]
 */

const { chromium } = require('playwright');

const LEAGUES = ['澳超', '韩职', '日职', '日乙', '德乙', '德甲', '英超', '英冠', '意甲', '法甲', '法乙', '瑞超', '挪超', '芬超', '葡超', '美职', '西甲', '瑞典超', '欧冠', '欧联', '欧协'];

async function main() {
  const browser = await chromium.launch({
    headless: true,
    args: ['--no-sandbox', '--disable-blink-features=AutomationControlled']
  });
  
  const context = await browser.newContext({
    userAgent: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    extraHTTPHeaders: {'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8'}
  });
  
  const page = await context.newPage();
  await page.goto('https://www.okooo.com/jingcai/kaijiang/', {
    timeout: 20000,
    waitUntil: 'domcontentloaded'
  });
  await page.waitForTimeout(3000);
  
  const text = await page.evaluate(() => document.body.innerText);
  const lines = text.split('\n').map(l => l.trim()).filter(l => l.length > 0);
  
  const results = [];
  let currentSection = '';
  
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    
    if (line.match(/^周五\d+/)) currentSection = '周五';
    else if (line.match(/^周六\d+/)) currentSection = '周六';
    else if (line.match(/^周四\d+/)) currentSection = '周四';
    
    const league = LEAGUES.find(l => line.includes(l));
    if (league) {
      const homeLine = lines[i+2] || '';
      const awayLine = lines[i+3] || '';
      const scoreLine = lines[i+4] || '';
      
      const scoreMatch = scoreLine.match(/(\d)-(\d)\s+(\d)-(\d)/);
      
      if (homeLine && awayLine && scoreMatch) {
        results.push({
          section: currentSection,
          league,
          home: homeLine.replace(/\[\d+\]/g, '').trim(),
          away: awayLine.replace(/\[\d+\]/g, '').trim(),
          halfScore: `${scoreMatch[1]}-${scoreMatch[2]}`,
          fullScore: `${scoreMatch[3]}-${scoreMatch[4]}`,
        });
      }
    }
  }
  
  // 输出周五结果
  const friday = results.filter(r => r.section === '周五');
  console.log(`\n=== 周五赛果 (${friday.length}场) ===\n`);
  friday.forEach(r => {
    console.log(`${r.league} | ${r.home} vs ${r.away} | 半场:${r.halfScore} 全场:${r.fullScore}`);
  });
  
  await browser.close();
}

main().catch(e => { console.error('Error:', e.message); process.exit(1); });
