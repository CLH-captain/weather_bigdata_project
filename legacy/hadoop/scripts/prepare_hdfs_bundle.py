"""
HDFS 数据打包脚本 —— 将 raw（原始数据）+ warehouse（已处理数据）整理为 HDFS 上传目录

功能说明：
  将 bigdata/data/raw/ 和 bigdata/data/warehouse/ 中的数据按 HDFS 分层结构
  复制到 bigdata/data/hdfs_bundle/ 目录下，方便批量上传到 Hadoop 集群。

HDFS 分层映射：
  ods/raw/quotsoft_weather/  ← 原始气象数据
  ods/raw/quotsoft_air/      ← 原始空气质量数据
  dim/station/               ← 站点维表
  dim/city/                  ← 城市维表
  dwd/weather/hourly/        ← 气象小时级明细
  dwd/weather/daily_station/ ← 气象站点日级明细
  dwd/weather/daily_city/    ← 气象城市日级明细
  dwd/air/hourly/            ← 空气质量小时级明细
  dwd/air/daily/             ← 空气质量日级明细

执行方式（在项目根目录）：
  python bigdata/scripts/prepare_hdfs_bundle.py            # 完整打包（含 raw）
  python bigdata/scripts/prepare_hdfs_bundle.py --no-raw   # 仅 warehouse，减小体积

输出：
  - bigdata/data/hdfs_bundle/ 目录（HDFS 上传根目录）
  - bigdata/data/hdfs_bundle_report.json（打包报告：总体积、各层大小、是否满足 500MB）

注意事项：
  - 若目标目录已存在，会先删除再重建
  - --no-raw 可跳过原始数据分卷，减小最终体积
  - 打包完成后会打印报告及后续操作提示
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

# 项目路径常量
ROOT = Path(__file__).resolve().parents[2]       # 项目根目录
DATA = ROOT / 'bigdata' / 'data'                 # 数据目录
RAW = DATA / 'raw'                               # 原始数据目录
WAREHOUSE = DATA / 'warehouse'                   # 数仓分层数据
BUNDLE = DATA / 'hdfs_bundle'                    # 打包输出目录
REPORT = DATA / 'hdfs_bundle_report.json'         # 打包报告


def dir_size_mb(path: Path) -> float:
    """递归计算目录下所有文件的总大小（单位：MB）"""
    if not path.exists():
        return 0.0
    return round(sum(f.stat().st_size for f in path.rglob('*') if f.is_file()) / 1024 / 1024, 2)


def copy_csv_dir(src: Path, dst: Path) -> int:
    """将源目录中的所有 CSV 文件复制到目标目录，返回复制文件数"""
    if not src.exists():
        return 0
    dst.mkdir(parents=True, exist_ok=True)
    count = 0
    for f in sorted(src.glob('*.csv')):
        shutil.copy2(f, dst / f.name)   # copy2 保留文件元数据（修改时间等）
        count += 1
    return count


def main() -> int:
    """主函数：按 HDFS 分层结构组织数据目录，生成打包报告"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--no-raw', action='store_true', help='不复制 raw（仅 warehouse，体积更小）')
    args = parser.parse_args()

    # 检查 warehouse 数据是否存在
    if not WAREHOUSE.exists():
        print(f'ERROR: 未找到 {WAREHOUSE}')
        return 1

    # 重建 bundle 输出目录
    if BUNDLE.exists():
        shutil.rmtree(BUNDLE)
    BUNDLE.mkdir(parents=True)

    # 记录各层数据大小，最终写入报告
    layers: dict[str, int | float] = {}

    # ── 原始层（raw）：整目录复制 ──
    if not args.no_raw:
        for name in ('quotsoft_weather', 'quotsoft_air'):
            src = RAW / name
            dst = BUNDLE / 'ods' / 'raw' / name
            if src.exists():
                print(f'复制原始层 ods/raw/{name} ...')
                shutil.copytree(src, dst)
                layers[f'ods/raw/{name}'] = dir_size_mb(dst)

    # ── 维表层（dim）：复制站点和城市维表 CSV ──
    dim_station = WAREHOUSE / 'dim' / 'dim_station.csv'
    dim_city = WAREHOUSE / 'dim' / 'dim_city.csv'
    if dim_station.exists():
        dst = BUNDLE / 'dim' / 'station'
        dst.mkdir(parents=True, exist_ok=True)
        shutil.copy2(dim_station, dst / 'dim_station.csv')
        layers['dim/station'] = dir_size_mb(dst)
        print(f'  dim/station')
    if dim_city.exists():
        dst = BUNDLE / 'dim' / 'city'
        dst.mkdir(parents=True, exist_ok=True)
        shutil.copy2(dim_city, dst / 'dim_city.csv')
        layers['dim/city'] = dir_size_mb(dst)
        print(f'  dim/city')

    # ── 明细层（dwd）：复制气象和空气质量各粒度的 CSV ──
    mappings = [
        (WAREHOUSE / 'dwd' / 'weather' / 'hourly', BUNDLE / 'dwd' / 'weather' / 'hourly'),
        (WAREHOUSE / 'dwd' / 'weather' / 'daily_station', BUNDLE / 'dwd' / 'weather' / 'daily_station'),
        (WAREHOUSE / 'dwd' / 'weather' / 'daily_city', BUNDLE / 'dwd' / 'weather' / 'daily_city'),
        (WAREHOUSE / 'dwd' / 'air' / 'hourly', BUNDLE / 'dwd' / 'air' / 'hourly'),
        (WAREHOUSE / 'dwd' / 'air' / 'daily', BUNDLE / 'dwd' / 'air' / 'daily'),
    ]
    for src, dst in mappings:
        n = copy_csv_dir(src, dst)
        if n:
            print(f'  dwd/dim: {dst.relative_to(BUNDLE)} ({n} 个 CSV)')
            layers[str(dst.relative_to(BUNDLE))] = dir_size_mb(dst)

    # ── 元数据文件：manifest.json 和 ods_raw_manifest.json ──
    for meta in ('manifest.json',):
        src = WAREHOUSE / meta
        if src.exists():
            shutil.copy2(src, BUNDLE / meta)

    ods_manifest = WAREHOUSE / 'ods' / 'ods_raw_manifest.json'
    if ods_manifest.exists():
        dst = BUNDLE / 'ods' / 'ods_raw_manifest.json'
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ods_manifest, dst)

    # ── 生成打包报告 ──
    total_mb = dir_size_mb(BUNDLE)
    manifest = {}
    wh_manifest = WAREHOUSE / 'manifest.json'
    if wh_manifest.exists():
        manifest = json.loads(wh_manifest.read_text(encoding='utf-8'))

    report = {
        'bundle_dir': str(BUNDLE.relative_to(ROOT)),
        'total_mb': total_mb,                       # 打包总体积
        'includes_raw': not args.no_raw,             # 是否包含原始数据
        'layers_mb': layers,                         # 各层分项大小
        'warehouse_rows': manifest.get('total_detail_rows'),  # warehouse 总记录数
        'meets_500mb': total_mb >= 500,              # 是否达到 500MB 要求
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')

    # ── 打印打包结果和后续操作提示 ──
    print(f'\n打包完成: {BUNDLE.relative_to(ROOT)}')
    print(f'  总体积: {total_mb} MB')
    print(f'  含 raw: {"是" if not args.no_raw else "否"}')
    print(f'  [{"x" if report["meets_500mb"] else " "}] 体积 >= 500 MB')
    print('\n下一步:')
    print('  1. split_bundle_for_web.ps1 分卷上传数据到 Hive VM / Spark VM')
    print('  2. pack_vm_scripts.ps1 打包脚本上传')
    print('  3. Hive VM:  bash bigdata/run_hive_vm.sh')
    print('  4. Spark VM: bash bigdata/run_spark_vm.sh')
    return 0


if __name__ == '__main__':
    sys.exit(main())
