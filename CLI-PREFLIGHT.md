# 嘉立创 EDA 专业版 CLI 预检

2026 年 12 月 29 日，在 macOS arm64 上使用专业版 4.1.148.7025a4ca 和独立的双路指示灯工程测试离线导出。该工程使用三针接口，主赛计划使用四针串口。两者的验证结果分开记录。

## 观察结果

1. CLI 的 `doctor` 显示客户端已连接且版本匹配。以 `open --headless --mode offline` 启动会话，通过 `invoke` 操作本地工程。
2. 保存后等待 `waitForPersistReady`，打开并激活图页，确认 `waitForDocumentReady` 和 `waitForAllDocsConsistent` 成功，再读取网表。
3. 调用 `sch_Netlist.getNetlist("Protel2")` 导出五组网络。另开会话重新读取，五组端点保持一致。最终原理图检查返回 0 条问题。

| 网络 | 回读的端点 |
| --- | --- |
| IN_A | J1-1、R1-2 |
| LED_A | R1-1、D1-1 |
| GND | J1-2、D1-2、D2-2 |
| IN_B | J1-3、R2-2 |
| LED_B | R2-1、D2-1 |

例如，检查 J1-2 时，GND 网络上还有 D1-2 和 D2-2 两个端点。只取第一项会丢失另一个连接，逐针比对需要保留整个集合。

## 仍需验证

本次预检只确认该环境能够导出并重读网表。四针接口的映射、改名判定、换针检测、供电约束及导出失败处理仍需按[目标验收表](ACCEPTANCE.md)单独验证。
