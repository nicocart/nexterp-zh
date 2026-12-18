# 通用中文打印模板目录（Print Formats）

本目录用于存放适用于国内制造业及中小企业的 **通用中文 A4 打印模板**（HTML / Jinja + CSS），后续通过 Frappe Fixtures 或模板导入提供开箱即用能力。

## 计划覆盖的单据模板

- 采购订单（Purchase Order）
- 销售订单（Sales Order）
- 送货单（Delivery Note）
- 入库单 / 收货单（Purchase Receipt / Stock Entry）
- 出库单（Stock Entry）
- 生产工单（Work Order）

## PDF 中文字体规范

ERPNext V16 同时支持 Chromium Headless 与 `wkhtmltopdf` 渲染 PDF。本项目配套的 Docker 镜像已预装思源黑体（`fonts-noto-cjk`）与文泉驿字体（`fonts-wqy-zenhei`）。编写通用打印模板 CSS 时，请统一包含以下字体回退栈：

```css
body, .print-format {
    font-family: "Noto Sans CJK SC", "WenQuanYi Zen Hei", "Microsoft YaHei", "PingFang SC", sans-serif;
}
```
