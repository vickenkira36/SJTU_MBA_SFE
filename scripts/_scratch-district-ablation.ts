// scripts/_scratch-district-ablation.ts —— 区县集中度惩罚项消融实验（临时脚本，下划线前缀）
//
// 与 scripts/run-experiment.ts 唯一的差别：多一个 --district-threshold 参数，
// 用于覆盖 district_concentration 软约束的 threshold（optimizer.ts:98 / 246-248）。
//   --district-threshold 0   → 关闭区县惩罚（optimizer.ts:246 的 `> 0` 守卫拦掉整项）
//   --district-threshold 1   → 与现状（replicates/main）等价，用于校验本脚本无额外偏差
//   --district-threshold 3   → 放宽：每多 3 个区县才折算 1 个惩罚单位
//
// 用法：
//   npx tsx scripts/_scratch-district-ablation.ts --province 湖南省 \
//       --district-threshold 0 --output-dir data/case/output/_ablation-district/dt0/湖南-r1
//
// 批量：bash scripts/_scratch-district-ablation.sh
//
// 其余参数（--dataset / --province / --mode / --iterations / --output-dir）与 run-experiment.ts 一致。

import * as XLSX from 'xlsx';
import * as fs from 'fs';
import * as path from 'path';
import {
  Hospital,
  Territory,
  Constraint,
  HistoricalAssignment,
  OptimizationResult,
  AlgorithmMode,
} from '../src/types';
import { optimizeByProvince } from '../src/lib/optimizer';

// === CLI 参数 ===
const args = process.argv.slice(2);
function getArg(key: string, fallback?: string): string | undefined {
  const i = args.indexOf(`--${key}`);
  return i >= 0 ? args[i + 1] : fallback;
}
const dataset = (getArg('dataset') || 'bc').toLowerCase();
const province = getArg('province');
const algorithmMode = (getArg('mode') || 'option2') as AlgorithmMode;
const provinceTag = province ? province.replace('市', '').replace('省', '') : 'all';
const districtThreshold = Number(getArg('district-threshold') ?? '1');
const outputDir =
  getArg('output-dir') || `data/case/output/_ablation-district/dt${districtThreshold}-${provinceTag}`;

const iterArg = getArg('iterations');
if (iterArg) {
  process.env.SA_ITERATIONS = iterArg;
  console.log(`[ablation] override SA iterations = ${iterArg}`);
}
console.log(`[ablation] districtThreshold = ${districtThreshold}`);

// === xlsx 读取工具 ===
function readSheet<T = Record<string, unknown>>(p: string): T[] {
  const wb = XLSX.readFile(p);
  return XLSX.utils.sheet_to_json<T>(wb.Sheets[wb.SheetNames[0]]);
}

type HcoRecord = {
  inscode: string;
  insname: string;
  区县?: string;
  城市?: string;
  省份?: string;
  纬度?: number;
  经度?: number;
};
function loadHcoMaster(p: string): Map<string, HcoRecord> {
  const rows = readSheet<HcoRecord>(p);
  return new Map(rows.map((r) => [r.inscode, r]));
}

function loadHospitals(p: string, hco: Map<string, HcoRecord>): Hospital[] {
  type Row = {
    inscode: string;
    insname: string;
    省份?: string;
    销量?: number;
    潜力?: number;
    销量归一化?: number;
    潜力归一化?: number;
    index?: number;
    产品组?: string;
  };
  const rows = readSheet<Row>(p);
  return rows.map((r, idx) => {
    const meta = hco.get(r.inscode) || ({} as HcoRecord);
    return {
      id: `H_${idx}_${r.inscode}`,
      inscode: r.inscode,
      insname: r.insname || meta.insname || '',
      district: meta.区县 || '',
      city: meta.城市 || '',
      province: r.省份 || meta.省份 || '',
      latitude: typeof meta.纬度 === 'number' ? meta.纬度 : 0,
      longitude: typeof meta.经度 === 'number' ? meta.经度 : 0,
      sales: r.销量 || 0,
      potential: r.潜力 || 0,
      salesNorm: r.销量归一化 || 0,
      potentialNorm: r.潜力归一化 || 0,
      index: r.index || 0,
      productGroup: r.产品组 || '',
    } as Hospital;
  });
}

function loadTerritories(p: string): Territory[] {
  type Row = { TRTY_CODE: string; Rep?: string; 省份?: string; 大区?: string; LEL?: string; 产品组?: string };
  const rows = readSheet<Row>(p);
  return rows.map((r, idx) => ({
    id: `T_${idx}_${r.TRTY_CODE}`,
    trtyCode: r.TRTY_CODE,
    rep: r.Rep || '',
    province: r.省份 || '',
    region: r.大区 || '',
    lel: r.LEL || '',
    productGroup: r.产品组 || '',
  } as Territory));
}

function loadHistorical(p: string): HistoricalAssignment[] {
  type Row = { inscode: string; TRTY_CODE: string; 产品组?: string; 比例?: number };
  const rows = readSheet<Row>(p);
  return rows.map((r) => ({
    inscode: r.inscode,
    trtyCode: r.TRTY_CODE,
    productGroup: r.产品组 || '',
    portion: r.比例 != null ? r.比例 : 1,
  }));
}

// === 约束：与 run-experiment.ts 的 defaultConstraints() 完全一致，仅 district.threshold 可调 ===
function ablationConstraints(dt: number): Constraint[] {
  return [
    { id: 'idx_range', description: 'Index 偏差软约束（阈值 200）', type: 'index_range', priority: 'soft', threshold: 200, valid: true },
    { id: 'capacity', description: '单辖区医院数软约束', type: 'capacity', priority: 'soft', threshold: 1, valid: true },
    { id: 'city_limit', description: '单辖区城市数软约束（c_max=5）', type: 'city_limit', priority: 'soft', threshold: 1, value: 5, valid: true },
    { id: 'distance', description: '辖区地理跨度', type: 'geographic_distance', priority: 'soft', threshold: 10, valid: true },
    { id: 'district', description: '区县集中度', type: 'district_concentration', priority: 'soft', threshold: dt, valid: true },
    { id: 'split', description: '大医院拆分阈值（1.5x 理想值）', type: 'hospital_split', priority: 'soft', value: 1.5, valid: true },
  ];
}

async function main() {
  console.log(`\n${'='.repeat(60)}`);
  console.log(`消融运行：${dataset.toUpperCase()}，省份=${province || '全国'}，districtThreshold=${districtThreshold}`);
  console.log(`输出目录：${outputDir}`);
  console.log('='.repeat(60));

  const hco = loadHcoMaster('data/case/hco-master.xlsx');
  let hospitals = loadHospitals(`data/case/${dataset}/hospitals.xlsx`, hco);
  let territories = loadTerritories(`data/case/${dataset}/territories.xlsx`);
  let historical = loadHistorical(`data/case/${dataset}/historical.xlsx`);

  if (province) {
    hospitals = hospitals.filter((h) => h.province === province);
    territories = territories.filter((t) => t.province === province);
    const hSet = new Set(hospitals.map((h) => h.inscode));
    historical = historical.filter((ha) => hSet.has(ha.inscode));
    const tSet = new Set(territories.map((t) => t.trtyCode));
    historical = historical.filter((ha) => tSet.has(ha.trtyCode));
    console.log(`  ${province}: hospitals=${hospitals.length}, territories=${territories.length}, historical=${historical.length}`);
  }

  const startTime = Date.now();
  const result: OptimizationResult = optimizeByProvince(
    hospitals,
    territories,
    ablationConstraints(districtThreshold),
    (cur, tot, prov) => {
      if (cur === tot) console.log(`  ✓ ${prov} (${cur}/${tot})`);
    },
    historical,
    [],
    [],
    algorithmMode,
  );
  const elapsedSec = (Date.now() - startTime) / 1000;
  console.log(`\n→ 完成 ${elapsedSec.toFixed(1)}s, score=${result.score.toFixed(0)}`);

  fs.mkdirSync(outputDir, { recursive: true });
  const resultJson = {
    meta: {
      dataset,
      province: province || 'all',
      algorithmMode,
      districtThreshold,
      elapsedSec,
      hospitalsCount: hospitals.length,
      territoriesCount: territories.length,
      historicalCount: historical.length,
      timestamp: new Date().toISOString(),
    },
    score: result.score,
    constraintsSatisfied: result.constraintsSatisfied,
    constraintsTotal: result.constraintsTotal,
    changeRate: result.changeRate,
    territoryResults: result.territoryResults.map((tr) => ({
      trtyCode: tr.territory.trtyCode,
      rep: tr.territory.rep,
      province: tr.territory.province,
      productGroup: tr.territory.productGroup,
      hospitalCount: tr.hospitalCount,
      cityCount: tr.cityCount,
      totalIndex: tr.totalIndex,
      totalSales: tr.totalSales,
      totalPotential: tr.totalPotential,
      hospitals: tr.hospitals.map((h) => ({
        inscode: h.inscode,
        city: h.city,
        district: h.district,
        index: h.index,
        latitude: h.latitude,
        longitude: h.longitude,
      })),
    })),
    assignments: result.assignments,
  };
  fs.writeFileSync(path.join(outputDir, 'result.json'), JSON.stringify(resultJson, null, 2));
  fs.writeFileSync(
    path.join(outputDir, 'as-is.json'),
    JSON.stringify({ historical, hospitalsCount: hospitals.length, territoriesCount: territories.length }, null, 2),
  );
  console.log(`→ 输出：${outputDir}/result.json`);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
