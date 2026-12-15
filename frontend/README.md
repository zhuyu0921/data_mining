# 独立工作台前端

这是数据挖掘平台的 React + TypeScript 工作台。生产构建输出到 `dist/`，由 FastAPI API 服务从 `/services/dm-platform-api/workbench/` 提供；API 和前端使用同源 Hub OAuth 会话。本项目不运行独立生产 Node 服务，也不在浏览器存储 OAuth token 或密码。

## 本地开发

要求 Node.js 与 npm，版本以构建环境为准。安装锁定依赖并运行开发服务器：

```bash
npm ci
npm run dev
```

API 需要按仓库开发配置单独启动。Vite 开发服务器的 API 代理和认证应由本地环境配置；Hub OAuth cookie 需要在合适的同源/代理环境下验证。

## 检查与生产构建

```bash
npm test -- --run
npm run typecheck
npm run build
```

Docker API 镜像采用 Node 多阶段构建，执行 `npm ci`、`npm run build` 后将 `dist/` 复制到 Python API 镜像。构建完成的镜像在运行时不依赖 Node.js、CDN 或外部字体资源。要部署前端变更，重建并重启 API 服务：

```bash
docker compose up -d --build api
```

## 部署限制

- OAuth 与权限仍由现有 JupyterHub 和 API 服务负责；本 SPA 不提供独立登录体系。
- 离线目标环境不需 npm，但制作离线镜像包的构建机需要 Docker 构建所需的 Node 基础镜像和 npm 依赖可用。
- Docker 镜像构建、浏览器登录和真实 OAuth 流程需要在有可用 Docker daemon 与 Hub 环境时验证。
