# QuantLens

**QuantLens** 是一款基于现代 **C++20** 与 **Qt6** 构建的离线多源金融数据融合、量化回测与链上资金流分析桌面研究终端。系统采用**“纯 C++20 核心静态库 + Qt6 原生桌面客户端 + Python 离线数据与验证脚本”**的分层架构，脱离公网 API 离线稳定运行，致力于把行情数据与链上事件转化为可计算、可追溯、可验证的研究对象。

> **定位与边界说明**：本项目定位为量化研究、链上监控与工程实验工具，不托管私钥、不自动下真实实盘订单、不承诺投资收益。

---

## 核心功能与两阶段路线

### V0.5 阶段目标（2026.12.09 冻结 / 2026.12.12 阶段交付）
单屏高完成度深墨绿专业桌面端（约 4,000 行有效 C++20）：
- **离线数据加载与结果导出**：基于标准 C++ 文件流解析 `BTC-USDT_1H.csv` 行情与链上转账样例，支持空行/坏行过滤与实验结果导出。
- **交互式 K 线与增量均线**：基于 `QCustomPlot` 实现流畅缩放拖拽的蜡烛图、成交量柱与 O(1) 增量 EMA 均线叠加。
- **双均线回测闭环**：一键调节快慢均线周期运行回测，主图标记买卖点箭头，副图联动绘制策略净值曲线。
- **多态风险指标评估（`RiskMetric`）**：实时计算总收益率、最大回撤、年化波动率与夏普比率，内置零方差除零保护。
- **异常告警与实时筛选（`AlertRule`）**：基于策略模式检出大额转账与回撤超限告警，右侧面板支持按风险等级排序与关键词搜索过滤。

### V1.0 完整目标（2026.12.28 冻结 / 2027.01.05 完整验收）
多页签满血桌面端与科研底座（约 7,100–8,000 行有效 C++20）：
- **双时态防未来泄漏门禁**：严格分离事件发生时间 `t_event_ms` 与实际可用时间 `t_avail_ms`，从机制上杜绝未来数据泄漏。
- **完整撮合与会计守恒校验**：计入手续费与滑点，逐笔验证“初始资金 = 当前现金 + 持仓市值 + 累计手续费”。
- **区块链地址交易图与 BFS 追踪（`Chain Lab`）**：基于离线以太坊转账快照构建有向资金流图，支持多跳 BFS 追踪、交易所净流入因子 `F(t)` 计算及 `QGraphicsView` 节点连线可视化。
- **科研实验对比与性能压测（`Research Lab`）**：持久化实验参数快照支持横向 Diff，并展示 C++20 O(1) 增量引擎 vs. 朴素 C++ vs. Python NumPy 吞吐加速比，同时预留 `PyBind11` 科研接口。

---

## 仓库目录结构（按人物理隔离）

```text
QuantLens/
├── CMakeLists.txt              # 顶层构建配置：quantlens_core 静态库 + QuantLensApp
├── .gitignore                  # 忽略 build/、IDE 缓存及 data/raw/、data/benchmarks/
├── .gitattributes              # 强制 LF 换行符，避免跨平台 CSV 解析问题
├── core/
│   ├── include/quantlens/      # [冻结契约] types.hpp / risk_metric.hpp / alert_rule.hpp
│   ├── engine/                 # [主导者] 双时态内核、RingBuffer、增量因子、回测、链上图
│   └── collab/                 # [C++ 协作者] csv_loader.cpp、risk_metrics.cpp、alert_rules.cpp
├── ui/
│   ├── main_window/            # [主导者] 主窗口框架、QCustomPlot 画布、Chain Lab、theme.qss
│   └── collab_panel/           # [C++ 协作者] 右侧风险卡片、告警搜索表格与导出联动
├── third_party/                # 随库分发的免配置开源组件（如 qcustomplot.h/.cpp）
├── scripts/                    # [AI 学长] Python 离线数据抓取、清洗与 NumPy 校验脚本
└── data/                       # 轻量离线样例 CSV（UTF-8 无 BOM，LF 换行）
```

---

## 团队分工与面向对象设计亮点

| 成员角色 | 负责模块与代码量 | 核心 C++ / 工程亮点 |
| :--- | :--- | :--- |
| **项目主导者（Leader）** | 量化 + 区块链双核与主框架（V0.5 ~2,900 行 / V1.0 ~6,000 行） | 双时态事件总线、`RingBuffer<T>` 连续数组 O(1) 增量因子、`IStrategy / IFactor / IEvent` 多态架构、会计守恒账本、`BlockchainGraph` 有向图与 BFS 追踪、`QCustomPlot` / `QGraphicsView` 核心画布 |
| **C++ 协作者** | 数据读写、风险评估、告警引擎与右侧综合面板（V0.5 ~1,100 行） | `CsvDataLoader` / `ResultExporter` 文件流封装、`RiskMetric` 抽象基类与 4 个多态子类、`AlertRule` 策略模式与数组排序筛选、`RiskEvaluator` 基类指针数组多态调度与析构释放、Qt6 `QWidget` 信号槽面板 |
| **Python / AI 协作者** | 离线双源数据集清洗、数值真值校验与性能基线脚本 | 规范化 CeFi 行情与以太坊转账 CSV 管道、与 C++ 口径严格对齐的 `verify_v05.py`、百万级 NumPy 基准对照与后续科研基线 |

---

## 环境要求与快速构建

### 1. C++ 桌面端环境

- **编译器**：Windows 使用 **MSVC x64**。本地配置已使用 VS 2026 和 MSVC 14.51 验证。macOS 使用支持 C++20 的 Xcode `clang++`，Linux 使用支持 C++20 的 `g++`。
- **Qt**：Windows 团队开发基线为 **Qt 6.12.1（MSVC 2022 64-bit）**，使用 `Qt6::Widgets` 和 `Qt6::PrintSupport`。
- **CMake**：项目要求 **CMake ≥ 3.25**。如使用 `Visual Studio 18 2026` 生成器，需 **CMake ≥ 4.2**。VS 2026 的「使用 C++ 的桌面开发」工作负载可提供 Windows SDK 和 CMake 工具。

### 2. Windows x64 构建与运行

在 **Developer PowerShell for VS 2026** 中进入仓库根目录，按本机安装位置修改 `$qt`。

```powershell
$qt = 'D:\Qt\6.12.1\msvc2022_64'
cmake -S . -B build/vs2026 -G "Visual Studio 18 2026" -A x64 "-DCMAKE_PREFIX_PATH=$qt"
cmake --build build/vs2026 --config Release --target QuantLensApp --parallel 1

$env:PATH = "$qt\bin;$env:PATH"
.\build\vs2026\Release\QuantLensApp.exe
```

也可以在 Visual Studio 打开 `build/vs2026/` 下生成的解决方案，按 **F5** 调试 `QuantLensApp`。当前骨架可启动主窗口，路线图中的功能由后续分支实现。

### 3. Python 数据与校验环境（可选）

`ai/w1-data` 提供 W1 离线数据管道与独立 Python 参考实现，使用 **CPython 3.12**。在仓库根目录执行（无需激活虚拟环境）：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-python.txt
.\.venv\Scripts\python.exe scripts/run_w1.py
```

Linux/macOS 使用 `python3.12 -m venv .venv`，后续将 `.\.venv\Scripts\python.exe` 替换为 `.venv/bin/python`。本次实际验证版本为 Python 3.12.16，直接依赖精确版本见 `requirements-python.txt`。

各阶段可独立执行：

```powershell
.\.venv\Scripts\python.exe scripts/fetch_btc_1h.py
.\.venv\Scripts\python.exe scripts/fetch_eth_transfers.py
.\.venv\Scripts\python.exe scripts/validate_data.py --dataset all
.\.venv\Scripts\python.exe scripts/verify_v05.py
.\.venv\Scripts\python.exe -m pytest -v tests/python
.\.venv\Scripts\python.exe scripts/run_w1.py --offline
.\.venv\Scripts\python.exe scripts/export_sqlite.py
```

配置位于 `scripts/config/w1.toml`，路径相对仓库根目录解析；CLI 支持 `--config` 和 `--verbose`。采集入口支持 `--offline`；`verify_v05.py` 支持 `--fast-period`、`--slow-period`、`--initial-capital`、`--fee-rate` 和 `--slippage-rate` 覆盖。参数覆盖会重写真值，正式验收使用冻结默认参数。

- BTC：Binance Spot BTCUSDT 1h，开盘范围 `[2025-11-29, 2026-11-29)`，恰好 8,760 根已收盘 K 线。优先官方归档及 SHA-256，缺失归档才使用官方 REST。事件时间为 close_time；2025 年起归档微秒按官方元数据转为整数毫秒。
- ETH：Ethereum Mainnet 原生外部成功转账，≥10 ETH。以年度内 12 个按月锚点二分定位 finalized 历史高度，各窗口向后扫描，目标每窗 400 条（总目标 4,800，允许 2,000–5,000），窗口内优先保留已知交易所转账。强制覆盖 ≥300 天、已知标签 ≥5% 且至少两家交易所；全部事件在 BTC 首末 close_time 内。50 个公开地址按接收方优先标注；逐笔 receipt 验证和最终 20 条均匀抽检保留。分层优先样本不代表全链无偏净流量。
- 参考策略：EMA(12/26) 状态信号，当前收盘生成订单、下一根开盘成交；手续费 0.0004、滑点 0.0001，末尾不强制平仓。兼容 Sharpe 使用 `sqrt(252)`，单周期波动率使用 `ddof=1`；小时年化指标另外命名。

产物在 `outputs/w1/`：真值 JSON、EMA/成交/权益逐行 CSV、质量报告、数据 manifest、ETH 元数据和交付报告。**当前 C++ 联调为 BLOCKED**：仓库骨架尚无对应加载/EMA/回测/风险逐行接口。Python 测试通过不代表跨语言联调完成。

可选 SQLite 工具仅使用标准库，保持 CSV 路径和内容不变，导出 `data/quantlens_w1.sqlite` 中的 `market_klines_1h` / `eth_transfers` 两张表及事件时间索引。链上配置修复不会重写已验收的数值真值，`v05_truth.json` 保留最初生成时的配置指纹；本次回测口径和全部数值保持一致。

原始 ZIP、RPC 请求/响应及其哈希保留在被 Git 忽略的 `data/raw/`，日志在 `outputs/w1/logs/`。已有完整原始快照时，`run_w1.py --offline` 禁止联网并重建正式 CSV 与真值；缺少快照返回非零退出码。新 clone 不包含这些快照，仍可运行 `validate_data.py`、`verify_v05.py` 和普通离线测试；报告会将缺失原始快照的核验标记为 NOT_RUN。完整复现需先采集或另行取得 manifest 对应快照。

BTC 数据及其衍生真值按 **Binance Vision / CC BY-NC-SA 4.0** 作非商业教学研究分发；归一化与计算内容包含修改。ETH 为公开主网链上事实，地址标签仅用于描述，不假定在历史时点已知。具体来源、变换、条款和限制见 [数据来源说明](scripts/DATA_SOURCES.md)。

---

## 离线数据 Schema 契约

- **行情文件 `data/BTC-USDT_1H.csv`**：
  `t_event_ms,open,high,low,close,volume`（UTC 13 位毫秒整数、严格升序、无缺失值、无重复时间戳）
- **链上转账样例 `data/eth_transfers_sample.csv`**：
  `tx_hash,block_num,t_event_ms,t_avail_ms,from_addr,to_addr,value_eth,label`（地址全小写 `0x...`，默认 `t_avail_ms = t_event_ms + 12000`）

---

## Git 协作约定

1. `main` 分支受保护，始终保持可一键编译运行，仅通过 Pull Request 合入。
2. 个人工作分支命名：`lead/w1-core`、`collab/w1-oop`、`ai/w1-data`。
3. 重要版本节点打 Tag 留档：`v0.5-release`（12.09 冻结）、`v1.0-final`（12.28 冻结）。
A high-performance C++20 &amp; Qt6 desktop platform for bi-temporal quantitative research, deterministic backtesting, and on-chain fund-flow analytics.
QuantLens is a local-first quantitative research and blockchain analytics desktop platform built with modern C++20 and Qt6. Powered by a decoupled, headless C++20 core (libquantlens_core), it combines bi-temporal time alignment (preventing look-ahead bias), O(1) incremental factor computation, deterministic event-driven backtesting, and Ethereum on-chain transaction graph tracing—designed to evolve seamlessly from an interactive research terminal into a reproducible scientific benchmark via Python bindings.
