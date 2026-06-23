"""
HDFS 数据分卷打包脚本 —— 将 hdfs_bundle 打成 tar 并按指定大小分卷

背景：Hadoop 虚拟机网页上传有大文件限制，需要将 HDFS 数据包分卷传输。
本脚本将 hdfs_bundle 目录打包为一个 tar 文件后，按指定大小切分为多个分卷文件。

分卷文件命名规则：hdfs_bundle.tar.part001, .part002, .part003 ...
每个分卷默认 500MB（可通过 --chunk-mb 调整）。

输出：
  - bigdata/data/hdfs_bundle_parts/hdfs_bundle.tar.part* 分卷文件
  - bigdata/data/hdfs_bundle_parts/manifest.json（分卷说明文件）

manifest.json 内容说明：
  - archive：原始 tar 包名
  - chunk_mb：分卷大小
  - parts：所有分卷文件列表
  - total_parts：分卷总数
  - reassemble_cmd：在 VM 上重组合并的命令
  - extract_cmd：解压命令

使用流程：
  1. 执行 prepare_hdfs_bundle.py 生成 hdfs_bundle 目录
  2. 执行本脚本将 hdfs_bundle 分卷打包
  3. 将分卷文件上传到 Hadoop VM
  4. 在 VM 上执行重组命令：cat hdfs_bundle.tar.part* > hdfs_bundle.tar
  5. 解压：tar xf hdfs_bundle.tar -C ~/hadoop_project/bigdata/data/

执行方式（在项目根目录）：
  python bigdata/scripts/split_bundle_for_web.py                  # 默认 500MB/卷
  python bigdata/scripts/split_bundle_for_web.py --chunk-mb 300   # 自定义 300MB/卷
"""
from __future__ import annotations

import argparse
import json
import sys
import tarfile
from pathlib import Path

# 项目路径常量
ROOT = Path(__file__).resolve().parents[2]                # 项目根目录
BUNDLE = ROOT / "bigdata" / "data" / "hdfs_bundle"       # 待打包的 HDFS 数据目录
OUT_DIR = ROOT / "bigdata" / "data" / "hdfs_bundle_parts"  # 分卷输出目录
CHUNK_BYTES_DEFAULT = 500 * 1024 * 1024                    # 默认分卷大小：500MB


def split_file(src: Path, chunk_bytes: int) -> list[str]:
    """
    将源文件按 chunk_bytes 字节切分为多个分卷
    
    参数：
        src (Path): 源文件路径（打包好的 tar）
        chunk_bytes (int): 每个分卷的字节数
    
    返回：
        list[str]: 分卷文件名列表（如 ['hdfs_bundle.tar.part001', ...]）
    """
    parts: list[str] = []
    with src.open("rb") as f:
        idx = 1
        while True:
            chunk = f.read(chunk_bytes)
            if not chunk:                                  # 读取完毕
                break
            part_name = f"{src.name}.part{idx:03d}"        # 生成分卷文件名
            part_path = OUT_DIR / part_name
            part_path.write_bytes(chunk)                   # 写入分卷文件
            parts.append(part_name)
            idx += 1
    return parts


def main() -> int:
    """主函数：打包 tar → 分卷切割 → 生成清单文件"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--chunk-mb", type=int, default=500,  # 分卷大小（MB）
                        help="每个分卷的最大大小（MB），默认 500")
    args = parser.parse_args()
    chunk_bytes = args.chunk_mb * 1024 * 1024               # 转为字节数

    # 检查 hdfs_bundle 目录是否存在
    if not BUNDLE.exists():
        print(f"ERROR: 未找到 {BUNDLE}")
        print("提示：请先运行 prepare_hdfs_bundle.py 生成打包目录")
        return 1

    # 清理旧的输出目录
    if OUT_DIR.exists():
        for p in OUT_DIR.iterdir():
            if p.is_file():
                p.unlink()
    else:
        OUT_DIR.mkdir(parents=True)

    # ── 步骤 1：将 hdfs_bundle 目录打包为 tar ──
    archive = OUT_DIR / "hdfs_bundle.tar"
    print(f"打包 tar: {archive.name} ...")
    with tarfile.open(archive, "w") as tar:
        tar.add(BUNDLE, arcname="hdfs_bundle")              # arcname 控制解压后的目录名

    archive_mb = round(archive.stat().st_size / 1024 / 1024, 2)
    print(f"  tar 体积: {archive_mb} MB，开始分卷 ({args.chunk_mb} MB/卷) ...")

    # ── 步骤 2：按指定大小分卷切割 tar 包 ──
    parts = split_file(archive, chunk_bytes)
    archive.unlink()                                        # 删除原始 tar，仅保留分卷

    # ── 步骤 3：生成分卷说明文件 manifest.json ──
    manifest = {
        "archive": "hdfs_bundle.tar",
        "chunk_mb": args.chunk_mb,
        "parts": parts,
        "total_parts": len(parts),
        "reassemble_cmd": "cat hdfs_bundle.tar.part* > hdfs_bundle.tar",   # VM 端合并命令
        "extract_cmd": "tar xf hdfs_bundle.tar -C ~/hadoop_project/bigdata/data/",  # VM 端解压命令
    }
    (OUT_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # ── 步骤 4：打印结果 ──
    print(f"\n完成: {OUT_DIR.relative_to(ROOT)}")
    print(f"  共 {len(parts)} 个分卷，请全部上传到 master ~/bundle_parts/")
    for p in parts:
        size_mb = round((OUT_DIR / p).stat().st_size / 1024 / 1024, 1)
        print(f"    {p}  ({size_mb} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
