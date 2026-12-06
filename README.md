# 自动调参

本仓库搜索 Message Generator、L2、L3 与 RAM 的参数。两个 `TLMessageGenerator` 各连接一个 L2，再通过共享 L3 访问 RAM。配置中的 `l1.*` 对应 Generator，`ways × sets` 是每个客户端的目录项数，`mshrs` 是 Acquire 的跟踪槽和可用 source ID 数。source ID 用于匹配 TileLink 请求与响应。

运行需要 Python 3.9+、Git、`codex-run`、JDK、Mill 0.11.5 和 JasperGold（JG）。执行器使用 `~/mill`，Chisel 工程固定 Scala 2.13.15 和 Chisel 6.6.0。Python 搜索和单元测试只用标准库。

以下命令在仓库根目录运行。

```bash
python3 search.py list --limit 20
python3 search.py summary
python3 runner.py --search
python3 -m unittest discover -s .
```

`search.json` 按 `min + n*step <= max` 定义各维范围，未列出的参数取 `search.py` 中的基线值。排序依次比较总数据容量、按实例数加权的 MSHR 数、三层通道字节数之和和完整参数元组。`search.max_candidates=0` 表示不限候选数。

静态检查要求 ways 至少为 2，sets 至少为 2 且为 2 的幂，`l3.sets >= l2.sets`。RAM 地址位宽为 5–32，每层满足 `4*sets <= 2**ram.width`。块长固定为 2 字节，通道和 RAM 每拍为 1 字节。地址 0 和 4 必须能在 Generator 和 L2 各自落入不同目录行。Generator 至少有 4 个目录项，因此这两个地址的行号不同。L2 至少需要 4 组才能达到相同的行号关系。

四条链路的并发覆盖要求每条链在收到 Grant 前发出三笔 source ID 和块地址均不同的 Acquire，并收到其中一笔的匹配 Grant。因此 Generator 与 L2 至少需要 3 个可用 source ID。在当前步长下，两者从 4 开始进入 JG，L3 仍从 2 开始。搜索器剪枝后按相同代价顺序遍历剩余候选。

`ParamVerifyTop` 通过 Mill 生成每个候选的 SystemVerilog。JG 按 [属性清单](formal/properties.json) 和 [核心属性展开](formal/manifest.py) 运行四组检查：

| 检查 | 主要内容 | JG 时间预算 |
| --- | --- | ---: |
| `core` | Generator 跟踪槽分配、释放和背压。L2/L3 的目录、请求响应匹配、回填与 RAM 检查。两路 L2 各自出现真实目录 miss，同一 L3 槽生命周期内出现并发、同组竞争和 Probe 交错 | 180 秒 |
| `eligible` | 回填服务达到触发条件后，接收端是否及时恢复 ready | 60 秒 |
| `rows` | 两个地址分别写入 Generator 与 L2 的不同行，L2 中两块同时驻留，随后出现匹配的 ProbeAck | 60 秒 |
| `burst` | 四条链路的三笔不同 source 请求在同一条轨迹中达到 | 60 秒 |

L2 的同块唯一性按请求通道检查。Acquire 和 Probe 可以同时跟踪同一个块。L3 MSHR 较少时先尝试回填断言。宽地址候选的这一步只检查低 32 字节内的访问，超过 12 位时还会核对低地址 RAM 的读写方程和实际绑定。找到反例才提前淘汰，否则继续用完整地址范围验证。

- 任一目标断言有已处理的反例和波形，标记 `cex` 并继续搜索。
- 所有断言获证且必需覆盖全部到达，标记 `feasible_proved`。各套件达到固定时限时，已处理且无反例的断言可按 `bounded_no_cex` 接受。两种接受状态都要求完整的属性状态和覆盖波形。
- 缺少属性、覆盖未到达、工具失败或无法判定时，搜索停在当前候选。
- 首个可接受项须在独立目录重新生成并复核。两轮输入、生成的硬件及工具运行条件一致且复核可接受，汇总才显示 `minimum`。

结果默认写入 `verilog/runs-generator/`，可使用 `--runs PATH` 另选目录。每组保留输入参数、生成日志、逐项状态和波形，汇总写入 `search_summary.json`。已有结果保留在原目录。`runner.py` 默认运行一项，`--search` 自动连续运行和复核。中断后可用 `--resume-generated` 接续尚未开始的 JG，或用 `--finalize-existing` 读取已正常完成的 JG 输出。恢复时会核对参数、源码、工具脚本和生成的 SV。

已完成的 Generator 实验中，首个可接受配置的 ways 为 `2/2/2`，sets 为 `2/4/4`，跟踪槽及 MSHR 为 `4/4/6`，RAM 地址位宽为 5。采用本仓库的静态检查后，它排第 57，之前的 56 个候选均取得回填反例。基线两轮验证各达到 30 项必需覆盖，168 条断言中各有 111 条获证，57 条在各自预算内未发现反例。该结果适用于上述工作负载、静态规则和有限验证时间。

## 两笔 Acquire 与 Probe 交错

使用 `--pair-probe` 选择这组并发检查。搜索顺序、地址和组数规则、断言、预算、未决即停止及独立复核均沿用默认流程。结果默认写入 `verilog/runs-generator-pair-probe/`。

```bash
python3 search.py list --pair-probe --limit 20
python3 runner.py --search --pair-probe
python3 search.py summary --pair-probe
```

Generator 每条出链发出两笔已握手、source ID 与块地址均不同的 Acquire，随后在收到 Grant 前观察到 Probe 有效信号，最后收到匹配其中一笔的 Grant。两条 L2 出链仍各要求三笔不同请求和匹配的 Grant。三个必需覆盖分别检查两条 Generator 链路、两条 L2 链路和四条链路组合。因此 `l1.mshrs=2` 可以进入验证，`l2.mshrs=2` 仍被静态排除。

在 ways `2/2/2`、sets `2/4/4`、`ram.width=5` 下，`4/4/6` 基线达到 32 项必需覆盖，并在预算内无反例。`2/4/6` 达到 30 项覆盖，L2 三请求覆盖和组合覆盖在 60 秒内未达到，整组记为 `unknown`。这两组是定点对照。该模式下有 308 个静态合法候选排在基线之前，涉及 5–32 位 RAM 地址，尚未逐项验证。
