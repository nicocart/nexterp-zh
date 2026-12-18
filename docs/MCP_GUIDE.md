# Frappe V16 原生 MCP 接入与权限安全指南

Frappe Framework V16 已原生内置 **Model Context Protocol (MCP) Server**，无需部署任何第三方 MCP 桥接服务即可让支持 Streamable HTTP 的 AI Agent（如 Claude Desktop、Claude Code、Codex、Cursor 或企业内部 Agent）安全访问 ERPNext 数据。

---

## 一、端点与开关确认

- **MCP 端点地址**：`https://<你的ERP域名>/api/v2/mcp`
- **传输协议**：Streamable HTTP
- **默认状态**：V16 新建站点默认开启。可在系统后台核查：
  1. 以 `System Manager` 身份登录后台；
  2. 搜索打开 **System Settings（系统设置）**；
  3. 切换到 **AI Agents** 标签页，确认 **Enable MCP** 已勾选。

---

## 二、原生能力边界

V16 原生 MCP 直接复用 Frappe REST API v2 的认证与角色权限检查，内置能力覆盖：

- 查询与检查 DocType 元数据、字段定义及当前用户权限
- 按过滤条件查询单据列表、统计记录数
- 读取指定单据及明细子表（Child Table）
- 创建、更新单据（严格受限于该 API Key 绑定用户的权限）
- 查询与调用标记为 `@frappe.whitelist()` 的方法

---

## 三、生产环境权限安全最佳实践（强烈建议）

**切勿将 `Administrator` 或完整管理员的 API Key/Secret 直接交给 AI Agent。**

推荐为 AI 助手建立独立账号与专用角色（例如 `AI Assistant`）：

1. **只读查询为主，写入仅限草稿（Draft）**：
   - 在 **Role Permissions Manager（角色权限管理器）** 中为 `AI Assistant` 开放常用单据（如 `Item`、`BOM`、`Work Order`、`Sales Order`、`Purchase Order`、`Stock Entry`、`Bin`）的 `Read` 权限；
   - 如需 AI 协助录入单据，仅勾选 `Create` / `Write`，**严禁勾选 `Submit`（提交）和 `Cancel`（作废）**，确保库存过账与财务凭证必须由人工复核提交。
2. **使用独立的 Token 鉴权**：
   - 在该专属用户详情页生成 `API Key` 与 `API Secret`，在客户端配置 `Authorization: token <api_key>:<api_secret>`。
3. **常用实体英汉对照提示（供 Agent System Prompt 参考）**：
   - 物料主数据：`Item`（物料模板/变体共用，模板勾选 `has_variants=1`，变体有 `variant_of`）
   - 物料属性：`Item Attribute`
   - 物料清单：`BOM`
   - 生产计划 / 生产工单：`Production Plan` / `Work Order`
   - 库存现存量：`Bin`（按物料+仓库实时汇总）
   - 出入库单据：`Stock Entry` / `Purchase Receipt` / `Delivery Note`
   - 采购订单 / 销售订单：`Purchase Order` / `Sales Order`
