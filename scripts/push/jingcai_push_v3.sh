#!/bin/bash
# 竞彩统一推送 v3 - 使用 jingcai_card_v3.py + message 工具
# 用法: jingcai_push_v3.sh <morning|afternoon|evening|review>

set -e
TYPE=${1:-morning}
LOG="/tmp/jingcai_push_v3.log"
DATE=$(date '+%Y-%m-%d %H:%M:%S')
SCRIPT="/home/jinghao/.openclaw/workspace/skills/jingcai-analyst/scripts/push/jingcai_card_v3.py"
CHAT_ID="chat:oc_38be036ebc325a46d052ddc418731e69"

echo "[$DATE] === 竞彩推送 $TYPE ===" >> "$LOG"

# 1. 生成卡片 JSON
CARD_JSON=$(python3 "$SCRIPT" "$TYPE" 2>> "$LOG")
if [ $? -ne 0 ] || [ -z "$CARD_JSON" ]; then
    echo "[$DATE] ❌ 卡片生成失败" >> "$LOG"
    exit 1
fi

# 2. 从 JSON 提取核心内容用于 message 工具
MSG=$(echo "$CARD_JSON" | python3 -c "
import json, sys
d = json.load(sys.stdin)
title = d['card']['header']['title']['content']
elems = d['card']['elements']
lines = ['## ' + title, '']
for e in elems:
    t = e.get('tag','')
    if t == 'hr':
        lines.extend(['---', ''])
    elif t == 'div' and 'text' in e:
        txt = e['text']['content']
        # 处理各种标题
        if txt.startswith('**📊'):
            lines.extend(['### 📊 今日重点', ''])
            for ln in txt.replace('**📊 今日重点**\n\n', '').split('\n'):
                if ln.strip():
                    lines.append(ln.strip())
            lines.append('')
        elif txt.startswith('**⭐'):
            lines.extend(['### ⭐ 稳单推荐', ''])
        elif txt.startswith('**💎'):
            lines.extend(['### 💎 高价值推荐', ''])
        elif txt.startswith('**🎯'):
            lines.extend(['### 🎯 博单推荐', ''])
        elif txt.startswith('**💡'):
            lines.extend(['### 💡 混合串关', ''])
            for ln in txt.replace('**💡 混合串关 2串**\n\n', '').split('\n'):
                if ln.strip():
                    lines.append(ln.strip())
            lines.append('')
        elif txt.startswith('**📋'):
            lines.extend(['### 📋 今日全部比赛数据', ''])
            for ln in txt.replace('**📋 今日全部比赛数据**\n\n\n', '').split('\n\n'):
                if ln.strip():
                    lines.append(ln.strip())
            lines.append('')
        elif 'vs' in txt:
            lines.append(txt.replace('\n\n', '\n'))
            lines.append('')
    elif t == 'note':
        now = d.get('_now', '')
        lines.extend(['---', e['elements'][0]['content']])
print('\n'.join(lines))
" 2>> "$LOG")

if [ -z "$MSG" ]; then
    echo "[$DATE] ❌ 消息转换失败" >> "$LOG"
    exit 1
fi

# 3. 用 message 工具推送
echo "$MSG" | head -5 >> "$LOG"
echo "[$DATE] 📤 推送中..." >> "$LOG"

openclaw message send \
    --channel feishu \
    --target "$CHAT_ID" \
    --message "$MSG" 2>> "$LOG"

if [ $? -eq 0 ]; then
    echo "[$DATE] ✅ 推送成功" >> "$LOG"
else
    echo "[$DATE] ❌ 推送失败" >> "$LOG"
    exit 1
fi
