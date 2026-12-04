# QuantLens W1 最终交付报告

## 总体状态

Python P0: PASS

C++ 联调: BLOCKED（现有骨架无 CsvDataLoader、EMA、回测逐行导出和 RiskMetric）

## 仓库与环境

仓库：WsyZpc/QuantLens；origin：https://github.com/WsyZpc/QuantLens.git；目标分支：ai/w1-data。

已验证的实现提交：`b50c68557a6a154b799a663fb738fbeb88ef8146`。实现推送后，本地 HEAD 与 `origin/ai/w1-data` 均为此 SHA，工作区干净。此回执随后由仅修改本报告的文档提交保存；为避免自引用，文档提交自身 SHA 不嵌入自身，最终分支 HEAD 以 Git 日志和远程查询为准。

python 3.12.16, numpy 2.3.5, pandas 2.3.3, requests 2.32.5, pytest 9.0.2

## 数据与数值

- BTC：8760 行，事件毫秒范围 1764377999999..1795910399999；SHA-256 `3e36d5e366bd2a0416c4bbb218bf0350b17c3936a0cc825227fd54ce662c9c65`。

- ETH：5000 行，事件毫秒范围 1795855835000..1795910387000；SHA-256 `f9de047b975003c24f9afd3bd88fb62aa59ed995d3e82ca005e35a76ccdf5299`。

ETH ≥10 ETH，扫描区块 26512623..26517182（4560 块）；标签覆盖率 0.000000%，unknown 5000；20 条审计 PASS，模式 `same_provider`。

12000ms 为模拟延迟；标签仅描述用途，不作为历史已知因子。原始 Wei、区块、receipt、请求/响应及其 SHA-256 保留于被忽略的 data/raw/。

回测参数：`{'execution_mode': 'next_bar_open', 'fast_period': 12, 'fee_currency': 'USDT', 'fee_rate': 0.0004, 'force_close_at_end': False, 'initial_capital': 100000.0, 'numeric_type': 'float64', 'position_mode': 'long_only_full_allocation', 'signal_mode': 'ema_state', 'slippage_rate': 0.0001, 'slow_period': 26, 'warmup_bars': 0}`。

账户：`{'accounting_checks': 'PASS', 'cumulative_fee': 9500.45102724441, 'final_cash': 61817.45934746541, 'final_equity': 61817.45934746541, 'final_position': 0.0, 'trade_count': 316}`。

兼容风险：`{'max_drawdown': 0.4055529917150446, 'sharpe': -0.26078915534145564, 'total_return': -0.3818254065253459, 'volatility': 0.0030581407735767144}`。

小时研究指标：`{'sharpe_hourly_annualized': -1.537592707029373, 'volatility_hourly_annualized': 0.28622629320394116}`。

## 测试与复现

pytest：总数 175，通过 175，失败 0，错误 0，跳过 0。

EMA 五点手算标准、回测 1000/120→80 时序标准、风险 sqrt(11/1200) 标准均在测试中验证。已定义的 W1 未来数据泄漏专项测试通过时，仅适用于这些测试覆盖的情形。

完整原始快照离线重建：PASS (network disabled; frozen snapshots rebuilt and hashes matched)。CSV/JSON 字节哈希复现见日志和命令记录；原始快照不随 Git 分发，新 clone 可验证正式 CSV 和真值，完整重建需先采集或取得对应原始快照。

## 实际执行命令

- `[in-process] fetch_btc_1h.py --offline` — 实际退出码 0。

- `[in-process] verify_v05.py` — 实际退出码 0。

- `[in-process] fetch_eth_transfers.py --offline` — 实际退出码 0。

- `[in-process] validate_data.py --dataset all` — 实际退出码 0。

- `python -m pytest -v tests/python` — 实际退出码 0。

## Git 变更与边界

新增 scripts/quantlens_data、scripts/config、CLI、tests/python、requirements-python.txt、正式 CSV 和 outputs/w1 产物；README 仅增补 Python 部分，.gitignore 仅追加忽略规则。

未修改保护范围：CMakeLists.txt、core/**、ui/**、third_party/**、.gitattributes。未提交 .venv、原始快照、日志。仅推送 origin/ai/w1-data，不新建 PR、不合并。

## 冲突与限制

- C++ 年化口径尚无实际接口可确认；兼容 volatility 为单周期 ddof=1 标准差，Sharpe 使用 sqrt(252)，小时年化另列。

- README 全局会计简式缺少盈亏项。参考实现验证逐笔现金/仓位/费用及 equity=cash+position*close；未修改 C++ 或 README 的路线图。

- BTC 与衍生真值按 Binance Vision 的 CC BY-NC-SA 4.0 条款作非商业教学研究分发，详见 scripts/DATA_SOURCES.md；代码许可不替代数据条款。

- 当前浏览器标签通过 Etherscan 索引页面核实；直接自动访问返回 403，未绕过访问限制，未推定历史所有权。

## 最终独立命令验收

以下均在用户已有仓库根目录执行，解释器为 `.venv/Scripts/python.exe`；不是待执行清单：

- `scripts/run_w1.py`：退出 0；包含禁网客户端的独立重建及七个产物哈希比较；175 passed。
- `scripts/validate_data.py --dataset all`：退出 0；BTC 8760、ETH 5000，两个数据集 PASS。
- `scripts/verify_v05.py`：退出 0；316 笔成交；真值 JSON SHA-256 `4eaa5067ed991f9b09ab34a470b66acb6d6d1da4e8c6bcb259f1bf69240aabfb`。
- `-m pytest -v tests/python`：退出 0；175 passed，0 failed，0 errors，0 skipped。
- `scripts/run_w1.py --offline`：退出 0；冻结快照完整重建、七个 CSV/JSON 产物哈希与执行前一致；再次 175 passed。
- `-m pip check`：退出 0；No broken requirements found。

BTC 首末事件 UTC 为 2025-11-29T00:59:59.999Z / 2026-11-28T23:59:59.999Z；无缺失小时、重复时间戳。ETH 样本事件 UTC 为 2026-11-28T08:50:35Z / 2026-11-28T23:59:47Z。所有 5000 条均未命中已核验的三个地址，标签为 unknown；没有猜测补标签。

ETH 原始候选 5035 条，成功 5023 条，排除失败交易 12 条；选择最近 5000 条，按最终 CSV 排序。20 条同源抽检全部 PASS，不能等同于独立节点交叉验证。

Manifest 中 BTC 原始快照 82 个文件、ETH 1274 个文件/哈希旁路文件；正式 CSV 与六个数值/质量输出的哈希独立核验一致。日志为忽略文件，详细阶段记录见 `scripts/W1_VALIDATION_LOG.md`。

## 提交与推送核验

- 实现提交：`b50c68557a6a154b799a663fb738fbeb88ef8146`，`feat: implement W1 Python data pipeline`；52 个文件，全部属于 W1 允许范围。
- `git diff --cached --check`、暂存路径/大小/保护目录检查、远程祖先检查全部实际通过。
- `git push -u origin HEAD:refs/heads/ai/w1-data` 实际退出 0；GitHub 返回 `d42f233..b50c685 HEAD -> ai/w1-data`。
- 推送后指定 ref 的 fetch、`git ls-remote --heads origin` 实际退出 0；远程 `refs/heads/ai/w1-data` 为上述实现 SHA，与本地 HEAD 一致。
- 实现推送核验时 `git status --porcelain=v1 --untracked-files=all` 为空；保护文件相对初始提交的完整 diff 为空。
- `main` 仍为 `d42f233881036a301a9a9e2aca66dc5c9975676a`；`lead/w1-core` 仍为 `a55318c775669c67299ee9e1c9ecf45180172722`。
- 此次只向 `origin/ai/w1-data` 推送，没有创建 PR、合并或强制推送。Python W1 达到交付标准；C++ 联调仍为 BLOCKED。
