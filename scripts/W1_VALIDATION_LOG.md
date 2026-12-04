# W1 实施与验收记录

使用用户已有 clone 和 `ai/w1-data`；唯一实施规范为 v1.1.0。此记录区分阶段检查与最终整体验收。

## Batch 0 — 仓库与分支

实际执行 `git rev-parse --show-toplevel`、`git status --porcelain=v1 --untracked-files=all`、`git branch --show-current`、`git branch -vv`、`git remote -v`、`git remote get-url origin`、`git ls-remote --heads origin`、指定 ref 的 fetch 和 ahead/behind 比较。初始工作区干净，分支正确，ahead/behind=0/0。记录见 W1_REPOSITORY_INSPECTION.md。

普通沙箱中的首次 ls-remote 因代理不可达退出 1；经自动审批允许联网后 ls-remote 与 fetch 均实际退出 0。没有更改仓库或代理配置。

## Batch 1 — 环境与基础工程

用 Codex 随附 CPython 3.12.16 执行 `-m venv .venv`，退出 0；在 `.venv` 中 `-m pip install -r requirements-python.txt`，退出 0。直接依赖固定为 NumPy 2.3.5、Pandas 2.3.3、requests 2.32.5、pytest 9.0.2。

新增配置、HTTP、I/O、错误码、离线禁网测试；命令 `.venv/Scripts/python.exe -m pytest -q tests/python/test_config.py tests/python/test_http_client.py tests/python/test_io.py`，退出 0，39 passed。

## Batch 2 — BTC

新增 market 模块和 fetch_btc_1h.py；实际执行 `.venv/Scripts/python.exe scripts/fetch_btc_1h.py`，退出 0。11 个月度归档 + 30 个日度归档通过官方校验。正式 8760 行，SHA-256 `3e36d5e366bd2a0416c4bbb218bf0350b17c3936a0cc825227fd54ce662c9c65`。

实际执行 `scripts/validate_data.py --dataset btc`，退出 0；无缺失小时、重复时间戳或非法 OHLCV。源单位明确为微秒，不按位数猜测。

## Batch 3 — 数学参考

新增 indicators/backtest/risk/reporting 与 verify_v05.py；实际执行 `scripts/verify_v05.py`，退出 0，生成 JSON 与三个逐行 CSV。默认参数 316 笔成交，最终权益 61817.45934746541；兼容收益率 -0.3818254065253459、最大回撤 0.4055529917150446、波动率 0.0030581407735767144、Sharpe -0.26078915534145564。

配置/HTTP/I/O/market/indicators/backtest/risk 测试实际退出 0，91 passed。EMA 五点、回测四根时序和风险人工标准答案分别使用独立硬编码结果。

## Batch 4 — ETH 与时序测试

新增 onchain 模块、RPC 冻结响应、精确 Wei、确定性筛选和 20 条真实性抽检。公开 PublicNode 可用；备用 LlamaRPC 首次返回 HTTP 525。只使用满足主网/finalized/历史查询要求的节点。

首轮链上与防未来泄漏测试实际为 22 passed、2 failed：Windows 沙箱的深临时路径触及传统路径长度限制。保留失败测试，I/O 改用 Windows 扩展路径并缩短临时文件名；重跑链上/防未来泄漏/I/O，退出 0，27 passed。

随后配置、HTTP、I/O、行情、数值、链上、防未来泄漏合计 115 passed；独立非法 CSV、重复真值与缺失离线快照测试 41 passed。所有普通测试离线，RPC/网络故障用 mock，不向正式数据填入人工样本。

## Batch 5 / 6 — 最终验收与推送

追加报告错误码测试时，首次为 169 passed、1 failed：缺失数据集测试的临时目录未放入配置文件，先触发了配置哈希的 MissingInput；补齐测试前置配置后保留断言，170 项单元/错误路径测试全部通过。该修正没有放宽生产代码或断言。

ETH 真实采集入口实际退出 0：扫描 4560 区块（26512623..26517182），5035 条候选中 12 条失败交易被排除；5023 条成功交易按规范截取 5000 条。20 条均匀真实性抽检 PASS（same_provider）。unknown=5000、标签覆盖率 0%，如实保留而不推断标签。正式 CSV SHA-256 `f9de047b975003c24f9afd3bd88fb62aa59ed995d3e82ca005e35a76ccdf5299`。

以下最终命令全部实际执行并退出 0（均使用 `.venv/Scripts/python.exe`）：

- `scripts/run_w1.py`：缓存来源重建、额外禁网客户端重建、七个产物 SHA-256 相同、175 passed，零失败、零跳过；生成 manifest 与交付报告。
- `scripts/validate_data.py --dataset all`：BTC 8760、ETH 5000，两份数据 PASS。
- `scripts/verify_v05.py`：真值 JSON SHA-256 `4eaa5067ed991f9b09ab34a470b66acb6d6d1da4e8c6bcb259f1bf69240aabfb`。
- `-m pytest -v tests/python`：175 passed，零失败、零跳过。
- `scripts/run_w1.py --offline`：重新读取全部冻结快照，重建 CSV、EMA、成交、权益、ETH 元数据，七个产物哈希与运行前完全相同；再次 175 passed。
- `-m pip check`：No broken requirements found。

Manifest 记录 BTC 原始文件 82 份、ETH 原始文件/哈希旁路文件 1274 份；正式文件与逐行输出的全部 manifest 哈希再次独立核验一致。只检查到本次允许路径；所有保护目录与文件的 Git diff 为空；没有超出 100 MiB 的提交候选文件。

原始快照与日志留在本地且不提交。Git 最终提交和推送核验追加到 `outputs/w1/delivery_report.md`；C++ 联调持续为 BLOCKED。

## 定向修复：交易所标签覆盖率

核实原始 5000 条全部为 unknown，地址表只有 3 个地址，问题成立。原 `recipient_first` 已同时检查接收方和发送方，逻辑本身正确，予以保留。地址表扩充至 50 个公开主网交易所编号/热钱包地址；48 个从固定版本公开数据逐条核对，另有 Binance 浏览器标签和 Bybit 官方所有权说明。窗口内优先保留已知交易所转账，发布前和正式契约测试均强制检查非 unknown≥5%、至少两个交易所标签。

## 定向修复：年度时间覆盖

核实旧样本事件跨度仅 0.6313888889 天，问题成立。改为 12 个按月锚点，二分定位每个 finalized 历史高度并向后扫描，目标每窗 400 条；总量 2000–5000 条。发布前及正式契约测试强制检查跨度≥300 天，并把每窗高度范围、扫描量、样本量、标签命中及覆盖率写入 ETH 元数据。旧原始快照保留，新采样单独冻结至 `data/raw/eth/stratified_snapshot.json`。

## 定向修复：缓存与忽略规则

问题部分成立：Git 本来没有追踪 __pycache__ 或 pyc，故没有需要执行 `git rm --cached` 的文件；根 .gitignore 原先已有主要规则。确认本地脚本/测试目录缓存与未跟踪的 scripts.zip 中 48 个缓存条目存在，已清理；ZIP 其余 61 个条目的内容哈希保持一致。忽略规则覆盖嵌套 .venv、pytest 缓存、Python 编译缓存、日志及本地 scripts.zip。

## 定向修复：SQLite 导出

原先缺少导出脚本，问题成立。新增 58 行、零外部依赖的 `scripts/export_sqlite.py`，从原有 CSV 路径生成两张表及 t_event_ms 索引。临时数据库校验成功后原子替换；单元测试验证列类型、行数、索引、CSV 不变及失败时保留旧库。

## 受保护成果与修复验收

修复前记录 BTC CSV、indicators.py、risk.py、v05_truth.json 的 SHA-256，修复后逐项核对。数值参考仍重新计算；只有完全相同的结果才保留原始真值及其最初配置指纹，不修改 EMA 或风险公式。新增用例验证仅修改链上配置时真值字节不变。最终真实数据、全量 pytest、离线复现、SQLite 实库与推送结果见交付报告和聊天回执。

本次最终结果：4800 条、334.03861111 天、758 个已知标签（15.79166667%，5 家）；6740 个区块、20 条抽检 PASS。完整流水线、独立 pytest、完整 --offline 均退出 0，180 passed、零失败/跳过。SQLite 导出 8760/4800 行，时间索引与完整性通过；四个受保护文件逐字节不变。首次发布和一次离线重试因 WPS 文件占用退出 1，用户关闭 CSV 后发布成功，所有真实原始快照保留。
