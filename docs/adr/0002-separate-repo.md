# ADR-0002 独立公开仓库，样板芯片搬过来

- 状态：已接受（Eddie 2026-12-30 17:07“按建议”）
- 背景：WQ-ENCIF 原来在 WenQuest 的 `factory/designs/wq-encif`，网页的芯片设计页、固件、封测厂都读它。

## 决定
1. 新仓库 `eddiezgq/wenquest-chip`，公开。
2. 样板芯片从 WenQuest 7c700339 搬来，X0 只搬不改；网页专用的打包脚本、下载包、版图图片不搬。
3. 以后改这颗芯片在本仓库改。WenQuest 那份先不动，X2 用功能块拼出来、逐拍一致以后，再按版本取用。

## 后果
换过去之前有两份，中间不许改 WenQuest 那份。
