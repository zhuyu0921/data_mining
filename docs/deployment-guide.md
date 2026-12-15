# 数据挖掘平台部署与运维手册

本文按仓库当前的 `compose.yaml`、Dockerfile 和服务配置说明部署。Compose 会启动 Platform API、JupyterHub、Airflow Webserver/Scheduler、Enterprise Gateway 和 PostgreSQL。它不会自动创建 Airflow Basic Auth 用户，也不会预装 Hadoop/YARN 配置。首次部署前应按相应步骤完成数据库初始化和管理员账号配置。

## 1. 部署模型与已知边界

- 浏览器入口只有 JupyterHub 的 `8000` 端口。Platform API 不直接发布宿主机端口；工作台静态文件通过 API 镜像提供，并由 Hub 代理到 `/services/dm-platform-api/workbench/`。API Dockerfile 在 Node 22 Alpine 构建阶段执行 `npm ci` 和 `npm run build`，之后把 `frontend/dist` 放入 Python API 镜像。运行时不需要 Node 服务，也不依赖外部 CDN。
- Hub 在用户首次访问 Notebook 时才用 DockerSpawner 启动单用户容器。每个用户的 `/home/jovyan/work` 使用 Docker 命名卷 `dm-user-{username}`；项目挂载由 Hub 查询 API 后按成员权限以只读或读写方式映射。Hub 有权访问 Docker socket，务必限制服务器和 Hub 管理员权限。
- 默认使用 Compose 管理的 `postgres_data` 和 `hub_data` 卷，以及宿主机目录 `PLATFORM_DATA_HOST_PATH`。Airflow 元数据库与平台业务数据在同一个 PostgreSQL 服务内，但分别位于 `airflow` 和 `${POSTGRES_DB}` 数据库。
- `enterprise-gateway` 默认只挂载仓库内的 kernel spec，没有 Hadoop/YARN 配置、凭证或企业网络接入。Compose 也未绑定宿主机 Hadoop 配置目录，因此 Spark/YARN 只能在运维人员另行接入配置后使用。
- Compose 声明了命名卷 `platform_data`，但 API/Airflow 使用宿主机目录绑定挂载，Notebook 项目与算法包也由 DockerSpawner 使用同一个宿主机目录。不要把 `platform_data` 命名卷误认为默认项目存储位置。
- 代码没有给出经过压测的容量承诺。Hub 配置每个 Notebook 容器限额为 4 GiB 内存、2 CPU；请把此数值作为单容器上限，不是整机推荐容量或并发保证。实际主机资源按并发 Notebook 数量、数据量、Airflow 任务及 PostgreSQL 工作负载压测决定，并为 Docker 镜像、数据库、上传文件和用户卷预留增长空间。

## 2. 前置条件

Compose 文件使用 PostgreSQL 16 Alpine（摘要固定）、JupyterHub 5.5.5、Apache Airflow 2.10.4 Python 3.12、Enterprise Gateway 3.2.3，以及 API Python 3.12 和前端构建 Node 22。单用户镜像基于 JupyterHub SingleUser 5.5.5，带 JupyterLab、Elyra 和平台扩展。使用 Linux 主机部署较适合生产；macOS 可用于本机开发/验证，但 Docker Desktop 文件共享与资源分配需要另行确认。

需要 Docker Engine、Docker Compose v2、Git（用于获取源码）及可用的容器存储空间。仓库没有规定或实测 Docker Engine 的最低版本，也没有提供有依据的整机 CPU/内存建议；生产上线前需在目标硬件上按实际负载验证。在线构建机还需能访问 Dockerfile 中的基础镜像仓库、Node 包源和 Python 包源；离线服务器不需要 Node 或公网，但必须预先导入完整离线镜像。

macOS 若提示无法连接 Docker daemon，先启动 Docker Desktop，再等待 `docker info` 返回服务端版本；只有安装 CLI 并不代表引擎已经启动：

```sh
open -a Docker
docker info --format '{{.ServerVersion}}'
docker compose version
```

Linux 使用系统服务管理器启动已安装的 Docker，再执行同样的引擎检查。已有其他项目的主机应使用独立 Compose 项目名、网络、端口和存储目录，避免影响现有服务。

## 3. 准备目录和配置

在部署主机上从可信来源取得仓库源码。以下用 `/opt/data-mining` 举例；请替换为实际源码目录。`PLATFORM_DATA_HOST_PATH` 则是主机上长期保留平台文件的独立绝对路径，两者不需要相同。

```sh
cd /opt/data-mining
cp .env.example .env
chmod 600 .env
sudo install -d -m 0750 /srv/dm-platform
```

编辑 `.env`，至少为模板中的必填变量设置真实值。不要把密钥贴到工单、终端录屏或版本库中。可用以下命令分别生成随机值，然后将输出粘贴到本机 `.env`：

```sh
python3 -c 'import secrets; print(secrets.token_hex(32))'  # 通用 64 位十六进制文本
python3 -c 'import base64, secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())'  # Airflow Fernet key
```

必填值如下：

| 变量 | 设置要求 |
| --- | --- |
| `POSTGRES_PASSWORD` | 非空强密码。Compose 以它初始化 PostgreSQL，并由 API 与 Airflow 使用。密码会进入 Compose 环境配置；限制 `.env` 和 Docker 管理权限。 |
| `SECRET_KEY` | 至少 32 字符，用于平台 API 加密保存的数据源凭证。生成后应纳入受控密钥备份。 |
| `PLATFORM_DATA_HOST_PATH` | Docker 守护进程所在主机可见的绝对路径，例如 `/srv/dm-platform`。该目录由 API、Airflow 和 Notebook 容器共享；Airflow 挂载为只读。 |
| `JUPYTERHUB_CRYPT_KEY` | Compose 要求提供的 Hub 加密密钥，建议 64 位十六进制文本并受控备份。Hub cookie secret 另由 `hub_data` 中的独立文件持久化，不应将两者混同。 |
| `JUPYTERHUB_SERVICE_TOKEN` | 非空随机服务令牌，供 API、Hub 与 Airflow 内部认证。不要复用其他密钥。 |
| `HUB_ADMIN_USERS` | 至少一个逗号分隔的用户名，如 `admin`。这些用户名注册时自动获批；其余新用户需管理员批准。用户名本身不在此处创建。 |
| `HUB_PUBLIC_URL` | 浏览器访问 Hub 的外部 origin，必须与实际协议、域名、端口一致，例如 `https://dm.example.internal`。不要加路径尾缀。TLS 应在入口反向代理处配置，代理转发到 Hub 的 `8000` 端口。 |
| `AIRFLOW_FERNET_KEY` | 使用上面 Fernet 命令生成。密钥丢失可能导致 Airflow 加密字段无法读取。 |
| `AIRFLOW_WEBSERVER_SECRET_KEY` | 独立的随机密钥，不能与 `SECRET_KEY` 或 Hub token 共用。 |
| `AIRFLOW_API_USER` / `AIRFLOW_API_PASSWORD` | API 调用 Airflow REST API 的 Basic Auth 凭据。当前 Compose 没有自动创建该用户；见第 5 节。 |

可选变量 `POSTGRES_USER`、`POSTGRES_DB` 默认分别为 `dm`、`dm`。如果修改 `POSTGRES_USER`，须一并确保 Airflow URI 使用相同用户；Compose 已自动引用该值。可选 `DOCKER_NOTEBOOK_IMAGE` 默认为 `dm-platform-user:latest`。`S3_*` 变量只应在已配置兼容对象存储时成组设置；仅设置部分变量会使 readiness 检查失败。Compose 当前没有把可选 S3 变量映射进 API 服务环境，因此不要把它们视为已启用的 Compose 功能。

启动前确认 `.env` 权限、目标目录由 Docker 主机可访问，并检查展开后的配置（输出中可能包含环境秘密，不要公开保存或粘贴）：

```sh
docker compose config --quiet
```

## 4. 在线构建和首次启动

以下命令在仓库根目录执行。构建所有镜像需要联网获取构建依赖和基础镜像。API 构建会自动打包工作台静态资源；Notebook 镜像必须单独构建，因为 Compose 只在 Hub 配置中引用该镜像，不负责构建它。

```sh
docker build -f docker/user.Dockerfile -t dm-platform-user:latest .
docker compose build api hub airflow-webserver airflow-scheduler
docker compose up -d --no-build postgres api hub enterprise-gateway
```

首次启动时 API 容器的命令会执行 `alembic upgrade head` 后再运行 API。PostgreSQL entrypoint 只在空数据目录首次初始化时运行 `docker/postgres-init.sql`，创建 `airflow` 数据库。不要因“没有该 SQL 文件执行日志”就对既有数据库重建卷。

检查 Compose 健康状态和就绪端点：

```sh
docker compose ps
curl -fsS http://127.0.0.1:8000/services/dm-platform-api/health/live
curl -i http://127.0.0.1:8000/services/dm-platform-api/health/ready
```

`live` 只表示 API 进程响应；Compose 的 API 健康检查也使用该端点，并不代表依赖全部就绪。`ready` 才逐项检查本地存储、已配置数据库、Hub 和已配置的对象存储；HTTP 503 表示查看响应中的 `checks` 并修复依赖。Compose 的 `depends_on: service_healthy` 只等待声明的健康检查达到条件，并不保证 Airflow 元数据库已迁移、API Basic Auth 用户已创建或 Notebook 镜像可启动。

浏览器访问 `HUB_PUBLIC_URL`。检查 Hub 登录页可响应后，按第 5 节完成账户和 Airflow 初始化。之后可从 `${HUB_PUBLIC_URL}/services/dm-platform-api/workbench/` 进入工作台。可运行 `./scripts/smoke-jupyter.sh` 做基础路由冒烟检查；它不等同于生产验收、并发测试或 Airflow 用户初始化。

## 5. JupyterHub 管理员和 Airflow 初始化

### JupyterHub

1. 在 `HUB_ADMIN_USERS` 列出的用户名中选一个，访问 `${HUB_PUBLIC_URL}/hub/signup` 注册并设置密码。配置只是指定管理员名单，不会代替管理员创建密码账号。
2. 其他用户注册后处于待审批状态。管理员登录 Hub 后打开 `/hub/authorize` 或管理页中的 Authorization 功能并批准用户。
3. 新批准用户首次访问平台 API 时才会关联平台用户记录。Notebook 容器在用户主动访问/启动时创建；注册或批准不会自动启动 Notebook。

Hub 用户、SQLite 状态及 cookie secret 保存在命名卷 `hub_data`。保留原 `.env` 的 `JUPYTERHUB_CRYPT_KEY` 和该卷，以保持 Hub 持久状态。

### Airflow 元数据库和 API Basic Auth 用户

`postgres` 服务启动会在全新 PostgreSQL 数据卷中创建 `airflow` 数据库。Airflow Webserver 与 Scheduler 使用 LocalExecutor，但 Compose 命令没有声明 `airflow db migrate` 或 `airflow users create`，仓库也没有管理员用户创建脚本。因此部署人员需在 Airflow 服务镜像可用后执行初始化，并创建与 `.env` 中 `AIRFLOW_API_USER` / `AIRFLOW_API_PASSWORD` 完全一致的 Basic Auth 用户。

首次安装先初始化元数据库，再启动长期运行的 Airflow 服务。使用一次性容器可避免在 Webserver 因未初始化而退出时依赖 `exec`：

```sh
docker compose run --rm airflow-webserver airflow db migrate
docker compose run --rm airflow-webserver airflow db check
docker compose run --rm airflow-webserver airflow users create --help
```

将以下占位符替换为目标部署的真实配置；用户名和密码必须分别与 `.env` 中的 `AIRFLOW_API_USER`、`AIRFLOW_API_PASSWORD` 一致。邮箱、名、姓按站点策略填写。执行涉及密码的命令前，确认终端历史、进程列表和审计记录策略，避免复制到共享终端或工单。这里的 `Admin` 用于首次初始化；生产可另行配置具有所需 DAG/API 权限的服务角色。

```sh
docker compose run --rm airflow-webserver airflow users create \
  --username '<AIRFLOW_API_USER>' --password '<AIRFLOW_API_PASSWORD>' \
  --firstname Platform --lastname Service --role Admin \
  --email '<运维邮箱>'
docker compose up -d --no-build airflow-webserver airflow-scheduler
docker compose exec airflow-webserver airflow db check
docker compose ps
```

迁移前应备份生产数据库；重复安装时先查询已有用户，不要重复创建。本轮已启动 Docker，并在独立验收项目中实际执行数据库迁移、创建 API 用户及运行两条定时 DAG，证据见[修复复验报告](acceptance-remediation.md)。不要把初始化完成与 Webserver 健康检查混为一谈。浏览器端 Airflow 端口未发布；默认仅 API 服务通过 Basic Auth 访问其 Compose 内部地址。

## 6. 文件权限与容器挂载

当前 API Dockerfile 未声明 `USER`，沿用基础镜像的 root 用户；Notebook 进程以 UID 1000（`jovyan`）运行。不能根据 API 可写就认定 Notebook 也可写。宿主机数据根目录必须允许 API 创建/写入项目文件与上传数据，并允许 UID 1000 的 Notebook 容器按成员权限访问相应项目目录。`PLATFORM_DATA_HOST_PATH` 是 Docker daemon 的主机路径，不能填写仅在当前 shell 或容器内存在的路径；远程 Docker daemon、SELinux 和 Docker Desktop 文件共享应额外核对路径映射与标签。

由于 Compose 默认直接 bind mount 宿主机目录，需由系统管理员按站点账户、组和访问策略配置目录属主、组、模式或 ACL。避免对整棵目录设置宽泛的 `0777`。Hub 在预启动钩子中挂载已授权项目：owner/edit 为 `rw`，view 为 `ro`；个人工作目录为 `dm-user-{username}` 命名卷。项目成员权限变更后，停止并重新启动对应用户的 Notebook server，让 DockerSpawner 重新建立挂载。

## 7. HTTPS、网络和运维安全

生产环境将 `HUB_PUBLIC_URL` 设置为 HTTPS origin，并在受控反向代理/负载均衡器终止 TLS，再将请求转发至 Hub `8000`。该仓库没有提供 TLS 反向代理配置、访问控制策略或证书自动续期。网络层只允许受信任客户端访问公开入口；不要把 PostgreSQL、Airflow Webserver、Hub 内部 API `8081` 或 API 容器端口直接暴露到公共网络。

`.env`、数据库备份、Hub 卷备份及算法包/数据文件都可能含有敏感信息，应使用访问控制、加密备份和受控保留策略。Docker socket 挂载给 Hub 使 Hub 容器具备启动/管理容器的高权限；仅授权可信管理员管理 Hub 和 Docker 主机。轮换密码/token 前需同步更新相关服务环境并协调重启；更换 Fernet key、Hub 加密密钥或平台 `SECRET_KEY` 前先评估历史密文和会话影响。

## 8. 离线安装

联网构建机与离线目标机需要 Docker Compose v2、Python 3（建议 3.12+）。在联网构建机准备 `.env`，从发布源码运行：

```sh
sh scripts/build-offline-bundle.sh
```

脚本构建 API、Hub、两个 Airflow 服务与 Notebook，自动取得全部 Compose 运行时镜像并导出。归档包含 `images/images.tar`、`images/images.txt`、原 Compose、仅含镜像引用和 Notebook 镜像配置的 `compose.override.yaml`、`docker/postgres-init.sql`、Gateway kernel spec、脚本、示例及文档。构建机 `.env` 和展开后的秘密配置不会打包。

对 PostgreSQL 这类以摘要固定的源镜像，构建脚本会添加稳定的 `dm-offline/runtime:*` 本地标签，并在包内 override 中引用它。这样 `docker load` 后能按标签解析镜像，避免仅按摘要执行 `docker save` 时丢失 `RepoTags`。`images/source-images.txt` 保留源引用，`images/images.txt` 列出实际导出的引用；两者均不含凭证。

镜像 override 固定构建时引用，安装到不同目录或 Compose 项目名后仍使用同一组镜像，必须保留。默认输出 `dist/data-mining-platform-offline.tar`，可通过独立 `OUT_DIR` 改路径，同名归档会覆盖。中间目录由 `mktemp` 创建，只清理本次目录。传输前按站点流程记录 SHA-256、源码版本和镜像 ID；当前没有内置发布签名验证，归档应来自可信构建机。

目标机使用专用安装目录：

```sh
./scripts/install-offline-bundle.sh --bundle /media/data-mining-platform-offline.tar --target-dir /opt/dm-platform
cd /opt/dm-platform
```

安装脚本先检查归档路径和必需文件，拒绝路径越界、链接和不完整归档，再导入镜像、复制配置。它不创建生产密钥、不初始化 Airflow 用户、不配置 Hadoop。安装包不覆盖既有 `.env`，但其他同名文件可能更新，升级前备份。首次安装按第 3 节配置后先启动核心服务：

```sh
cp .env.example .env
chmod 600 .env
# 编辑 .env：填写所有必填项，使用目标主机上的 PLATFORM_DATA_HOST_PATH
docker compose config --quiet
docker compose up -d --no-build --pull never postgres api hub enterprise-gateway
```

随后按第 5 节迁移 Airflow 数据库、创建 API 用户，再以 `--no-build --pull never` 启动 Airflow 服务。安装脚本的 `--start` 同样禁止构建和拉取，适合已经初始化的目录。缺镜像时必须直接报错，不能回退到公网。不要在断网目标机运行构建脚本。真实构建/安装及网络隔离复测见[修复复验报告](acceptance-remediation.md)。

## 9. 备份、恢复、升级与回退

Compose 命名卷由 Docker 管理，bind mount 数据位于 `PLATFORM_DATA_HOST_PATH`。备份需在一致性窗口内分别保护以下对象，并先记录仓库/镜像版本和 `.env` 密钥的受控副本：

- PostgreSQL 的平台数据库 `${POSTGRES_DB}` 和 Airflow 元数据库 `airflow`。推荐在 PostgreSQL 可用时使用 `pg_dump` 对两个数据库分别做逻辑备份，并保护备份文件。也可停机后对 `postgres_data` 做一致性存储快照。以下示例把文件写在当前目录，仅在已设置 `POSTGRES_USER`/`POSTGRES_DB` 的 shell 会展开其默认值；密码通过容器环境变量使用，不要把密码直接写进命令参数：

  ```sh
  docker compose exec -T postgres pg_dump -U "${POSTGRES_USER:-dm}" -Fc "${POSTGRES_DB:-dm}" > platform.dump
  docker compose exec -T postgres pg_dump -U "${POSTGRES_USER:-dm}" -Fc airflow > airflow.dump
  ```

- `PLATFORM_DATA_HOST_PATH` 下项目、数据集、运行产物和算法包。使用文件系统支持的快照或保留权限/属主的归档工具；Airflow 以只读方式挂载该目录。
- `hub_data` 卷中的 Hub SQLite 数据库和 cookie secret。为避免 SQLite 活跃写入造成不一致，建议在停止 Hub 后备份该卷，完成后按原 Compose 项目恢复服务。每个用户的 `dm-user-{username}` Notebook 工作目录卷也需纳入备份策略；用户卷是 DockerSpawner 创建的独立命名卷，不会包含在 `PLATFORM_DATA_HOST_PATH` 备份内。
- `.env` 中的密钥与配置应单独加密保管。若数据库恢复至不同版本，不应随意复用新密钥或删掉旧卷。

恢复前先停止相关服务并确认目标卷/目录确为预定恢复目标。将 PostgreSQL dump 恢复到已创建的对应数据库；恢复文件树时保持 UID/GID、模式和 ACL；Hub 与用户卷按 Docker 卷备份工具的流程恢复。确认 API readiness、Hub 登录、项目读写及所需 Airflow DAG 状态后再开放入口。首次 PostgreSQL 初始化脚本只在空 `postgres_data` 卷运行，不能代替恢复步骤。

升级前先备份上面所有状态，记录当前源码提交和镜像标签。源码/镜像升级可能执行 Alembic 和 Airflow 数据库迁移；不要假定旧版容器可安全读取已迁移的新 schema。回退应恢复与旧源码相匹配的数据库、Hub 状态和文件数据备份，并重新部署原版本镜像。仅回退容器镜像而保留已升级数据库，可能不兼容。数据库卷/用户数据有价值时，绝不使用 `docker compose down -v` 作为常规重启或升级步骤；它会删除 Compose 管理的数据卷。

## 10. 常见故障

| 现象 | 检查与处理 |
| --- | --- |
| `docker compose config` 提示必填变量缺失 | 检查 `.env` 是否位于 Compose 项目根目录、必填项是否为空、`PLATFORM_DATA_HOST_PATH` 是否为绝对路径。不要公开 `docker compose config` 完整输出，因为其中可能有密钥。 |
| Hub 页面不可达或 `ERR_CONNECTION_REFUSED` | `docker compose ps` 查看服务；依次查看 `docker compose logs --tail=100 postgres api hub`。确认数据库 healthy、API live、Hub 端口未被占用。 |
| API 为 live 但 readiness 503 | 访问 Hub 代理下的 `/services/dm-platform-api/health/ready`，按 checks 检查绑定目录可写、数据库可达、Hub 内网地址可达；如果填写了不完整 S3 配置，也会检查失败。 |
| Hub OAuth 回调错误、Origin 校验失败或循环登录 | 校验 `HUB_PUBLIC_URL` 与浏览器实际 origin 完全一致；检查反向代理保留 Host/协议信息并转发至 Hub 8000；确认 API 与 Hub 使用相同服务 token，并重建受影响服务。 |
| Notebook 启动提示镜像找不到 | 确认已构建/加载与 Hub `DOCKER_NOTEBOOK_IMAGE` 完全同名的镜像，且 DockerSpawner 网络名与 Compose 网络一致。在线构建命令：`docker build -f docker/user.Dockerfile -t dm-platform-user:latest .`。 |
| Notebook 启动超时或项目目录不可写 | 查看 `docker compose logs hub` 与对应单用户容器日志；确认 Docker daemon 可见 bind mount 源目录、UID 1000/应用用户有权限，并确认所用镜像预装扩展完成。变更成员权限后重启用户 server。 |
| Airflow 日志显示认证失败或连接被拒绝 | 检查 `AIRFLOW_API_USER` / `AIRFLOW_API_PASSWORD` 是否与 Airflow 中实际创建的用户一致；检查 Airflow 元数据库迁移及服务日志。Compose healthy 不代表用户已创建。 |
| 计划任务 DAG 没出现 | 检查 Scheduler/Webserver 日志、Airflow DAG 导入错误、共享 `airflow/schedules.json` 路径和权限。动态 DAG 由 Scheduler 扫描；确认 API 写入 schedules 文件后等待扫描周期并检查导入错误。 |
| Spark/YARN kernel 无法连接集群 | 默认部署没有 Hadoop 配置挂载或集群凭证。为 Enterprise Gateway 单独配置受控的只读 Hadoop/YARN conf、网络和身份凭据后再排障；不要认为仅有 kernel spec 就代表集群可用。 |

更多账号流程见[账号管理](admin/accounts.md)，数据源连接器见[连接器管理](admin/connectors.md)，工作台使用说明见[用户手册](user-guide/README.md)。
