# Phase 1 基线分析：Frappe & ERPNext V16 中文翻译机制与覆盖率

> 数据采样自官方仓库 `frappe/frappe` (`version-16`) 与 `frappe/erpnext` (`version-16`)。

## 一、V16 翻译加载与覆盖机制（源码核实）

通过核实 `frappe/translate.py` 与 `frappe/gettext/translate.py`（`version-16`），V16 的本地化核心机制如下：

1. **标准 Gettext 架构**：
   - `frappe` 与 `erpnext` 在 V16 中均已移除旧版 `translations/` 目录，统一使用 `locale/main.pot` 与 `locale/zh.po`。
   - 运行时读取的是通过 `bench compile-po-to-mo` 编译至 `sites/assets/locale/<lang>/LC_MESSAGES/<app>.mo` 的二进制目录。
   - **主语言代码为 `zh`**（对应繁体中文为 `zh_TW` / `zh-TW`），`get_parent_language("zh-CN")` 会自动回退到 `zh`。
2. **多 App 覆盖优先级（由低到高）**：
   1. `frappe`（`frappe.mo`）
   2. `erpnext`（`erpnext.mo`）
   3. 后续安装的自定义 App（如 `erpnext_zh.mo`）
   4. 数据库 `Translation` DocType 记录（最高优先级，按站点生效）
3. **占位符安全保护**：
   - `frappe/gettext/translate.py` 中的 `_compile_translation()` 在编译 `.po -> .mo` 时会自动校验 `_has_valid_placeholders()`；若占位符非法，条目会被强制标记为 `fuzzy`，导致运行时不生效或产生格式化风险。

---

## 二、官方 V16 `zh.po` 覆盖率实测基线

使用 `scripts/coverage.py` 对官方 `version-16` 分支 `main.pot` 与 `zh.po` 的全量扫描结果如下：

| 应用 | POT 总词条 | PO 已有词条 | 有效已翻译 | 覆盖率 | 未翻译 / 缺失缺口 | 占位符不匹配 | 英文原文照搬 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `frappe` (`version-16`) | 9,925 | 8,021 | 6,064 | **61.10%** | **3,861** | 8 | 43 |
| `erpnext` (`version-16`) | 12,724 | 12,724 | 10,679 | **83.93%** | **2,045** | 28 | 28 |
| **合计** | **22,649** | **20,745** | **16,743** | **73.92%** | **5,906** | **36** | **71** |

### 关键发现

1. **框架层 (`frappe`) 缺口集中在新架构模块**：
   - `public`：缺失 1,009 / 2,595（覆盖率 61.1%）
   - `flow`：缺失 561 / 631（覆盖率 11.1%）
   - `core`：缺失 490 / 2,334（覆盖率 79.0%）
   - `harness`：缺失 385 / 441（覆盖率 12.7%）
   - `frontend`：缺失 333 / 401（覆盖率 17.0%）
   - `desk`：缺失 302 / 1,192（覆盖率 74.7%）
   - `studio`：缺失 181 / 225（覆盖率 19.6%）
2. **业务层 (`erpnext`) 缺口集中在制造与供应链核心**：
   - `stock`（库存）：缺失 546 / 2,900（覆盖率 81.2%）
   - `accounts`（财务）：缺失 283 / 3,627（覆盖率 92.2%）
   - `manufacturing`（制造）：缺失 267 / 1,376（覆盖率 80.6%）
   - `src`（新前端构建界面如 BOM Creator 等）：缺失 239 / 697（覆盖率 65.7%）
   - `public`：缺失 124 / 535（覆盖率 76.8%）
3. **现存质量隐患**：
   - 两个仓库合计存在 **36 处占位符不匹配**，高并发或特定单据校验触发时存在抛出 `IndexError` / `KeyError` 的风险。
   - 存在明显机翻/字段误译（例如将 `"amended_from"` 译成 `"modified_from"`、将报表单价列 `" Rate"` 译成 `"费率"` 等）。

---

## 三、基线结论与应对策略

1. **必须以 `.po/.mo`（语言代码 `zh`）为核心载体**，通过独立 App `erpnext_zh` 在安装顺序上排在 `frappe` 与 `erpnext` 之后，实现无侵入覆盖。
2. **优先补齐高价值模块**：先修复占位符错误与高频制造业/供应链/财务词条（`stock`、`manufacturing`、`accounts`、`buying`、`selling`、`desk`、`public`），再推进长尾与框架新模块。
3. **建立硬性校验门禁**：所有 AI 补译或人工 PR 必须通过 `scripts/validate.py` 对占位符、HTML 标签和术语一致性的检查。
