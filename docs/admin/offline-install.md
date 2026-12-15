# 离线安装速查

## 当前脚本状态

已修复应用镜像和初始化 SQL 漏打包问题。构建脚本自动导出全部 Compose 镜像及配置指定的 Notebook 镜像，并携带稳定引用的 `compose.override.yaml`、`docker/postgres-init.sql` 和 Gateway kernel spec。构建与安装主机均需 Docker Compose v2、Python 3（建议 3.12+）；实测与边界见[修复复验报告](../acceptance-remediation.md)。

摘要固定的源镜像会额外导出稳定本地标签，避免镜像导入后无法按原摘要解析。包内 `images/source-images.txt` 与 `images/images.txt` 分别列出源引用及离线引用，安装目录必须保留生成的镜像 override。

## 离线包流程

在联网构建机准备发布源码和 `.env`，运行：

```sh
sh scripts/build-offline-bundle.sh
```

默认生成 `dist/data-mining-platform-offline.tar`，不包含构建机 `.env`。传输前记录 SHA-256 和发布版本。目标机通过随包安装脚本加载镜像并复制配置：

```sh
sh scripts/install-offline-bundle.sh \
  --bundle /media/data-mining-platform-offline.tar --target-dir /opt/dm-platform
cd /opt/dm-platform
cp .env.example .env
```

把归档复制到断网主机后，先导入全部镜像，再在一个专用 Compose 项目目录中放置配置文件。确认 `docker/postgres-init.sql` 和 kernel spec 文件存在，准备目标机自己的 `.env` 和 `PLATFORM_DATA_HOST_PATH`，然后：

```sh
chmod 600 .env
docker compose config --quiet
docker compose up -d --no-build --pull never postgres api hub enterprise-gateway
```

保留包内 `compose.override.yaml`，避免安装目录变更导致镜像引用变化。`--pull never` 确保缺镜像直接失败。安装脚本 `--start` 同样禁止构建或拉取，但仅适合已经初始化的安装目录。升级恢复使用固定 Compose 项目名，以保持卷身份一致。

目标机按[部署手册](../deployment-guide.md)配置必填密钥和目录权限，手工初始化 Airflow 数据库及 Basic Auth 用户后，再以 `--no-build --pull never` 启动 Airflow 服务。安装会拒绝缺文件或路径不安全的归档，不覆盖 `.env`，其他同名配置可能更新，升级前应备份。它不提供发布签名、密钥生成或企业集群配置。不要使用 `docker compose down -v` 更新或排障。
