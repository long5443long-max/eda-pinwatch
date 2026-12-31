# 改板哨兵 · PinWatch

**补回一条供电线，为什么又多出四个报警？** 两个接口共用串口。改版时 J2 的收发针接反，J1 到芯片的线没有动，和它同网的 J2 针号却变了。先查 J2，避免把原本正确的 J1 也换掉。

改板哨兵从嘉立创 EDA 专业版 CLI 读取两版原理图，逐针比较完整对端。拿到修复版后，还能以同一份旧板为基准，区分已恢复、仍有风险和新增风险的针位。全程在本机运行。

**[下载离线试用页 lab.html](lab.html)**　点击 GitHub 文件页的 Download raw file，保存后双击打开。切换三个候选版，观察 J2 接错、两网合并和正常恢复。无需安装或登录，页面不访问网络。

[![换针候选版的复验结果。供电恢复两针，新增风险四针，右侧 J2 到芯片的两条线交叉。](recheck.png)](lab.html)

[2 分 38 秒普通话演示](demo.mp4) · [视频章节](DEMO.md) · [目标验收表](ACCEPTANCE.md) · [离线验收页](review.html) · [13 组实测证据](verification.zip) · [CLI 预检](CLI-PREFLIGHT.md)

## 从一组串口开始

![在串口换线样板中，旧版 J1.2 对应的 U1.8 移到新版 J1.3，旧版 J1.3 对应的 U1.9 移到新版 J1.2](preview.png)

这两版工程里，`UART_TX` 和 `UART_RX` 都在。清点网名看不出变化。逐针追踪会看到 J1.2 从 U1.8 改接 U1.9，J1.3 则反向变化。若只把 UART_TX 改名为 DEBUG_TX，去向和已声明的角色都相同，工具会记作「仅改名」。

## 用一次断线试试

维护两个共用电源的接口时，网名没变，主供电脚也还在线。怎么知道模拟电源支路掉了？展开 [验收页](review.html) 的首个案例，对照两版 U1.5 和 U1.16 的几何位置。两个接口同时报告风险，实际应先查同一处支路。

![左侧为旧版，右侧为新版。U1.16 仍然接线，U1.5 的导线消失。](branch.png)

**不装工具看报告**　下载 `review.html` 后在本机浏览器打开。所有图和证据均在单个文件内，无需联网。GitHub 文件页可能只显示源代码，请用 Download raw file 下载。

**自己跑一遍**　以下测试只使用仓库自带样板，不需要账号、云端模型或密钥。实测环境与 CLI 用法见下文。

## 一分钟复现

安装 Python 3.10 或更新版本，下载仓库 ZIP 并完整解压。仅使用标准库，无需安装其他 Python 包。在含 `pinwatch.py` 的目录打开终端运行下面的命令。

```sh
python3 review.py
python3 -m unittest -v
```

第一条命令逐次启动检查进程，对照预先标注的针号、判断与退出码。预期依次显示 13 组案例通过、两种方法的对照计数和 `PASS recheck  port-swap=1  merge=1  restored=0`。在 `reports/review/` 中打开 `lab.html` 切换三种修复结果，打开 `review.html` 核对原始记录，或解压 `verification.zip` 逐案检查。第二条命令预期显示 34 项测试通过。批量验收出现非预期结果会停止，须以本次命令成功退出为准。

### 用自己的两份报告做修复复验

例如基准板 A 的两路接口共用电源。改动版 B 丢失支路，候选版 C 恢复供电。将 A 对 B 和 A 对 C 的两份报告交给 `recheck.py`，便能检查旧问题是否消除、有无新增风险。两次都以 A 为旧版。用随附样板试一次，每行独立执行。

```sh
python3 pinwatch.py --case branch
python3 pinwatch.py --case port-swap
python3 pinwatch.py --case restored
python3 recheck.py reports/branch/report.json reports/port-swap/report.json --out reports/crossed
python3 recheck.py reports/branch/report.json reports/restored/report.json --out reports/repaired
```

前 3 行预期依次返回 1、1、0。第 4 行返回 1，打开 `reports/crossed/recheck.html` 可查已恢复的两针及新增的四针。第 5 行返回 0，两针恢复，无新增。旁边的 `recheck.json` 可供构建脚本读取，`shared` 标识同网连带变化，仍须核查。

实际使用时，每次检查采用不同输出目录。首份报告须有确认的风险，任一报告证据不足、复算不符或基准、规则、位号映射、CLI 版本和导出方式不一致，复验返回 2。旧版本缺几何摘要时请重新导出。摘要用于发现意外混用和损坏，无法认证报告来源。仅使用可信输入，始终以本次进程退出码为准。

### 分别运行

每一行都可单独执行。返回 1 表示命中已知风险，2 表示缺证据，两者均可为预期结果。加入 `--live` 则从相同的工程实时重新导出。

| 命令 | 预期返回码 | 要在报告中找到的证据 |
| --- | ---: | --- |
| `python3 pinwatch.py --case same` | 0 | 四针一致 |
| `python3 pinwatch.py --case rename` | 0 | 仅第二针改名，仍接 U1.8 |
| `python3 pinwatch.py --case swap` | 1 | J1.2 和 J1.3 互换，网名集合不变 |
| `python3 pinwatch.py --case ground` | 1 | J1.4 悬空 |
| `python3 pinwatch.py --case power` | 1 | J1.1 由 3V3 变为 5V |
| `python3 pinwatch.py --case ref` | 2 | 缺少 J1 的对应位号 |
| `python3 pinwatch.py --case ref --map J1=J7 --out reports/mapped` | 0 | J7 四针与 J1 对应 |
| `python3 pinwatch.py --case failure` | 2 | 新版导出失败，无新版网表 |
| `python3 pinwatch.py --case fixed` | 0 | 换回两条线，四针一致 |
| `python3 pinwatch.py --case branch` | 1 | 两接口第一针都少了 U1.5，合并定位到 (720, −400) |
| `python3 pinwatch.py --case restored` | 0 | 补回供电支路，八针一致 |
| `python3 pinwatch.py --case port-swap` | 1 | J2 两针互换，J1 两针对端变化 |
| `python3 pinwatch.py --case merge` | 1 | 收发网络合并，四针受影响 |

打开 `reports/swap/report.html`，查看高亮的两针、复核建议和可展开的网表。旁边的 `report.json` 保存规则、映射、输入摘要、原始网表、导线和引脚几何。查看[每条命令的预期结果](ACCEPTANCE.md)。

- **0**　已配置针位在本次检查范围内未发现风险，也可能包含单纯改名。
- **1**　存在接线风险，检查报告标出的针位。示例 `swap`、`ground`、`power` 应当返回 1。
- **2**　证据不足或输入有误，先纠正映射、工程或导出问题。已知风险仍保留在逐针表里。脚本集成时请先检查进程退出码，每次使用独立的输出目录。

单接口用 [boards.zip](boards.zip) 和 [captures.json](captures.json)，双接口用 [dual.zip](dual.zip) 和 [dual.json](dual.json)。默认检查工程文件与网表摘要后回放实测证据。`failure` 在回放时注入错板名错误。回放不会启动 EDA。

## 通过嘉立创专业版重新导出

本次实测环境为 macOS arm64、Python 3.11.6、嘉立创 EDA 专业版 4.1.148.7025a4ca。安装带 CLI 的桌面专业版并启动，确认 `doctor` 显示已连接且版本匹配。工具会查找 PATH 中的 `lceda-pro` 及 macOS 的两个 Applications 目录。其他安装位置可以设置环境变量 `PINWATCH_EDA` 指向可执行文件。

```sh
# 若安装在个人「应用程序」目录
export PINWATCH_EDA="$HOME/Applications/嘉立创EDA(专业版).app/Contents/MacOS/LCEDA-Pro"
"$PINWATCH_EDA" doctor
python3 pinwatch.py --case swap --live
python3 pinwatch.py --case failure --live
python3 pinwatch.py --case fixed --live
python3 review.py --live --out reports/live
```

`--live` 对两版都重新导出。失败时不会读取快照兜底。批量验收会重新运行 13 组命令，包含故意填错板名的失败用例。控制台显示的是已完成的组数，整个过程可能需要几分钟。只想查看已经完成的运行，可以解压 `verification.zip`，逐例打开 HTML。

## 不必从零手填规则

针对有电源和地的全接线接口，先从可信旧版读取封装、针号及网络，显式指定电源与地。`--sample dual` 可在没有 EDA 的电脑上练习。输出规则采用独占创建，已存在时请换文件名。

```sh
python3 prepare.py --sample dual --refs J1 J2 --power 3V3 --ground GND --out reports/demo-rules.json
python3 pinwatch.py --case branch --rules reports/demo-rules.json
```

第一条应给出 J1、J2 各四针。第二条应返回 1，显示 `复核 U1.5 [720, -400]`。把第二条中的 `branch` 换成 `same`，因为旧版工程与规则绑定的摘要不同，应返回 2。

检查真实工程时，将第一条的 `--sample dual` 换为 `--project "revA/Board.eprj3" --board Board1`，按图纸改位号和电源名。生成的规则把每个信号网名视为独立角色，不自动推断方向。确认信号改名等价后，才将新名映射为相同角色。若接口有意留空针、缺少电源或地，按下面的手工方式列明要检查的针号。

## 检查自己的工程

1. 先保存两版完整的文件夹工程。每版单独一个目录，顶层放一份 `.eprj3` 文件和配套的 `sch`、`panel`、`pcb` 等目录。输入应来自可信的本地工程。
2. 使用上面生成的文件作为 `my-rules.json`，或手动复制 [rules.json](rules.json) 为 `my-rules.json`。填入两版共用的板名、连接器旧位号、精确封装名及需要核对的物理针号。`connectors` 可以列多个接口。`pins` 和 `roles` 的角色要一致，电源和地分别用保留值 `power`、`ground`。新旧信号网名只有在已确认等价时才使用相同的角色。
3. 确认两版中其余器件的位号和引脚含义稳定。若连接器改号，先在图纸上确认封装和每个针号确实对应，再追加 `--map J1=J7`。多组映射可以重复指定。不会自动猜测位号。
4. 执行下列命令，替换工程路径。自有工程始终使用实时模式。

```sh
python3 pinwatch.py --old "revA/Board.eprj3" --new "revB/Board.eprj3" --rules my-rules.json --out reports/review
```

### 证据如何形成

- [导出](eda_bridge.py)　计算工程文件摘要，把受支持的文件复制进独立临时目录。逐版创建离线无界面会话，等待工程、图页和画布就绪，读取 `sch_Netlist.getNetlist("Protel2")`、导线及引脚坐标。关闭本次创建的会话，再核对原件摘要。
- [比对](circuit.py)　从网络端点中剔除被查引脚，比较其余端点全集。对端互换时标注双方。缺少网表端点时还要查几何，只有引脚存在且没有导线或重叠引脚等证据支持时才报告悬空。
- [报告](report.py)　按针号输出旧网名、新网名、全部对端和建议。HTML 不请求外部资源。报告包含原理图信息，请勿将私有工程的报告直接对外分享。
- [重建案例](make_cases.py)　在独立的仓库副本中运行 `python3 make_cases.py`。脚本从基准板生成派生工程，等待保存，关闭后重新导出。它会覆盖当前工作目录的 `boards.zip` 和 `captures.json`，日常检查无需运行。

双接口样例的 [生成脚本](build_dual.py) 使用 EDA 器件库的 PZ254V-11-04P。在独立仓库副本中运行 `python3 build_dual.py` 会重建并覆盖 `dual.zip` 和 `dual.json`。直接跑验收使用现成的样板，无需查库或重新放置器件。

### 如何反馈复现结果

建议先独立按 [试用任务卡](TRY.md) 跑一次，再对照答案。如需报告问题，只提供自制样板的命令、版本和差异即可，不要上传私有工程、路径、账号或客户网表。

### 适用边界

只有网名未变、仍有稳定的非接口对端，且差异局限在其他监测接口时，才标注同网连带变化。该提示用于确定检查顺序，不能证明故障根因。同针仍有风险可能是另一个问题，需核对前后去向。

仅在两个旧网络的完整端点都进入同一个新网时标注「网络合并」。部分端点转移会列为去向变化。对端位号相同但型号或封装改变时，会要求进一步核实。几何局部图只表示导线和物理针位，不包含完整符号或 PCB 走线。

按指定板的一张原理图页和已列出的针号检查。仅验证了随附的文件夹工程、标准器件、直连导线和本版本 Protel 2 输出。多页、总线、隐藏电源脚、复杂层级、跨版器件重编号及特殊符号需要另行复核。网络名无法证明真实电压或行为相同。请另核插头朝向、线序、器件电气特性和实物安全。样板仅用于测试，尤其不要按 5V 变体制板或上电。

[嘉立创 EDA 工具生态赛道](https://oshwhub.com/activities/ai-hardware-tool-ecosystem) · [活动答疑](https://oshwhub.com/article/article_lmhssouw)

#嘉立创EDA AI生态热身赛
