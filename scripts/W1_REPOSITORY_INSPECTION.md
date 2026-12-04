# W1 仓库检查（Batch 0）

- 实施规范：用户下载目录 `QuantLens_W1_Codex_Handoff_v1.1.md`，v1.1.0；其声明为本分支唯一实施规范。较早 specification 文档的目录与同收盘成交规则被新版覆盖。
- 仓库根目录：`C:/Users/TIANXUAN/QuantLens`（使用已有 clone）。
- origin：`https://github.com/WsyZpc/QuantLens.git`。
- 当前及目标分支：`ai/w1-data`，已跟踪 `origin/ai/w1-data`。
- 开发前远程 SHA：`d42f233881036a301a9a9e2aca66dc5c9975676a`。
- `git ls-remote --heads origin` 已实查；fetch 后 ahead/behind 为 `0 / 0`。
- 初始 `git status --porcelain=v1 --untracked-files=all` 为空。
- 初始 scripts/data 仅有各自 `.gitkeep`；无 Python 依赖文件、测试目录或框架。
- 未发现适用的仓库或上级 `AGENTS.md`。

## 实际 C++ 接口及兼容性

- `core/include/quantlens/application.hpp` 仅声明 `application_name()`。
- `core/engine/application.cpp` 仅返回应用名称。
- `ui/main_window/main.cpp` 仅启动 Qt 主窗口。
- `CsvDataLoader`、EMA、回测逐行导出及 `RiskMetric` 尚未实现；C++ 联调 `BLOCKED`，不能声称口径已对齐。
- README 的“年化波动率”与 W1 单周期 `volatility`、`sqrt(252)` Sharpe 有待 C++ 负责人确认。Python 按新版规范保留兼容字段，另外导出小时年化指标。
- README 的“初始资金 = 现金 + 持仓市值 + 累计手续费”忽略盈亏，不能作为一般恒等式。Python 按逐笔现金/仓位/费用变化和 `equity = cash + position * close` 验证。
- ETH 12000ms 是模拟可用延迟，不是历史观测可用性或 finalized 保证；浏览器当前地址标签不视为历史已知因子。

## 文件边界

允许：`scripts/**`、`tests/python/**`、两个正式 `data/*.csv`、`outputs/w1/**`、`requirements-python.txt`、README 的 Python 部分；`.gitignore` 仅追加必要忽略规则。

保护且不修改：`CMakeLists.txt`、`core/**`、`ui/**`、`third_party/**`、`.gitattributes`。

原始快照 `data/raw/**`、`.venv/**`、日志不提交。只提交并推送 `origin/ai/w1-data`，不新建 PR、不合并、不改写历史。

## 环境与材料

系统默认 Python 为 3.13.5；Codex 随附 CPython 3.12.16 可用于创建规范要求的独立 `.venv`。未收到聊天附件中的两份 PDF，常用下载位置也未发现同名项目 PDF；v1.1 操作规范内容完整，可独立执行。原始 PDF 未宣称已核验。

普通沙箱网络请求因本地代理不可达失败；经自动审批允许的联网命令已成功核实 GitHub、Binance 官方归档与 PublicNode。LlamaRPC 初次返回 HTTP 525，后续按实际可用节点记录审计模式。
