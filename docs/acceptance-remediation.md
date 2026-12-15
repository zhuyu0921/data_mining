# 调度与离线部署修复说明

- Cron 验证数值范围、步长、列表和升序区间，拒绝 `99 99 * * *` 等非法输入。
- 每条调度使用完整 schedule UUID 生成独立 DAG ID；0007 迁移旧记录，DAG 加载兼容旧 schedules 文件。
- 新 DAG 默认不暂停，不覆盖已有 DAG 的人工暂停状态。
- readiness 从私有 Hub API 探测依赖，避免公网 origin 重定向在容器内误判。
- 离线包包含全部服务及 Notebook 镜像、稳定镜像 override、初始化 SQL 和 Gateway 配置。
- 摘要固定的镜像添加稳定离线标签，避免 `docker save/load` 后缺少可解析引用。
- 安装前检查归档路径和必需文件；离线启动使用 `--no-build --pull never`，不复制构建机 `.env`。

回归用例见 [Cron 和独立调度](../backend/tests/test_schedule_regressions.py)、[DAG 注册](../backend/tests/test_schedule_dag.py)、[离线脚本](../backend/tests/test_offline_bundle.py)与[健康检查](../backend/tests/test_health.py)。完整运行步骤和验收边界见[验收手册](acceptance-manual.md)。
