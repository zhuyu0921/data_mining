# 示例索引

仓库包含十行合成销售数据、SQL、Notebook、Elyra 工作流、平台工作流定义和示例算法包。销售数据位于 [`examples/data/sales.csv`](../../examples/data/sales.csv)，不含真实业务数据；执行 Notebook 时需确保相对路径对应仓库根目录。

| 示例 | 路径 | 当前说明 |
| --- | --- | --- |
| SQL 查询文本 | [`examples/sql/sales_summary.sql`](../../examples/sql/sales_summary.sql) | 面向名为 `sales` 且含 `region`、`amount` 列的数据表；需要先在目标数据库准备数据及管理员配置的连接。文件本身不创建该表。 |
| Python EDA Notebook | [`examples/notebooks/sales_eda.ipynb`](../../examples/notebooks/sales_eda.ipynb) | 使用随仓库提供的销售 CSV；需准备对应 Python 依赖并核对工作目录。 |
| Elyra 流水线 | [`examples/pipelines/sales_elyra.pipeline`](../../examples/pipelines/sales_elyra.pipeline) | 串接上述 Notebook；需目标环境提供 Elyra 运行时。 |
| 平台工作流定义 | [`examples/pipelines/sales_model.workflow.json`](../../examples/pipelines/sales_model.workflow.json) | `sample.load` 使用本地 `csv_path`。该路径方式仅允许在明确启用本地路径的开发/验收运行器中使用；项目工作流 API 拒绝它，应在工作台改用 `rows` 或当前项目内的 `dataset_id`。 |
| 示例算法包 | [`examples/algorithms/`](../../examples/algorithms/manifest.yaml) | 包含 manifest、Python 包源码和构建元数据；发布需管理员按[算法包说明](../admin/algorithm-packages.md)构建 wheel。仓库未保证该 wheel 已构建。 |

想在工作台中得到确定结果，请按[用户手册中的内嵌销售数据示例](README.md#10-可复现工作流示例)输入四行固定数据，预期 east=250、west=200。十行 CSV 全量按地区求和则为 east=475、north=480、south=295、west=520；示例流程先筛选 `amount >= 100`，预期 east=400、north=480、south=220、west=460。后者已由本轮 `scripts/acceptance-smoke.sh` 本地运行验证；它不代表 Elyra 或生产企业环境已通过验收。实际证据见[验收报告](../acceptance-report.md)。
