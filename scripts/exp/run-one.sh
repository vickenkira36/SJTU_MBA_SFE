#!/usr/bin/env bash
# 跑一次实验并计算指标：run-one.sh <输出目录> <省全名> [run-exp.ts 的其余参数...]
out="$1"; prov="$2"; shift 2
[ -f "${out}/metrics.json" ] && { echo "[skip] ${out}"; exit 0; }
mkdir -p "$out"
npx tsx scripts/exp/run-exp.ts --dataset bc --province "$prov" --output-dir "$out" "$@" > "${out}/run.log" 2>&1
python3 scripts/compute-metrics.py "${out}/result.json" >> "${out}/run.log" 2>&1
[ -f "${out}/metrics.json" ] && echo "[ok] ${out}" || echo "[FAIL] ${out}"
