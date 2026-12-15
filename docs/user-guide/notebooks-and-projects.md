# Notebook、Elyra 与共享项目

平台的默认入口是[独立数据工作台](README.md)。本文仅介绍按需打开的 JupyterLab/Notebook 环境；项目数据上传、SQL、工作流及调度的主操作流程见[用户手册](README.md)。

## 个人 Notebook 工作区

登录工作台后，选择左下方的“打开 Notebook”会经 JupyterHub 按需启动或打开个人 JupyterLab 服务器。每个用户有独立的个人工作目录 `/home/jovyan/work`，后端由用户持久卷提供。服务器镜像、可用内核、计算资源及额外依赖由部署管理员管理。

工作台页面不会仅因打开而启动 Notebook 容器。若目标部署没有构建或启用单用户镜像，Notebook 入口可能不可用；这不改变独立工作台提供的功能。

## 共享项目挂载

用户获得项目访问权后，Hub 在该用户 Notebook 服务器启动时查询项目授权并挂载共享目录：

- `owner` 和 `edit`：读写挂载。
- `view`：只读挂载。

挂载位于 `/home/jovyan/projects/<project_id>`。访问范围由平台项目 ACL 控制。由于 Docker 文件挂载在服务器启动时建立，成员角色变更后，Notebook 内文件系统的读写模式可能要等该用户停止并重新启动服务器才刷新。独立工作台 API 请求仍按当前服务端权限检查。

## Elyra 流水线和企业内核

部署可以提供 Elyra 通用 Notebook/Python 脚本流水线以及 Jupyter Enterprise Gateway 的 PySpark/YARN 内核。它们是 Notebook 环境能力，是否可用取决于部署镜像、服务和集群配置。当前可视化工作流则由独立工作台及平台 API 提供，两种流程不是同一运行时。

仓库提供 [`examples/data/sales.csv`](../../examples/data/sales.csv)。Notebook 和 Elyra 示例仍需准备相应运行时、Python 依赖并核对工作目录；文件存在不等于目标 Notebook/YARN 环境已完成验收。可直接在工作台使用的内嵌算子例子及预期输出，见[用户手册的工作流示例](README.md#10-可复现工作流示例)。

企业 YARN/HDFS、外部数据库和离线部署仍需按[部署手册](../deployment-guide.md)在目标环境验证。
