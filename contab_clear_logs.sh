#!/bin/bash
# 清理项目 logs/ 目录中超过指定天数的日志文件并可被 crontab 定时执行
# 用法:
#   crontab_clear_logs.sh [DAYS]
# 默认 DAYS=30
# crontab 示例（每天 03:00 执行，并将输出写入 clear_logs.log）:
# 0 3 * * * /home/qianshouyi/newsSpider/crontab_clear_logs.sh 30 >> /home/qianshouyi/newsSpider/logs/clear_logs.log 2>&1

set -euo pipefail

# 项目根目录（脚本放在项目根）
BASE_DIR="$(cd "$(dirname "$0")" && pwd)"
LOG_DIR="${BASE_DIR}/logs"
DAYS="${1:-30}"

if [ ! -d "$LOG_DIR" ]; then
  echo "$(date '+%F %T') - 目录不存在: $LOG_DIR" >&2
  exit 0
fi

echo "$(date '+%F %T') - 开始清理：${LOG_DIR} 中 ${DAYS} 天之前的日志文件"

# 匹配常见日志文件名（.log, .log.json, .json 等），如需扩展可修改 -name 模式
find "$LOG_DIR" -type f \( -name '*.log' -o -name '*.log.*' -o -name '*.log.json' -o -name '*.json' \) -mtime +"$DAYS" -print -delete

echo "$(date '+%F %T') - 清理完成"
