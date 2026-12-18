# ERPNext-ZH（ERPNext V16 中文增强版）

基于官方 **ERPNext V16 + Frappe Framework V16** 构建的开源、通用、持续维护的**简体中文增强项目**，面向国内中小型企业与制造业工厂。

> 本项目为独立开源社区增强项目，与 Frappe Technologies Pvt. Ltd. 无官方隶属关系。

---

## 为什么做 ERPNext-ZH？

通过直接分析官方 **Frappe V16 & ERPNext V16 (`version-16`)** 源码与语言包，我们发现：

1. **V16 翻译机制已全面切换为 GNU Gettext（`.pot` / `.po` / `.mo`）**：旧版基于 `.csv` 的汉化体系已不再是主流工作流。
2. **官方内置中文覆盖率仍有明显缺口**：
   - `frappe` V16：共 9,925 条词条，官方 `zh.po` 仅覆盖 **6,064 条（61.10%）**，缺口 **3,861 条**（大量集中在前端 `public`、`flow`、`core`、`desk`、`studio` 等模块）。
   - `erpnext` V16：共 12,724 条词条，官方 `zh.po` 覆盖 **10,679 条（83.93%）**，缺口 **2,045 条**（集中在库存 `stock`、财务 `accounts`、制造 `manufacturing` 等高频业务模块）。
   - 存在多处占位符不匹配与机翻错译（如将字段名 `"amended_from"` 错译为 `"modified_from"`、将 `Rate` 统一译为“费率”等）。
3. **官方 Docker 镜像默认缺少中文字体**：直接导出中文单据 PDF 容易出现方块乱码（`□□□`）。

### 当前汉化覆盖率（叠加 `erpnext_zh` 后）

| 应用（`version-16`） | 官方原版覆盖 | 叠加 `erpnext_zh` 后覆盖 | 占位符错误 |
|---|---:|---:|---:|
| `frappe`（9,925 条） | 61.10%（6,064） | **99.97%（9,922）** | **0** |
| `erpnext`（12,724 条） | 83.93%（10,679） | **99.98%（12,722）** | **0** |
| **合计（22,649 条）** | 73.92%（16,743） | **99.98%（22,644）** | **0** |

**ERPNext-ZH 的目标**：让国内企业能够通过一条 `docker compose up -d` 命令，部署一个**完整中文、PDF 中文正常、原生支持 MCP (`/api/v2/mcp`)、可长期跟随官方 V16 升级**的 ERPNext。

---

## 核心能力与边界

### 本仓库包含

- **独立中文增强应用 (`erpnext_zh`)**：通过 V16 原生 `locale/zh.po -> .mo` 覆盖机制补全并纠偏 Frappe 与 ERPNext 简体中文翻译，无需修改官方核心源码。
- **开箱即用本地化默认配置**：安装后自动启用简体中文（`zh`）、中国时区（`Asia/Shanghai`）、`yyyy-mm-dd` 日期格式及人民币（`CNY`）。
- **行业专业术语库 (`glossary/`)**：沉淀财务、制造（BOM/工单/工艺）、仓储采购销售及通用 UI 术语规范。
- **自动化同步与质量门禁 (`scripts/` + GitHub Actions)**：
  - 定期跟踪官方 `version-16` 上游新增/变更词条；
  - 结合术语库与 AI 增量补译并自动提交 PR；
  - 强制校验占位符（`{0}`、`%(name)s`、`%s`）与 HTML 标签完整性，杜绝翻译导致的运行时异常。
- **开箱即用 Docker 部署方案 (`docker/`)**：预装中文字体（思源黑体 / 文泉驿）并集成 `erpnext_zh` 的 V16 镜像与 Docker Compose 编排。
- **中文部署与原生 MCP 指南 (`docs/`)**：覆盖一键部署、镜像升级、数据备份恢复以及 V16 原生 `/api/v2/mcp` 安全权限配置。

### 明确不重复开发（直接使用 ERPNext V16 原生能力）

| 能力 | 实现方式 |
|---|---|
| 产品型号与多属性组合 | ERPNext 原生 `Item Template` + `Item Attribute` + `Item Variants` |
| 物料清单与生产制造 | 原生 `BOM`、`Work Order`、`MRP`、库存预留与双向批次序列号追溯 |
| 进销存与财务核算 | 原生 `Stock`、`Buying`、`Selling`、`Accounts`（含 V16 公式化财务报表模板） |
| AI Agent 接入 | Frappe V16 原生内置 MCP Server（`/api/v2/mcp`） |
| 企业专属数据与模板 | 直接在网页后台配置并持久化在数据库与 `sites` 数据卷中，无需修改代码 |

---

## 仓库目录结构

```text
.
├── erpnext_zh/                 # 独立 Frappe V16 中文增强 App
│   ├── locale/zh.po            # 简体中文覆盖与补全词库
│   ├── print_formats/          # 通用中文 A4 打印模板与字体规范
│   ├── hooks.py                # 应用元数据与安装/迁移钩子
│   └── install.py              # 简体中文、时区、CNY 默认配置脚本
├── glossary/                   # 财务、制造、进销存、通用术语表
├── scripts/                    # 覆盖率统计、上游提取、强校验、AI 增量补译脚本
├── docker/                     # Dockerfile/Containerfile、apps.json、compose.yaml、.env.example
├── docs/                       # 部署文档、MCP 接入指南、Phase 1 基线报告
├── tests/                      # 自动化单元测试与 CI 校验用例
└── .github/workflows/          # CI 校验、上游追踪自动补译 PR、GHCR 镜像构建
```

---

## 快速开始

### 方式一：Docker Compose 一键部署

详见 [中文部署与运维指南](docs/DEPLOYMENT.md)。

```bash
cd docker
cp .env.example .env
# 修改 .env 中的数据库密码与站点管理员密码
docker compose up -d
```

### 方式二：在已有 Bench V16 环境中安装

```bash
bench get-app https://github.com/nicocart/nexterp-zh.git --branch main
bench --site your-site.localhost install-app erpnext_zh
bench --site your-site.localhost compile-po-to-mo
bench --site your-site.localhost clear-cache
```

---

## 文档导航

- [Phase 1 官方 V16 源码翻译机制与覆盖率基线报告](docs/PHASE1_BASELINE.md)
- [Docker 部署、升级与备份恢复指南](docs/DEPLOYMENT.md)
- [Frappe V16 原生 MCP 接入与权限安全指南](docs/MCP_GUIDE.md)
- [贡献指南](CONTRIBUTING.md)

---

## 开源协议

本项目基于 [GNU General Public License v3.0 (GPL-3.0)](LICENSE) 开源。
