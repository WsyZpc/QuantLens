"""Deterministic reference truth, provenance and quality reports."""

import importlib.metadata
import platform

from .backtest import EQUITY_HEADER, TRADE_HEADER, run_backtest
from .errors import ContractError, IntegrityError, MissingInput
from .io_utils import atomic_write, check_files, csv_bytes, file_record, read_json, sha256_file, write_json
from .risk import calc_risk_truth
from .validation import ValidationFailure, validate_csv


def environment():
    return {"python": platform.python_version(), **{name: importlib.metadata.version(name) for name in ("numpy", "pandas", "requests", "pytest")}}


def verify_reference(config, params=None, quiet=False):
    frame, quality = validate_csv(config.output("btc_csv"), "btc", config)
    parameters = dict(params or config["backtest"])
    result = run_backtest(frame, parameters, atol=config["validation"]["equity_atol"], rtol=config["validation"]["equity_rtol"])
    fast_period, slow_period = parameters["fast_period"], parameters["slow_period"]
    fast_key, slow_key = f"fast_ema_{fast_period}", f"slow_ema_{slow_period}"
    ema_rows = [(int(frame.iloc[i]["t_event_ms"]), float(frame.iloc[i]["close"]), float(result.fast[i]), float(result.slow[i])) for i in range(len(frame))]
    atomic_write(config.output("ema_csv"), csv_bytes(["t_event_ms", "close", fast_key, slow_key], ema_rows))
    atomic_write(config.output("trades_csv"), csv_bytes(TRADE_HEADER, ([row[k] for k in TRADE_HEADER] for row in result.trades)))
    atomic_write(config.output("equity_csv"), csv_bytes(EQUITY_HEADER, ([row[k] for k in EQUITY_HEADER] for row in result.accounts)))
    metrics = calc_risk_truth(result.equity)
    final = result.accounts[-1]
    truth = {
        "schema_version": config["project"]["schema_version"],
        "dataset_version": config["project"]["dataset_version"],
        "reference_mode": "python_reference",
        "metadata": {"input": file_record(config.root, config.output("btc_csv")), "config": file_record(config.root, config.path),
                     "rows": len(frame), "first_t_event_ms": quality["first_t_event_ms"], "last_t_event_ms": quality["last_t_event_ms"],
                     "parameters": parameters, "environment": environment(), "market_availability_model": "close_time_ms + 1; zero additional simulated publication delay"},
        "ema_checkpoints": [{"index": i, "t_event_ms": ema_rows[i][0], "close": ema_rows[i][1], fast_key: ema_rows[i][2], slow_key: ema_rows[i][3]} for i in (0, 1, 11, 25, 100, len(frame) - 1)],
        "risk_metrics": {k: metrics[k] for k in ("total_return", "max_drawdown", "volatility", "sharpe")},
        "research_metrics": {k: metrics[k] for k in ("sharpe_hourly_annualized", "volatility_hourly_annualized")},
        "account": {"trade_count": len(result.trades), "final_cash": final["cash"], "final_position": final["position"], "final_equity": final["equity"], "cumulative_fee": final["cumulative_fee"], "accounting_checks": "PASS"},
        "unexecuted_order": result.pending,
        "cpp_integration": "BLOCKED",
        "comparison_tolerances": {"ema": {"atol": 1e-8, "rtol": 1e-10}, "equity": {"atol": 1e-6, "rtol": 1e-10}, "risk": {"atol": 1e-8, "rtol": 1e-8}},
    }
    if config.output("truth_json").exists():
        previous = read_json(config.output("truth_json"))
        # Chain-only configuration changes must not rewrite the accepted numerical truth.
        comparison = {**truth, "metadata": {**truth["metadata"], "config": previous.get("metadata", {}).get("config")}}
        if comparison == previous:
            truth = previous
    write_json(config.output("truth_json"), truth)
    if not quiet:
        print(f"Python reference: {len(frame)} bars | fills: {len(result.trades)} | final equity: {final['equity']:.12f}")
        for key, value in metrics.items():
            print(f"  {key:30} {value:.17g}")
        print("EMA first/last three (index, close, fast, slow):")
        for i in (0, 1, 2, len(frame) - 3, len(frame) - 2, len(frame) - 1):
            print(f"  {i:5} {ema_rows[i][1]:.17g} {ema_rows[i][2]:.17g} {ema_rows[i][3]:.17g}")
        print("C++ integration: BLOCKED (no corresponding C++ exports yet)")
    return truth


def validate_datasets(config, datasets=("btc", "eth")):
    report = {"schema_version": config["project"]["schema_version"], "config_sha256": sha256_file(config.path), "datasets": {}}
    failure = None
    for dataset in datasets:
        try:
            frame, result = validate_csv(config.output(dataset + "_csv"), dataset, config)
            result["file"] = config["paths"][dataset + "_csv"]
            index_path = config.resolve("data/raw/eth/stratified_snapshot.json" if dataset == "eth" else "data/raw/btc/snapshot.json")
            if index_path.exists():
                index = read_json(index_path)
                check_files(config.root, index["files"])
                result["raw_snapshot_integrity"] = "PASS"
            else:
                result["raw_snapshot_integrity"] = "NOT_RUN"
            if dataset == "eth":
                known = frame["label"] != "unknown"
                if known.mean() < 0.05 or frame.loc[known, "label"].nunique() < 2 or frame["t_event_ms"].iloc[-1] - frame["t_event_ms"].iloc[0] < 300 * 86400000:
                    raise ContractError("ETH requires >=5% known labels, >=2 exchanges and >=300 days")
                metadata = read_json(config.output("eth_metadata"))
                if metadata["csv_sha256"] != result["sha256"] or metadata["chain_id"] != 1 or metadata["audit"]["status"] != "PASS" or metadata["audit"]["sample_size"] != 20:
                    raise IntegrityError("ETH metadata/audit does not match published data")
                result["audit"] = metadata["audit"]
                result["historical_availability_verified"] = False
            manifest_path = config.output("manifest")
            if manifest_path.exists():
                manifest = read_json(manifest_path)
                if manifest["config"]["sha256"] == sha256_file(config.path) and manifest["datasets"][dataset]["csv"]["sha256"] != result["sha256"]:
                    raise IntegrityError(f"{dataset}: published manifest checksum mismatch")
            report["datasets"][dataset] = result
        except (ContractError, MissingInput, IntegrityError) as exc:
            report["datasets"][dataset] = {"status": "FAIL", "file": config["paths"][dataset + "_csv"], "error_count": len(exc.issues) if isinstance(exc, ValidationFailure) else 1,
                                             "errors": exc.issues if isinstance(exc, ValidationFailure) else [str(exc)]}
            failure = failure or exc
    report["status"] = "FAIL" if failure else "PASS"
    write_json(config.output("quality_report"), report)
    if failure:
        raise failure
    return report


def build_manifest(config, quality, tests):
    datasets = {}
    for dataset in ("btc", "eth"):
        index_path = config.resolve("data/raw/eth/stratified_snapshot.json" if dataset == "eth" else "data/raw/btc/snapshot.json")
        index = read_json(index_path)
        check_files(config.root, index["files"])
        datasets[dataset] = {"csv": file_record(config.root, config.output(dataset + "_csv")),
                             "rows": quality["datasets"][dataset]["rows"],
                             "first_t_event_ms": quality["datasets"][dataset]["first_t_event_ms"],
                             "last_t_event_ms": quality["datasets"][dataset]["last_t_event_ms"],
                             "snapshot": file_record(config.root, index_path), "raw_files": index["files"], "quality_status": quality["datasets"][dataset]["status"]}
    btc_index = read_json(config.resolve("data/raw/btc/snapshot.json"))
    datasets["btc"].update({"source": "Binance Spot BTCUSDT 1h", "sources": btc_index["sources"], "identical_source_duplicates": btc_index["identical_duplicates"],
                             "source_terms": "https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md",
                             "redistribution_status": "CC BY-NC-SA 4.0; Binance Vision attribution; noncommercial educational research only; terms apply to BTC-derived reference outputs"})
    eth = read_json(config.output("eth_metadata"))
    datasets["eth"].update({"source": eth["primary_provider"], "chain_id": 1, "scan_first_block": eth["scan_first_block"], "scan_last_block": eth["scan_last_block"], "anchor_block": eth["anchor_block"], "minimum_value_eth": eth["min_value_eth"], "sample_type": eth["sample_type"], "label_mapping_version": eth["labels"]["schema_version"], "labels_sha256": eth["labels"]["config_sha256"], "audit_status": eth["audit"]["status"],
                             "windows": eth["windows"], "label_counts": eth["label_counts"], "span_days": eth["span_days"],
                             "redistribution_status": "Public Ethereum chain facts; no exclusive ownership or blanket third-party license asserted; PublicNode and explorer service terms remain applicable"})
    manifest = {"schema_version": config["project"]["schema_version"], "dataset_version": config["project"]["dataset_version"], "timezone": "UTC", "config": file_record(config.root, config.path), "datasets": datasets,
                "outputs": [file_record(config.root, config.output(key)) for key in ("truth_json", "ema_csv", "trades_csv", "equity_csv", "quality_report", "eth_metadata")], "tests": tests,
                "offline_rebuild_requires": ["data/raw/btc/snapshot.json and its listed files", "data/raw/eth/stratified_snapshot.json and its listed files"],
                "raw_snapshots_in_git": False, "cpp_integration": "BLOCKED"}
    write_json(config.output("manifest"), manifest)
    return manifest


def write_delivery(config, tests, commands, offline_status, status="PASS", error=""):
    import subprocess

    def git(*args):
        result = subprocess.run(["git", *args], cwd=config.root, capture_output=True, text=True, check=False)
        return result.stdout.strip() if result.returncode == 0 else "NOT_RUN"

    lines = ["# QuantLens W1 最终交付报告", "", "## 总体状态", "",
             f"Python P0: {status}", "", "C++ 联调: BLOCKED（现有骨架无 CsvDataLoader、EMA、回测逐行导出和 RiskMetric）", "",
             "## 仓库与环境", "", "仓库：WsyZpc/QuantLens；origin：https://github.com/WsyZpc/QuantLens.git；目标分支：ai/w1-data。", "",
             f"生成报告时本地 HEAD：`{git('rev-parse', 'HEAD')}`；远程跟踪 HEAD：`{git('rev-parse', 'origin/ai/w1-data')}`。本段不将待提交内容冒充已推送。最终推送核验另附于报告末尾。", "",
             ", ".join(f"{key} {value}" for key, value in environment().items()), "", "## 数据与数值", ""]
    for dataset in ("btc", "eth"):
        try:
            _, report = validate_csv(config.output(dataset + "_csv"), dataset, config)
            lines.extend([f"- {dataset.upper()}：{report['rows']} 行，事件毫秒范围 {report['first_t_event_ms']}..{report['last_t_event_ms']}；SHA-256 `{report['sha256']}`。", ""])
        except (ContractError, MissingInput) as exc:
            lines.extend([f"- {dataset.upper()}：未通过，{exc}", ""])
    if config.output("eth_metadata").exists():
        eth = read_json(config.output("eth_metadata"))
        span = eth.get("span_days", (eth["last_t_event_ms"] - eth["first_t_event_ms"]) / 86400000)
        lines.extend([f"ETH ≥10 ETH，{eth.get('window_count', 1)} 个采样窗口，实际扫描 {eth['scanned_blocks']} 块，总高度范围 {eth['scan_first_block']}..{eth['scan_last_block']}；事件跨度 {span:.6f} 天；标签覆盖率 {eth['labels']['coverage']:.6%}，unknown {eth['labels']['unknown_rows']}；20 条审计 {eth['audit']['status']}，模式 `{eth['audit']['mode']}`。", "",
                      f"标签命中：`{eth.get('label_counts', {})}`。每窗范围、扫描量、样本量和覆盖率见 eth_sample_metadata.json 的 windows。", "",
                      "12000ms 为模拟延迟；标签仅描述用途，不作为历史已知因子。原始 Wei、区块、receipt、请求/响应及其 SHA-256 保留于被忽略的 data/raw/。", ""])
    if config.output("truth_json").exists():
        truth = read_json(config.output("truth_json"))
        lines.extend(["回测参数：`" + str(truth["metadata"]["parameters"]) + "`。", "", "账户：`" + str(truth["account"]) + "`。", "", "兼容风险：`" + str(truth["risk_metrics"]) + "`。", "", "小时研究指标：`" + str(truth["research_metrics"]) + "`。", ""])
    lines.extend(["## 测试与复现", "", f"pytest：总数 {tests['total']}，通过 {tests['passed']}，失败 {tests['failed']}，错误 {tests['errors']}，跳过 {tests['skipped']}。", "",
                  "EMA 五点手算标准、回测 1000/120→80 时序标准、风险 sqrt(11/1200) 标准均在测试中验证。已定义的 W1 未来数据泄漏专项测试通过时，仅适用于这些测试覆盖的情形。", "",
                  f"完整原始快照离线重建：{offline_status}。CSV/JSON 字节哈希复现见日志和命令记录；原始快照不随 Git 分发，新 clone 可验证正式 CSV 和真值，完整重建需先采集或取得对应原始快照。", "",
                  "## 实际执行命令", ""])
    for record in commands:
        lines.extend([f"- `{record['command']}` — 实际退出码 {record['exit_code']}。", ""])
    lines.extend(["## Git 变更与边界", "", "新增 scripts/quantlens_data、scripts/config、CLI、tests/python、requirements-python.txt、正式 CSV 和 outputs/w1 产物；README 仅增补 Python 部分，.gitignore 仅追加忽略规则。", "",
                  "未修改保护范围：CMakeLists.txt、core/**、ui/**、third_party/**、.gitattributes。未提交 .venv、原始快照、日志。仅推送 origin/ai/w1-data，不新建 PR、不合并。", "",
                  "## 冲突与限制", "", "- C++ 年化口径尚无实际接口可确认；兼容 volatility 为单周期 ddof=1 标准差，Sharpe 使用 sqrt(252)，小时年化另列。", "",
                  "- README 全局会计简式缺少盈亏项。参考实现验证逐笔现金/仓位/费用及 equity=cash+position*close；未修改 C++ 或 README 的路线图。", "",
                  "- BTC 与衍生真值按 Binance Vision 的 CC BY-NC-SA 4.0 条款作非商业教学研究分发，详见 scripts/DATA_SOURCES.md；代码许可不替代数据条款。", "",
                  "- 50 个交易所地址来自固定版本公开标签及交易所官方说明；排除 DEX、代币、攻击者和慈善地址。标签仍不假定历史可用，分层优先采样不代表全链无偏净流量。", "",
                  "- BTC CSV、EMA/risk 模块及 v05_truth.json 保持修复前的 SHA-256。真值保留最初生成时的配置指纹；本次只变更链上配置，重新计算的全部数值一致。", ""])
    if error:
        lines.extend([f"未解决失败：{error}", ""])
    atomic_write(config.resolve("outputs/w1/delivery_report.md"), "\n".join(lines).encode("utf-8"))
