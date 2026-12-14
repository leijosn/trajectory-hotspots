#!/usr/bin/env bash
# 图像数据批量清洗入口：校验环境 -> 统计原始规模 -> 调用清洗脚本 -> 打印结果摘要 -> 记录运行日志
# 用法：bash scripts/clean_images.sh [源目录] [目标目录]
#      BLUR_THRESH=60 bash scripts/clean_images.sh data/raw data/clean

set -euo pipefail

SRC="${1:-data/raw}"
DST="${2:-data/clean}"
REPORT="data/clean_report.csv"
LOG_DIR="data/logs"
STAMP="$(date +%Y%m%d_%H%M%S)"

mkdir -p "$LOG_DIR" "$DST"
LOG="$LOG_DIR/clean_${STAMP}.log"

# 1. 参数与环境检查
if [ ! -d "$SRC" ]; then
  echo "[ERROR] 源目录不存在: $SRC" | tee -a "$LOG"
  exit 1
fi

PY="${PYTHON:-python3}"
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "[ERROR] 未找到 $PY，请先安装 Python 并加入 PATH" | tee -a "$LOG"
  exit 1
fi

# 2. 统计原始规模：总数量、总体积、各类格式数量
TOTAL=$(find "$SRC" -type f \( -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.png' -o -iname '*.bmp' -o -iname '*.webp' \) | wc -l | tr -d ' ')
SIZE=$(du -sh "$SRC" 2>/dev/null | cut -f1)
echo "[INFO] 源目录 $SRC：$TOTAL 张，合计 $SIZE" | tee -a "$LOG"
for ext in jpg png jpeg webp bmp; do
  n=$(find "$SRC" -type f -iname "*.${ext}" | wc -l | tr -d ' ')
  [ "$n" -gt 0 ] && echo "       - ${ext}: $n" | tee -a "$LOG"
done

# 3. 执行清洗
"$PY" scripts/image_clean.py --src "$SRC" --dst "$DST" --report "$REPORT" --blur-thresh "${BLUR_THRESH:-30}" 2>&1 | tee -a "$LOG"

# 4. 结果摘要
KEPT=$(find "$DST" -type f | wc -l | tr -d ' ')
echo "[DONE] 清洗完成：$TOTAL -> $KEPT 张，明细见 $REPORT，日志 $LOG" | tee -a "$LOG"

# 5. 清理 7 天前的日志，避免长期运行堆积
find "$LOG_DIR" -name 'clean_*.log' -mtime +7 -delete
