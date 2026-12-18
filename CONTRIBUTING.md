# 贡献指南（Contributing）

欢迎为 **ERPNext-ZH** 贡献中文翻译、术语校对、中文打印模板与自动化脚本改进。

## 基本原则

1. **只包含通用能力**：不要在提交中包含任何特定公司的名称、Logo、业务编码规则、密钥或真实业务数据。
2. **不侵入官方核心源码**：所有汉化与本地化增强均通过独立的 `erpnext_zh` Frappe App 与 Gettext `.po` 机制实现。
3. **术语统一与占位符安全**：所有翻译变更必须通过 CI 校验（禁止破坏 `{0}`、`{name}`、`%s`、`%(var)s` 占位符及 HTML 标签）。

## 本地开发与校验

在提交 PR 前，请运行本地校验与测试：

```bash
python scripts/validate.py erpnext_zh/locale/zh.po --glossary-dir glossary
python scripts/coverage.py --help
pytest
```

## 翻译文件规范

- 目标语言代码：`zh`（Frappe V16 简体中文主语言代码）
- 翻译文件路径：`erpnext_zh/locale/zh.po`
- 请勿直接手工编辑编译产物 `.mo` 文件，`.mo` 由 `bench compile-po-to-mo` 在构建或部署时自动生成。
- 遇到同词多义词条（如 `Issue` 在库存中为“发料”、在售后中为“工单/问题”），请保留 `msgctxt` 上下文区分，不要盲目全局替换。
