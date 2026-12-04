# W1 数据来源与使用说明

## BTC 与数值真值

来源为 [Binance Vision](https://data.binance.vision/) 的 Binance Spot BTCUSDT 1h 官方日/月归档，每个 ZIP 都使用同路径官方 `.CHECKSUM` 验证 SHA-256。完整来源 URL、单位元数据和原始文件哈希保存在 dataset_manifest.json。

[官方 Public Data 说明](https://github.com/binance/binance-public-data#spot) 明确 2025-01-01 起 Spot 归档时间戳使用微秒，REST 默认毫秒。本项目使用整数转换，将 close_time 作为事件时间，选定开盘区间 `[2025-11-29T00:00:00Z, 2026-11-29T00:00:00Z)`，导出六列、UTF-8 无 BOM、LF CSV。没有插值、随机填充、缺失时静默删改或跨交易所替代。

依据核验时的 [Binance Vision Dataset Terms](https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md) v1.0（2026-08-26 更新），本次 BTC 数据及由其生成的 EMA、成交、权益、风险数值，按 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) 用于非商业教学、个人研究与开源评估。来源归属 Binance Vision；本项目执行了字段选择、时间单位转换和参考策略计算。这些数据产物保留相同许可归属；代码的许可不能替代数据条款，商业使用需另行获得权利。

## Ethereum 主网

主要来源是 [PublicNode 公开 RPC](https://ethereum-rpc.publicnode.com)，备用为 [LlamaRPC](https://eth.llamarpc.com)。接口定义依据 [Ethereum JSON-RPC 文档](https://ethereum.org/developers/docs/apis/json-rpc/)。不使用交易账户、API Key、钱包或付费数据服务。

采集 chain_id=1 的 finalized 历史区块、外部原生 ETH 交易和成功 receipt；仅纳入 value_wei≥10×10^18 且 from/to 合法的交易。金额先用整数 Wei 比较，再以至少 100 位 Decimal 上下文转换。ERC-20、NFT、内部调用、失败交易、Pending、合约创建不入样。

修复后的采样使用 12 个按月锚点，二分查找各自的 finalized 历史高度，向后扫描并在窗口内优先保留已知交易所转账，再补充普通大额转账，目标每窗 400 条。总样本 2000–5000 条、跨度至少 300 天、非 unknown 至少 5% 且命中至少两家交易所，事件时间不超出 BTC 首末 close_time。每窗扫描高度、样本量和标签覆盖率保留在 ETH 元数据。该有意优先的样本不代表全链无偏净流量。

12000ms 是模拟可用延迟，不是历史网络到达时间、真实确认时间或 finalized/Reorg 安全保证。已 finalized 区块与模拟 t_avail_ms 是不同概念。

链上事实来源公开可查询；本项目不对全链事实或第三方服务声明独占所有权或一揽子开放许可。使用 RPC 与浏览器服务仍受其各自条款约束。未将 Ethereum 文档的网页许可推定为所有服务数据的许可。

## 地址标签

`scripts/config/exchange_labels.json` 包含 50 个主网公开地址：Coinbase、OKX、Kraken、Bitfinex 各 12 个，另有 Binance 14 和 Bybit 热钱包。48 个编号/热钱包地址从 [eth-labels 固定版本](https://github.com/dawsbot/eth-labels/tree/d9b21aefeded56f7fce7208d6fa173d128526c1b) 的 Etherscan 主网标签提取，原始 CSV SHA-256 为 `859a2b7bf88dde6ae02ca20425d9a5c814542c83da69eca893bab74464764e91`，只接受 chainId=1 和明确的交易所编号/热钱包名称，排除 DEX 路由、代币、攻击者、慈善以及冷钱包类别。地址表逐条保留浏览器与原始数据 URL。

[Binance 14](https://etherscan.io/address/0x28c6c06298d514db089934071355e5743bf21d60) 另有浏览器标签核验；[Bybit 官方钱包说明](https://www.bybit.com/en/help-center/article/Bybit-Wallet-Addresses-Ownership-Explained) 明确列出 Ethereum 地址 `0xf89d7b9c864f589bbf53a82105107622b35eaa40`。`*_hot` 延续 W1 分组命名，对编号归集地址不额外宣称其实际热/冷运维状态。直接自动请求浏览器返回 403，未绕过限制。`observed_at_utc` 为核验日的日粒度 UTC，不是精确观测秒。

接收方标签优先，然后发送方，否则 unknown。当前标签没有历史归属与历史可用性证据，因此所有 `historical_availability_verified` 为 false，标签不会输入历史回测策略。unknown 是有效结果，覆盖率在 ETH 元数据中报告。

标签公开数据遵循其 [MIT 许可](https://github.com/dawsbot/eth-labels/blob/d9b21aefeded56f7fce7208d6fa173d128526c1b/LICENSE)：Copyright (c) 2022 Dawson Botsford。原始 CSV 和许可保存在本地忽略目录 `data/raw/eth/label_sources/`，没有引入外部依赖或新的配置文件。

## 复现及分发

- 两个正式 CSV 与数值/质量产物随指定 Git 分支分发。
- 原始归档、官方 CHECKSUM、RPC JSON 及 SHA-256 留在被忽略的 `data/raw/`；manifest 列出相对路径与哈希。
- 保有对应快照的本地工作区可以完整离线重建。新 clone 不含快照，可校验正式 CSV 和重算参考真值，完整重建前必须采集或取得对应快照。
- 原始快照冻结后不静默覆盖；缺失或哈希不符返回失败，不使用虚假数据补足。
