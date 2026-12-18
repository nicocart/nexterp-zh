# 中文部署、升级与备份恢复指南

本文档面向通过 Docker Compose 一键部署 **ERPNext V16 + ERPNext-ZH** 的用户。所有企业业务数据、物料、BOM、打印模板与权限配置均持久化保存在 Docker 数据卷（MariaDB 与 `sites` 卷）中，无需额外维护代码仓库。

---

## 一、环境准备

- Linux 服务器（推荐 4 核 8G 内存及以上，系统盘/数据盘预留 40GB+）
- 已安装 Docker Engine & Docker Compose v2

---

## 二、一键部署步骤

1. 进入部署目录并准备环境变量：

```bash
cd docker
cp .env.example .env
```

2. 编辑 `.env`，至少修改以下安全配置：

- `DB_PASSWORD`：数据库 root 密码（请使用强密码）
- `ADMIN_PASSWORD`：ERPNext 初始管理员（Administrator）密码
- `SITE_NAME`：站点名称（默认 `frontend`，若绑定域名可改为 `erp.example.com`）

3. 启动整套服务：

```bash
docker compose up -d
```

首次启动时，`configurator` 与 `create-site` 容器会自动初始化站点并安装 `erpnext` 与 `erpnext_zh`，通常需要 1~3 分钟。查看初始化日志：

```bash
docker compose logs -f create-site
```

看到站点初始化完成后，浏览器访问 `http://服务器IP:8080`（或配置反向代理后的域名）即可进入已默认配置为 **简体中文 / Asia/Shanghai / CNY** 的 ERPNext V16。

---

## 三、镜像升级流程（保留所有业务数据）

升级镜像时，**数据库与 `sites` 数据卷不会丢失**。只需执行：

```bash
cd docker
docker compose pull
docker compose up -d
```

升级容器后，**务必执行一次迁移、重新编译 `.mo` 翻译目录并清理缓存**，以确保新版中文词库立即生效：

```bash
docker compose exec backend bench --site all migrate
docker compose exec backend bench --site all compile-po-to-mo --force
docker compose exec backend bench --site all clear-cache
docker compose restart backend queue-short queue-long scheduler
```

---

## 四、数据备份与恢复

建议通过服务器 `crontab` 定期执行数据库与附件备份，并将备份文件同步至异地存储或 NAS。

### 手动备份

```bash
docker compose exec backend bench --site all backup --with-files
```

备份文件生成在容器内 `/home/frappe/frappe-bench/sites/<site_name>/private/backups/`（对应 `sites` 卷）。可配合 `docker cp` 导出到宿主机安全目录。

### 恢复备份

```bash
docker compose exec backend bench --site <site_name> restore <sql.gz路径> \
  --with-public-files <public_files.tar路径> \
  --with-private-files <private_files.tar路径>
docker compose exec backend bench --site <site_name> migrate
```

---

## 五、常见问题排查

1. **升级后部分界面仍为旧翻译**：检查是否已运行 `bench --site all compile-po-to-mo --force` 与 `bench --site all clear-cache`，并强制刷新浏览器缓存。
2. **国内服务器拉取 `ghcr.io` 较慢**：可在宿主机配置 Docker 镜像加速或从对应国内镜像仓库同步后替换 `.env` 中的 `CUSTOM_IMAGE`。
3. **PDF 中文显示异常**：本仓库提供的自定义镜像已在基础层安装 `fonts-noto-cjk` 与 `fonts-wqy-zenhei`，自定义打印格式时请勿使用仅限 Windows 的专有字体名称而不加回退字体栈。
