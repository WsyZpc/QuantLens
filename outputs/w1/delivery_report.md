# QuantLens W1 最终交付报告

## 总体状态

Python P0: PASS

C++ 联调: BLOCKED（现有骨架无 CsvDataLoader、EMA、回测逐行导出和 RiskMetric）

## 仓库与环境

仓库：WsyZpc/QuantLens；origin：https://github.com/WsyZpc/QuantLens.git；目标分支：ai/w1-data。

生成报告时本地 HEAD：`276d3d7f472e8885ef9fef4cb9de9726da2604ff`；远程跟踪 HEAD：`276d3d7f472e8885ef9fef4cb9de9726da2604ff`。本段不将待提交内容冒充已推送。最终推送核验另附于报告末尾。

python 3.12.16, numpy 2.3.5, pandas 2.3.3, requests 2.32.5, pytest 9.0.2

## 数据与数值

- BTC：8760 行，事件毫秒范围 1764377999999..1795910399999；SHA-256 `3e36d5e366bd2a0416c4bbb218bf0350b17c3936a0cc825227fd54ce662c9c65`。

- ETH：4800 行，事件毫秒范围 1764378095000..1793239031000；SHA-256 `998d7758389fc7872cb05b031891cd05da16f03aaa99d4750518931b3606ef18`。

ETH ≥10 ETH，12 个采样窗口，实际扫描 6740 块，总高度范围 23900901..26295259；事件跨度 334.038611 天；标签覆盖率 15.791667%，unknown 4042；20 条审计 PASS，模式 `same_provider`。

标签命中：`{'binance_hot': 381, 'bitfinex_hot': 27, 'bybit_hot': 7, 'coinbase_hot': 226, 'kraken_hot': 117, 'unknown': 4042}`。每窗范围、扫描量、样本量和覆盖率见 eth_sample_metadata.json 的 windows。

12000ms 为模拟延迟；标签仅描述用途，不作为历史已知因子。原始 Wei、区块、receipt、请求/响应及其 SHA-256 保留于被忽略的 data/raw/。

回测参数：`{'execution_mode': 'next_bar_open', 'fast_period': 12, 'fee_currency': 'USDT', 'fee_rate': 0.0004, 'force_close_at_end': False, 'initial_capital': 100000.0, 'numeric_type': 'float64', 'position_mode': 'long_only_full_allocation', 'signal_mode': 'ema_state', 'slippage_rate': 0.0001, 'slow_period': 26, 'warmup_bars': 0}`。

账户：`{'accounting_checks': 'PASS', 'cumulative_fee': 9500.45102724441, 'final_cash': 61817.45934746541, 'final_equity': 61817.45934746541, 'final_position': 0.0, 'trade_count': 316}`。

兼容风险：`{'max_drawdown': 0.4055529917150446, 'sharpe': -0.26078915534145564, 'total_return': -0.3818254065253459, 'volatility': 0.0030581407735767144}`。

小时研究指标：`{'sharpe_hourly_annualized': -1.537592707029373, 'volatility_hourly_annualized': 0.28622629320394116}`。

## 测试与复现

pytest：总数 180，通过 180，失败 0，错误 0，跳过 0。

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

- 50 个交易所地址来自固定版本公开标签及交易所官方说明；排除 DEX、代币、攻击者和慈善地址。标签仍不假定历史可用，分层优先采样不代表全链无偏净流量。

- BTC CSV、EMA/risk 模块及 v05_truth.json 保持修复前的 SHA-256。真值保留最初生成时的配置指纹；本次只变更链上配置，重新计算的全部数值一致。

## 缺陷 1：交易所标签

已核实旧样本 5000 条全部 unknown；原接收方优先逻辑正确，保留该逻辑并把地址表扩充至 50 个。新样本 4800 条中 758 条为已知标签，占 15.79166667%，命中 5 家交易所。OKX 本次未命中，未伪造补标签。

## 缺陷 2：年度时间覆盖

12 个按月锚点、每窗 400 条，实际扫描 6740 块；样本 UTC 从 2025-11-29T01:01:35Z 至 2026-10-29T01:57:11Z，跨度 334.03861111 天。每窗范围、扫描量、样本量和覆盖率均写入元数据；全部事件在 BTC 的首末 close_time 范围内。20 条均匀真实性抽检 PASS（same_provider）。

## 缺陷 3：缓存卫生

Git 原先没有追踪缓存，因此无须 git rm --cached。已清理脚本/测试目录缓存与 scripts.zip 内 48 个缓存条目，保留 ZIP 其余 61 个条目的内容哈希。忽略规则明确覆盖 Python 编译缓存、pytest 缓存、虚拟环境和日志；本地 ZIP 不提交。

## 缺陷 4：SQLite

58 行标准库导出器已实际生成 data/quantlens_w1.sqlite：market_klines_1h 为 8760 行，eth_transfers 为 4800 行，两表均有 t_event_ms 索引。SQLite integrity_check、行数、标签统计、索引列校验全部通过。该工具保持原 CSV 路径和内容不变。

## 本次实际最终验收

- scripts/run_w1.py：退出 0；全链路、禁网客户端重建和七个产物 SHA-256 比较通过。
- python -m pytest -v tests/python：退出 0；180 passed，0 failed，0 errors，0 skipped。
- scripts/run_w1.py --offline：退出 0；全部冻结快照重建、七个产物哈希一致；再次 180 passed。
- scripts/export_sqlite.py：退出 0；8760 / 4800 行，索引与完整性通过。
- 四个受保护文件与修复前 Git 提交逐字节相同：BTC CSV、indicators.py、risk.py、v05_truth.json。真值 SHA-256 仍为 4eaa5067ed991f9b09ab34a470b66acb6d6d1da4e8c6bcb259f1bf69240aabfb。
- 初次发布及一次离线重试因 WPS 占用 ETH CSV 而退出 1；用户关闭该 CSV 后，冻结快照重建及发布退出 0，没有重新联网抓取或丢弃失败证据。
- 本报告与修复一起提交，最终 Git 提交及远程核验结果见聊天回执；不在文档中嵌入自身提交 SHA。

| label | 条数 | 占比 |
|---|---:|---:|
| binance_hot | 381 | 7.9375% |
| coinbase_hot | 226 | 4.7083% |
| okx_hot | 0 | 0.0000% |
| kraken_hot | 117 | 2.4375% |
| bybit_hot | 7 | 0.1458% |
| bitfinex_hot | 27 | 0.5625% |
| unknown | 4042 | 84.2083% |
