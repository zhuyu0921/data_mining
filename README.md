# Data Mining Platform

一个提供独立可视化工作台和按需 Notebook 的数据挖掘平台。基于 React、FastAPI、PostgreSQL、JupyterHub/JupyterLab、Elyra、Airflow 与 Enterprise Gateway 构建。

## 当前功能

- 项目及 owner/edit/view 成员权限管理。
- CSV/TSV 上传、样本预览、质量摘要与原文件下载。
- 只读 SQL 查询、分页、简单图表、CSV 导出与 SQL 文件保存。
- 算子画布、参数校验、工作流保存和运行历史。
- 独立 Cron 调度、Airflow 集成及算法包发布。
- 按需 Notebook、容器部署和离线镜像打包。

当前内置算子是数据加载、过滤和分组聚合。企业数据库、HDFS/YARN、对象存储和容量需要在目标环境分别配置与验收；本项目不提供已经生产认证的容量或安全承诺。

## 文档

- [部署与运维手册](docs/deployment-guide.md)
- [使用手册](docs/user-guide/README.md)
- [验收手册](docs/acceptance-manual.md)
- [测试范围和结果](docs/acceptance-report.md)
- [修复说明](docs/acceptance-remediation.md)
- [架构](docs/architecture.md)
- [账号管理](docs/admin/accounts.md)、[连接器](docs/admin/connectors.md)、[算法包](docs/admin/algorithm-packages.md)
- [离线安装](docs/admin/offline-install.md)、[合成示例](docs/user-guide/examples.md)
- [安全说明](SECURITY.md)、[贡献指南](CONTRIBUTING.md)

## 首次部署

准备 Docker Engine、Compose v2，以及 Docker 主机可访问的持久化目录。在线构建还需能访问基础镜像和依赖源。

```sh
cp .env.example .env
chmod 600 .env
# 编辑 .env，替换所有密钥占位符和持久化目录
docker compose config --quiet
docker build -f docker/user.Dockerfile -t dm-platform-user:latest .
docker compose build api hub airflow-webserver airflow-scheduler
docker compose up -d --no-build postgres api hub enterprise-gateway
```

工作台入口为 `${HUB_PUBLIC_URL}/services/dm-platform-api/workbench/`。按[部署手册](docs/deployment-guide.md)注册并批准账号、初始化 Airflow 数据库及 API 用户后，再启动 Airflow 服务。仓库没有默认生产密码，也不包含任何可直接登录的部署账号。

## 本地回归

准备 Python 3.12+、uv 和 Node.js 22，并执行：

```sh
sh scripts/acceptance-smoke.sh
```

脚本安装锁定的前端依赖，运行后端测试、两套前端测试、类型检查、构建及合成示例。本地回归不需要启动 Docker。涉及企业集群的检查需要独立环境，未执行时明确标为 SKIPPED。

## 开源版本与配置

公开仓库只包含源码、依赖锁文件、模板和合成示例。本机环境文件、认证状态、数据库、运行日志、验收截图、镜像归档及内部开发记录均不随仓库发布。原有私有 Git 历史不属于公开版本。

## License

沿用项目现有的 BSD-3-Clause 声明，见 [LICENSE](LICENSE)。第三方依赖按各自许可证分发。
