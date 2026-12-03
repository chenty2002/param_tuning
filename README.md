# 自动调参

自动调参按资源规模搜索缓存与 RAM 参数，在 Chisel 示例中生成每个候选的硬件，并使用 JasperGold（JG）验证。

```text
param_tuning/
├── search.json             # 参数范围
├── search.py               # 静态约束、有序枚举及汇总
├── runner.py               # 生成、JG 验证及独立复核
├── formal/                 # 监视器、绑定、必需属性清单和分套件预算
├── test_search.py
├── test_runner.py
├── param_tuning_example/   # Chisel 工程和依赖源码
└── verilog/                # 固定 Tcl、五个辅助文件；运行后在此保存证据
```

运行需要 Python 3.9+、Git、`codex-run`、JDK、Mill 和 JasperGold。执行器使用 `~/mill` 启动器，示例固定 Mill 0.11.5、Scala 2.13.15 和 Chisel 6.6.0；构建/JG 通过 `codex-run` 加载工具链环境。Python 搜索和单元测试只依赖标准库。

结果中的 `source_state` 和 `submodule_revisions` 记录本仓库版本及相关源码目录的 `tree_sha256`。哈希覆盖暂存、未暂存和未忽略的新文件，排除构建输出。

`search.json` 是搜索空间的唯一配置入口。未列出的参数取 `search.py` 中的基线值。配置仅接受 16 个已知参数键、整数闭区间和 `search.max_candidates`；`0` 表示不限。当前配置有 240,518,168,576 个原始组合，其中 6,507,648 项满足静态约束。排序依次为总数据容量、总 MSHR、三层 channelBytes 之和、完整参数元组。`ram.width` 表示 RAM 地址位宽；RAM `beatBytes=1` 与其他未开放参数保持专属 `VerifyTop.scala` 的值。

范围按 `min + n*step <= max` 解释。Sets 的步长为 2，再由静态约束选出 2 的幂。

从仓库根目录运行：

```bash
python3 search.py list --limit 20
python3 search.py prepare
python3 search.py summary
python3 runner.py
python3 runner.py --recheck
python3 runner.py --search
python3 -m unittest discover -s .
```

搜索器按 RAM width 和 L2 sets 划分互不重叠的空间，传播 `4*sets <= 2**ram.width`、`l3.sets >= l2.sets`。固定块长 2 字节时，目录行为 `(addr // 2) % sets`。必需 cover 使用字节地址 0、4，要求它们在 L1 同行、在 L2 异行。若行号关系不成立，搜索器静态拒绝该配置；关系成立的配置仍须在 JG 中取得完整波形。Scala 在生成阶段同步检查这两条结构条件。其余静态域为 ways≥2、sets≥2 且为 2 的幂、各层 MSHR≥2、RAM width 为 5..32，固定 blockBytes=2、channelBytes=1。各子空间有序归并，形式验证结果无需满足单调性。

每个候选独立生成 RTL，在独立 Jasper 环境检查基础性质、MSHR 分配和回收、背压、请求响应匹配、回填服务、私有工作集与受干扰热点。两套 L2 必须分别覆盖实际目录 miss 引发的 MSHR 分配。复合轨迹还须覆盖并发、同组竞争，以及块 0 与 4 的真实目录写入和驻留、Probe 与同地址同 source 的 ProbeAck 末拍。组数要求来自这个固定工作负载，在其他场景下需要重新评估。[属性清单](formal/properties.json) · [核心属性展开](formal/manifest.py) · [各套件预算](formal/verify.py)

较小 MSHR 候选优先查询一条完整契约中已有的服务断言。有已处理反例和波形即可提前拒绝，其余情况进入完整验证。宽地址的快速查询将输入和有效 RAM 访问限制在低 32 字节。`ram.width > 12` 时还会核对原 RAM 读写方程和窗口 RAM 的实际绑定。通过验收的候选须在完整 RTL 上运行全部套件。默认结果写入 `verilog/runs-row-probe/`，可用 `--runs PATH` 指定结果目录。

`rank` 是静态有效空间中的名次；`total` 保留原始空间分母，`eligible_total` 是静态有效数量，`counts.static_reject` 记录批量剪枝数量，`attempted` 只计算实际已有结果的有效候选。`max_candidates` 只限制有效候选的检查数；静态剪枝不占预算。`prepare` 保存带配置范围、规则源码哈希、有效域及计数的 `runs-row-probe/static-pruning/<hash>.json`，以及待运行候选的 `candidate.json`，不为数千亿无效项建立目录。已有证据不覆盖。

执行器须在待运行候选目录写入 `result.json`，其 `candidate` 必须与快照完全相同；`status` 取 `static_reject`、`compile_failed`、`cex`、`tool_failed`、`property_missing`、`unknown`、`feasible_proved`、`bounded_no_cex` 之一。工具失败或未知状态会阻止搜索越过该候选。`--search` 连续验证下一项，自动独立复核首个可行项，在得到 `minimum`、空间耗尽、候选预算耗尽或未知/工具失败时停止，并更新结果目录的 `search_summary.json`（默认运行同时写入 `verilog/search_summary.json`）；默认仍只处理一项。

可行结果还须带 `sv_sha256`、`tcl_sha256`、`source_revision`、`submodule_revisions`、`property_version`、`assumption_version`、`tool_versions`、`generate_log`、`jg_log`、`elapsed_seconds`，以及 `expected_properties`/`properties` 和 `expected_coverage`/`coverage`。性质名按方案中的 `param_*` 族命名，展开项用 `__` 后缀；每项状态为 `proved` 或 `bounded_no_cex`。可行项须有几何对应的完整属性清单、全部必需 cover 的 `reached: true` 与波形。源码、Tcl、辅助文件和 `formal/` 契约均记录哈希。搜索器拒绝缺失清单和不完整记录，不从进程退出码推断可行性。

参数化生成入口为 `param_tuning_example/src/test/scala/coupledL2Verification/VerifyTop.scala` 中的 `ParamVerifyTop`，它将 SV 直接写入候选目录。`runner.py` 每次只处理排序中下一个候选，保存 Mill/JG 原始日志和逐条状态。`verify.tcl` 固定在 `verilog`；已存在的候选 SV/结果不覆盖。`property_missing`、`tool_failed` 和 `unknown` 阻止搜索跨越该候选。

各套件独立计时。基础套件为 180 秒，总线套件为 60 秒并保留单项 30 秒定向覆盖；其余套件为 25 至 60 秒，交错回填覆盖可按固定规则补一次 25 秒输入引导。后台运行单个候选并查看进度：

```bash
nohup python3 runner.py --search > verilog/runner.log 2>&1 < /dev/null &
tail -f verilog/runner.log
```

同一候选运行期间不要再次启动 `runner.py`，以免共享 Mill/JG 工作目录冲突。

执行器在开始生成前保存 `run_metadata.json`，成功生成后加入 SV 哈希。中断后，`--resume-generated` 继续尚未开始的 JG 运行；`--finalize-existing` 解析已经完成的 JG 证据。两者均要求保存的候选、源码及依赖状态、Tcl、辅助文件及 SV 哈希与当前输入完全匹配。没有生成元数据的旧目录需要人工审计，不能自动恢复。畸形/重复状态行、未处理性质或 JG 非零退出不会产生可行结果。

首次选中候选后，汇总状态为 `pending_recheck`。`--recheck` 在同级 `<hash>-recheck` 新目录重新生成 SV 并执行固定证明窗口；源文件、SV、Tcl 和辅助文件哈希一致且复核也可行后，汇总才报告 `minimum`。`bounded_no_cex` 保留窗口内未定的断言状态，不表示全证明。

调参断言检查目录 way 索引与隔离、有效 tag 唯一性、地址解码、块对齐和大小、通道载荷稳定性、MSHR 的容量与分配、L3 写入拼接，以及 RAM 字节的读回和写掩码。复位被时钟采样后启用这些断言。覆盖逐项检查组索引可达、两路 way 和两个 MSHR 同时有效、两个 L2 的目录 miss 分配，以及 RAM 写后读回。

JG 根据每个候选的精确清单选择 Chisel 生成和通过独立绑定加入的性质。各套件保存 `job.tcl`、`jg.log`、`states.tsv` 与 `waves/`，候选目录保存汇总。套件达到固定时限时，只有已处理且无反例的断言可以按有界结果接受，所有必需覆盖仍须到达并保存波形。

按当前 `search.json` 和验证预算，首个有界可接受项排名第 701。其 L1/L2/L3 的 ways 为 `2/2/2`，sets 为 `2/4/4`，MSHR 为 `4/4/6`，`ram.width=5`。前 700 个静态合法候选均取得断言反例。首轮与独立复核各达到 67 项必需覆盖，246 条断言中各有 125 条获证，其余 121 条在预算内未发现反例。该结果适用于当前工作负载、静态约束和验证预算。
