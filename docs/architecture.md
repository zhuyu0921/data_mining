# 数据挖掘平台架构说明

本文档说明平台的整体拓扑架构、认证与数据流，以及各核心组件的职责与安全边界。

---

## 1. 系统整体架构图

```mermaid
flowchart TB
    User["浏览器用户 (6~20 并发)"] --> Hub["JupyterHub + NativeAuthenticator<br/>(统一入口 :8000 / 账号审批 / 反向代理)"]

    subgraph DockerCompose["内部单机 Docker Compose 私有网络 (dm-platform)"]
        Hub -->|"DockerSpawner<br/>(非特权隔离容器)"| Lab["单用户 JupyterLab 4 + Elyra 4<br/>+ 平台自定义扩展"]
        Hub -->|"/services/dm-platform-api/<br/>OAuth 代理转发"| API["Platform API (FastAPI)<br/>项目ACL / 连接加密 / SQL / 工作流 / 算法包"]

        Lab -->|"同源 Cookie (Hub OAuth)"| Hub
        Lab -->|"PySpark Kernel 请求"| EG["Jupyter Enterprise Gateway<br/>(YARN Kernel 网关)"]

        API --> PG[("PostgreSQL 16<br/>用户 / 项目 / 连接 / 工作流 / 任务 / 算法包元数据")]
        API --> Store[("Local Storage Volume<br/>(/var/lib/dm-platform)<br/>数据集 / 算法包 / 运行产物<br/>(可选 S3 适配)")]

        AirflowWeb["Airflow Webserver<br/>(仅内网)"] --> PG
        AirflowSched["Airflow Scheduler"] --> PG
        AirflowSched -->|"内部认证 API 触发<br/>POST /workflows/{id}/runs"| API
    end

    subgraph Enterprise["企业现有外部系统 (按环境配置接入)"]
        YARN["Spark on YARN 集群"]
        HDFS["Hadoop / HDFS"]
        DBs["GaussDB(DWS) / Oracle / MySQL"]
        HTTPAPI["企业内部 HTTP API"]
    end

    EG -->|"YARN Cluster 模式"| YARN
    API -->|"spark-submit --master yarn"| YARN
    API -->|"有界只读 SQL 预览"| DBs
    API -->|"前缀授权元数据描述"| HDFS
    API -->|"有界 HTTP 连接器"| HTTPAPI
```

---

## 2. 浏览器 OAuth 认证与回跳流程

平台 API **不直接暴露宿主机端口**，也不信任客户端传入的 `X-Forwarded-User` 等请求头，所有浏览器请求均通过 JupyterHub OAuth 完成认证：

```mermaid
sequenceDiagram
    participant B as 浏览器 (JupyterLab /user/alice/lab)
    participant H as JupyterHub (:8000)
    participant A as Platform API (内网 :8000)

    B->>H: 请求 /services/dm-platform-api/api/projects (无 Cookie)
    H->>A: 转发请求
    A-->>B: 401 Unauthorized
    B->>H: 跳转 /services/dm-platform-api/oauth_login?next=/services/dm-platform-api/oauth_return?path=/user/alice/lab
    H->>A: 校验 next，写 HttpOnly state Cookie
    A-->>B: 307 重定向至 /hub/api/oauth2/authorize
    B->>H: 授权通过，携带 code + state 回调 /oauth_callback
    H->>A: 转发 /oauth_callback
    A->>H: 服务端内网用 code 换取 token 并校验 scope
    A-->>B: 设置 HttpOnly Cookie (dm-platform-oauth)，307 至 /oauth_return
    B->>A: /oauth_return 校验安全 /user/... 路径
    A-->>B: 307 回到 /user/alice/lab，后续同源 API 请求自动携带 Cookie
```

---

## 3. 核心组件与职责说明

| 组件 | 镜像 / 实现 | 核心作用 | 网络与安全边界 |
| :--- | :--- | :--- | :--- |
| **JupyterHub + NativeAuthenticator** | `docker/hub.Dockerfile` (`jupyterhub:5.5.5`) | 统一浏览器入口；负责账号密码注册、管理员审批、OAuth 2.0 认证服务与单用户容器生命周期管理 | 唯一对外暴露 `8000` 端口；密码与 Cookie 密钥仅存放在 `hub_data` 持久卷 |
| **单用户容器 (JupyterLab 4 + Elyra 4)** | `docker/user.Dockerfile` (`dm-platform-user:latest`) | 为每位用户提供独立的 Python Notebook、SQL 工作台、共享项目浏览、算子画布、算法包管理及 Elyra 本地通用流水线 | 非特权用户（UID 1000），禁止挂载宿主机 `docker.sock`，配置 CPU/内存配额，不注入平台服务密钥 |
| **Platform API (FastAPI)** | `docker/api.Dockerfile` (`backend/`) | 平台控制面与数据面协调中心：项目权限（`owner`/`edit`/`view`）、连接凭证加密/脱敏、有界只读 SQL 执行、流式数据集上传、类型化工作流校验与本地执行器、作业/调度接口、算法包注册中心 | 仅监听 Compose 私有网络，通过 Hub `/services/dm-platform-api/` 访问；写操作校验同源 `Origin` |
| **PostgreSQL 16** | `postgres:16-alpine` | 持久化存储用户映射、项目及成员 ACL、加密连接配置、数据集索引、工作流定义与运行记录、定时调度、作业状态、算法包元数据以及 Airflow 元数据库 | 仅内网可达，数据持久化在 `postgres_data` 卷 |
| **本地存储服务 (StorageService)** | `platform_data` 卷 (`/var/lib/dm-platform`) | 存储用户上传数据集、管理员发布的算法包 `.whl`/清单、工作流节点运行产物；采用统一存储接口，可按需切换外部 S3 兼容存储 | 路径由平台生成 UUID Key，严格防止路径穿越；默认不部署额外 MinIO 容器 |
| **Jupyter Enterprise Gateway** | `elyra/enterprise-gateway:3.2.3` | 接收 JupyterLab 的交互式 PySpark 内核请求，按 `kernel-py-spark-yarn.json` 在现有 Hadoop/YARN 集群上拉起远程 Kernel | 仅内网可达；Hadoop/YARN 配置通过环境变量/只读挂载注入，镜像不含集群凭证 |
| **Apache Airflow** | `airflow/Dockerfile` (`airflow:2.10.4`) | 定时调度平台自研工作流（`airflow/dags/platform_workflow.py`），记录运行历史、重试与状态；**不使用** Elyra 原生 Airflow 运行时 | 仅内网可达，禁用示例 DAG 与默认密钥，通过认证内部 API 触发 Platform API 执行器 |
| **企业外部系统** | GaussDB(DWS) / Oracle / MySQL / HDFS / HTTP API / Spark on YARN | 提供企业级海量数据存储与分布式计算能力（1–100 GB 及以上分析任务下推到数据库或 Spark/YARN） | 凭证由管理员统一配置并加密存储，普通用户不可见明文密码 |

---

## 4. 关键架构约束与设计决策

1. **为什么同时存在 Elyra 与平台自研算子画布？**
   - Elyra 4 擅长 **通用 Notebook / Python 脚本流水线** 的本地编排，但其本地运行时不支持自定义算子组件，且原生 Airflow 运行时与单机 Docker Compose 离线部署冲突。
   - 因此，管理员发布的类型化算法包算子通过 **平台自研的 Operator Canvas + Workflow Runner** 进行 DAG 校验、端口类型检查与执行，并由 Airflow 统一调度。
2. **共享项目双重权限控制**
   - API 层强制校验 `owner` / `edit` / `view` 权限；
   - 文件系统层由 `DockerSpawner` 将 `view` 成员的项目目录以只读（`ro`）挂载，`owner`/`edit` 以读写（`rw`）挂载。
3. **离线可部署与零默认密钥**
   - 所有服务镜像版本锁定，支持导出为单个离线 tar 包并在断网内网加载；
   - `POSTGRES_PASSWORD`、`SECRET_KEY`、`JUPYTERHUB_CRYPT_KEY`、`JUPYTERHUB_SERVICE_TOKEN`、`HUB_ADMIN_USERS`、`HUB_PUBLIC_URL`、`AIRFLOW_FERNET_KEY`、`AIRFLOW_WEBSERVER_SECRET_KEY` 全部在 Compose 层强校验，缺失即快速失败。
