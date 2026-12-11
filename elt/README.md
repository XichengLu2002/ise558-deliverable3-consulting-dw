# Deliverable 3 — dbt ELT Pipeline ( Consulting Firm Data Warehouse )

## 目录结构

```
elt/
├─ consulting_elt/          dbt 项目（staging 12 视图 / snapshots 3 / marts 7维+6事实 / tests）
├─ profiles.yml             dbt 目标配置（duckdb 本地开发 + snowflake 正式）
├─ loader.py                RAW 装载器 — DuckDB 目标（本地开发/验证）
├─ loader_sf.py             RAW 装载器 — Snowflake 目标（正式运行）
├─ run_pipeline.py          12 个月顺序执行 — DuckDB（FEB 跑两遍演示幂等）
├─ run_pipeline_sf.py       12 个月顺序执行 — Snowflake
├─ validate.py              三个 DataMart 业务报表验证 — DuckDB
├─ validate_sf.py           同上 — Snowflake
├─ make_colab.py            从磁盘文件重新生成 Deliverable3_Colab.ipynb（保持同步）
├─ build_report.py          生成 PDF 报告（自动优先用 evidence_sf/ 的 Snowflake 证据）
├─ evidence/                DuckDB 运行证据（每月 dbt 日志、SCD 前后对比、验证结果）
└─ evidence_sf/             Snowflake 运行证据（正式提交用）
```

## 运行方式

### 本地开发验证（DuckDB，无需 Snowflake）
```powershell
cd "D:\26fall homework\558\group work\3\elt"
.\.venv\Scripts\python.exe run_pipeline.py     # 12 个月 + FEB 幂等演示
.\.venv\Scripts\python.exe validate.py         # 三个业务报表验证
```

### Snowflake 正式运行
```powershell
$env:SF_ACCOUNT="xpxpqft-nn63317"
$env:SF_USER="<snowflake 用户名>"
$env:SF_PASSWORD="<snowflake 密码>"
.\.venv\Scripts\python.exe run_pipeline_sf.py --fresh   # --fresh 先删库重建
.\.venv\Scripts\python.exe validate_sf.py
.\.venv\Scripts\python.exe build_report.py              # 重新生成 PDF（自动切 Snowflake 证据）
```

### 重新生成 Colab notebook
改了 dbt 模型或脚本之后：
```powershell
.\.venv\Scripts\python.exe make_colab.py
```

## 关键设计（写报告/答辩用）

- **四层架构**：RAW（Python 装载，按 extract_month 分区，重载幂等）→ STAGING（视图）→ SNAPSHOTS（check 策略）→ MARTS（维度表 + 增量事实）
- **SCD2 = business_unit_id**（Gary Fisher id=23，JUN 快照首现，生效 2025-06-01）
- **SCD1 = email**（Jessica Pope id=24，OCT 快照首现，2025-10-01）
- **大坑**：dbt snapshot 的 check 策略只跟踪 check_cols，email 变更不会写回旧快照行 —— SCD1 属性必须从当月 staging 切片广播到所有版本（见 dim_consultant.sql 的 latest_attributes）
- **增量策略**：周期快照事实 delete+insert（键含月份）；append-only 事实 not-exists 过滤
- **收入规则**：T&M = 工时×billing_rate(项目,职级)；FP = 固定价×计划工时加权完工%；人力成本 = 工时×年薪/2080
- **变更生效日** = 首次出现的月份的 1 号（DATE_TRUNC('month', extract_date)）
