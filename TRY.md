# 试用任务卡 · 改板哨兵

面向改版后需要复用线束的工程师。准备 Python 3.10 或以上版本，解压仓库，在根目录运行命令。计时和反馈均自愿。

## 先做判断

1. 运行 `python3 pinwatch.py --case branch`。终端返回 1 后打开 `reports/branch/report.html`。两处报警是否需要分别改线？记下应先核对的器件、引脚和图页坐标。
2. 运行 `python3 pinwatch.py --case port-swap`。区分实际对调的接口和同网受影响的接口。核对单片机端点有没有变化。
3. 运行 `python3 pinwatch.py --case restored`。打开新报告，验证共用支路是否恢复。如果要用真实 EDA 重新导出，在每条命令后加 `--live`。
4. 用 `python3 review.py` 运行整套实验。命令成功后，直接在浏览器中打开 `reports/review/review.html`。没有安装 Python 时，可下载根目录 `review.html` 阅读之前的实测记录。

<details>
<summary>完成后展开核对答案</summary>

1. 一处。两个接口共用 3V3。先查 Schematic1/P1 中 U1.5 的 (720, −400)，U1.16 仍然接线。
2. J2.2 和 J2.3 对调，J1 的两个信号针仍然分别接 U1.8 和 U1.9，但同网上对应的 J2 针号变了。
3. 补线后两接口八针一致，返回 0。只核对原理图，不能据此判定可上电。

</details>

## 反馈模板

- 操作系统、Python 版本和 EDA 版本（如使用实时模式）
- 使用的样板、命令和退出码
- 最先定位到哪一针，哪一步不清楚
- 可复现的差异和预期行为

只使用随附样板。请勿在反馈中发送源码以外的私人信息、客户原理图、完整网表或凭证。
