#!/usr/bin/env bash
# scripts/_scratch-district-ablation.sh —— 区县惩罚消融批跑（临时脚本）
#
# 网格：districtThreshold ∈ {0,1,2,3,5} × 3 省 × N 次重复，迭代数走默认 500000（与 replicates/main 一致）。
# dt=1 这一档是"复刻现状"，用于校验本脚本与 run-experiment.ts 等价。
#
# 用法：bash scripts/_scratch-district-ablation.sh [N]     （N 默认 10，PAR 控制并发）
# 汇总：python3 scripts/_scratch-district-report.py

set -e
N="${1:-10}"
PAR="${PAR:-6}"
ROOT="data/case/output/_ablation-district"
PROVINCES=("上海市:上海" "湖南省:湖南" "新疆维吾尔自治区:新疆")
DTS=(0 1 2 3 5)

mkdir -p "$ROOT"
JOBS="$(mktemp)"
for pair in "${PROVINCES[@]}"; do
    full="${pair%%:*}"; tag="${pair##*:}"
    for dt in "${DTS[@]}"; do
        for r in $(seq 1 "$N"); do
            echo "${full} ${ROOT}/dt${dt}/${tag}-r${r} ${dt}" >> "$JOBS"
        done
    done
done

echo "共 $(wc -l < "$JOBS" | tr -d ' ') 次运行，并发 ${PAR}"

run_one() {
    local full="$1" out="$2" dt="$3"
    [ -f "${out}/metrics.json" ] && { echo "[skip] ${out}"; return 0; }
    mkdir -p "$out" || return 0
    npx tsx scripts/_scratch-district-ablation.ts --dataset bc --province "$full" \
        --district-threshold "$dt" --output-dir "$out" > "${out}/run.log" 2>&1
    python3 scripts/compute-metrics.py "${out}/result.json" >> "${out}/run.log" 2>&1
    [ -f "${out}/metrics.json" ] && echo "[ok] ${out}" || echo "[FAIL] ${out}"
}
export -f run_one

xargs -P "$PAR" -n 3 bash -c 'run_one "$0" "$1" "$2"' < "$JOBS"
rm -f "$JOBS"
echo "✓ 完成。下一步：python3 scripts/_scratch-district-report.py"
