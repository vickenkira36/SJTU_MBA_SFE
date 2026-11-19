#!/usr/bin/env bash
# scripts/exp/run-all.sh —— 评阅意见补充实验（修改计划第三部分 3.4：实验 A、B、C、E）
# 每个配置 × 三省 × 种子 1..N，结果写入 data/case/output/exp/<组>/<配置>/<省>-s<种子>/
# 用法：bash scripts/exp/run-all.sh [N]   （N 默认 10；PAR 控制并发，默认 6）
set -e
N="${1:-10}"; PAR="${PAR:-6}"
ROOT="data/case/output/exp"
PROVS=("上海市:上海" "湖南省:湖南" "新疆维吾尔自治区:新疆")

# 配置：<组>/<配置名>|<run-exp.ts 参数>
CONFIGS=(
  "base/default|"
  # A 单阶段对照：第一阶段加入历史惩罚（阈值越小越重），退火前先对齐簇编号
  "A/hist6400|--mode option1 --hist-align --hist-threshold 6400"
  "A/hist1600|--mode option1 --hist-align --hist-threshold 1600"
  "A/hist800|--mode option1 --hist-align --hist-threshold 800"
  "A/hist400|--mode option1 --hist-align --hist-threshold 400"
  "A/hist200|--mode option1 --hist-align --hist-threshold 200"
  "A/hist100|--mode option1 --hist-align --hist-threshold 100"
  # B 初始解对照（之后同样退火）
  "B/random|--init random"
  "B/kmeans|--init kmeans"
  # C 去掉某一环节
  "C/layered-noSA|--skip-sa"
  "C/random-noSA|--init random --skip-sa"
  "C/kmeans-noSA|--init kmeans --skip-sa"
  "C/noSplit|--no-split"
  # E 参数敏感性（一次只动一个）
  "E/ws0.3|--ws 0.3"
  "E/ws0.7|--ws 0.7"
  "E/theta100|--idx-theta 100"
  "E/theta150|--idx-theta 150"
  "E/theta250|--idx-theta 250"
  "E/theta300|--idx-theta 300"
  "E/city3|--city-max 3"
  "E/city4|--city-max 4"
  "E/city6|--city-max 6"
  "E/cap8|--cap-max 8"
  "E/cap10|--cap-max 10"
  "E/cap20|--cap-max 20"
  "E/dist1|--dist-coef 1"
  "E/dist5|--dist-coef 5"
  "E/dist10|--dist-coef 10"
  "E/hungLinear|--hung-power 1 --hung-scale 0.6"
  "E/hungNoGeo|--hung-district 0 --hung-city 0"
  "E/hungGeoX2|--hung-district 200 --hung-city 100"
)

JOBS="$(mktemp)"
for cfg in "${CONFIGS[@]}"; do
  name="${cfg%%|*}"; params="${cfg#*|}"
  for pair in "${PROVS[@]}"; do
    full="${pair%%:*}"; tag="${pair##*:}"
    for s in $(seq 1 "$N"); do
      # 行尾不能留空格：xargs -L 会把行尾带空格的行与下一行拼接
      echo "${ROOT}/${name}/${tag}-s${s} ${full} --seed ${s}${params:+ ${params}}" >> "$JOBS"
    done
  done
done
echo "共 $(wc -l < "$JOBS" | tr -d ' ') 次运行，并发 ${PAR}"
xargs -P "$PAR" -L 1 bash scripts/exp/run-one.sh < "$JOBS" | grep -cE '^\[(ok|skip)\]' || true
rm -f "$JOBS"
echo "完成：python3 scripts/exp/aggregate.py"
