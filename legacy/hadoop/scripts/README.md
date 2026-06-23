# bigdata/scripts

| 脚本 | 说明 |
|------|------|
| `prepare_hdfs_bundle.py` | 打包 warehouse → `data/hdfs_bundle/` |
| `split_bundle_for_web.ps1` | 分卷 → `data/hdfs_bundle_parts/` |
| `pack_vm_scripts.ps1` | 打包 → `hive_vm_scripts.tar` + `spark_vm_scripts.tar` |

## 本地一键准备

```powershell
python bigdata/scripts/prepare_hdfs_bundle.py --no-raw
powershell -File bigdata/scripts/split_bundle_for_web.ps1
powershell -File bigdata/scripts/pack_vm_scripts.ps1
```

## VM

- Hive VM：`bash bigdata/run_hive_vm.sh`
- Spark VM：`bash bigdata/run_spark_vm.sh`
