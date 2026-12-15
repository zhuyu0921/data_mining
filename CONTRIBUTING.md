# Contributing

提交问题时请说明复现步骤、预期、实际行为和已脱敏的版本信息；使用仓库合成示例，避免上传真实客户数据。

准备 Python 3.12+、uv 和 Node.js 22，在仓库根目录执行：

```sh
sh scripts/acceptance-smoke.sh
git diff --check
```

修改部署脚本时，补充相应的回归用例；涉及真实 Docker、Airflow、Notebook 或企业集群时，明确记录实际执行范围，不能把 mock 测试当作真实部署验收。

请保留依赖锁文件。不要提交本机环境文件、私钥、运行数据库、日志、截图、镜像归档和依赖缓存。安全问题请按 [SECURITY.md](SECURITY.md) 私密报告。
