# 调参验证示例

两个 `TLMessageGenerator` 分别驱动两个 L2，再通过共享 L3 访问 RAM。`ParamVerifyTop` 接收一组完整参数，生成包含 `param_*` 断言和覆盖的 SystemVerilog。断言在复位被时钟采样后启用，覆盖分别检查各场景是否可达。

使用仓库根目录的 `runner.py` 执行搜索。参数配置和运行命令见[仓库说明](../README.md)。
