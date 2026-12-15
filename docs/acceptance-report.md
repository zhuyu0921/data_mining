# 测试范围与结果

开发阶段的自动回归包含后端 209 项、独立工作台 53 项、JupyterLab 扩展 20 项，共 282 项；还包括 Ruff、两套前端类型检查和构建、合成销售工作流及示例算法包。

```sh
sh scripts/acceptance-smoke.sh
```

本地开发环境曾验证真实 Hub OAuth、PostgreSQL、按需 Notebook、Airflow 定时执行和离线核心服务启动。原始账号、cookie、数据库、运行日志、截图和镜像归档不属于公开源码，不随仓库上传。公开版本的可复现依据是源码、锁文件和测试命令；部署方应在自己的环境按[验收手册](acceptance-manual.md)重新执行。

单元测试中的认证、外部服务和部分部署命令使用 fixture/mock，不能替代真实部署检查。离线验证中的同 daemon 镜像层缓存不等于全新目标机验收。企业数据库、S3、HDFS/YARN、完整冷机离线业务链路、备份恢复、业务容量和站点 HTTPS 需要各自目标环境验证。

调度与离线打包相关修复见[修复说明](acceptance-remediation.md)，操作步骤见[使用手册](user-guide/README.md)和[部署手册](deployment-guide.md)。
