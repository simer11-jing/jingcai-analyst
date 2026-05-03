#!/usr/bin/env node
/**
 * okooo.com 赛果解析器
 * 用途：查询历史比赛结果（用于复盘）
 * 
 * 用法: node parse_results.js [日期]
 *       node parse_results.js 2026-04-17
 */

const https = require('https');

function fetch(url) {
  return new Promise((resolve, reject) => {
    https.get(url, {
      headers: {
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8'
      }
    }, (res) => {
      let data = '';
      res.on('data', chunk => data += chunk);
      res.on('end', () => resolve(data));
      res.on('error', reject);
    }).on('error', reject);
  });
}

async function getResults(date) {
  const url = `https://www.okooo.com/jingcai/kaijiang/`;
  console.log(`Fetching ${url}...`);
  
  // 注意：这个页面需要浏览器渲染，curl只能拿到骨架
  // 实际使用时通过 Playwright 截图或提取innerText
  console.log('⚠️ 需要浏览器渲染，请使用 Playwright 版本：');
  console.log('   node scripts/parse_results_pw.js [日期]');
  console.log('\n或者手动访问：https://www.okooo.com/jingcai/kaijiang/');
}

// Playwright版本
async function getResultsPW(page) {
  await page.goto('https://www.okooo.com/jingcai/kaijiang/', {
    timeout: 20000,
    waitUntil: 'domcontentloaded'
  });
  await page.waitForTimeout(3000);
  
  const text = await page.evaluate(() => document.body.innerText);
  const lines = text.split('\n').map(l => l.trim()).filter(l => l.length > 0);
  
  const results = [];
  let currentSection = '';
  const leagues = ['澳超', '韩职', '日职', '日乙', '德乙', '德甲', '英超', '英冠', '意甲', '法甲', '法乙', '瑞超', '挪超', '芬超', '葡超', '美职', '西甲', '瑞典超', '欧冠', '欧联', '欧协'];
  
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    
    if (line.match(/^周五\d+/)) currentSection = '周五';
    else if (line.match(/^周六\d+/)) currentSection = '周六';
    else if (line.match(/^周四\d+/)) currentSection = '周四';
    
    if (leagues.some(l => line.includes(l))) {
      const league = leagues.find(l => line.includes(l));
      const homeLine = lines[i+2] || '';
      const awayLine = lines[i+3] || '';
      const scoreLine = lines[i+4] || '';
      
      const scoreMatch = scoreLine.match(/(\d)-(\d)\s+(\d)-(\d)/);
      
      if (homeLine && awayLine && scoreMatch) {
        results.push({
          section: currentSection,
          league,
          home: homeLine.replace(/\[\d+\]/g, ''),
          away: awayLine.replace(/\[\d+\]/g, ''),
          halfScore: `${scoreMatch[1]}-${scoreMatch[2]}`,
          fullScore: `${scoreMatch[3]}-${scoreMatch[4]}`,
        });
      }
    }
  }
  
  return results;
}

module.exports = { getResults, getResultsPW };

// 如果直接运行
if (require.main === module) {
  getResults(process.argv[2]);
}
