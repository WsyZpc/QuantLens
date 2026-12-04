"""Run the complete W1 pipeline, tests, manifest and delivery report."""

import logging
import subprocess
import sys
import xml.etree.ElementTree as ET

from quantlens_data.cli import execute, parser, setup
from quantlens_data.errors import IntegrityError, TestError, W1Error
from quantlens_data.http_client import HttpClient
from quantlens_data.io_utils import sha256_file
from quantlens_data.market import fetch_btc
from quantlens_data.onchain import fetch_eth
from quantlens_data.reporting import build_manifest, validate_datasets, verify_reference, write_delivery


def run_tests(config):
    path = config.resolve("outputs/w1/logs/pytest.xml")
    path.unlink(missing_ok=True)
    result = subprocess.run([sys.executable, "-m", "pytest", "-v", "tests/python", f"--junitxml={path}"], cwd=config.root, check=False)
    if path.exists():
        suite = ET.parse(path).getroot()
        suites = list(suite.iter("testsuite"))
        counts = {key: sum(int(item.get(key, "0")) for item in suites) for key in ("tests", "failures", "errors", "skipped")}
        summary = {"total": counts["tests"], "passed": counts["tests"] - counts["failures"] - counts["errors"] - counts["skipped"], "failed": counts["failures"], "errors": counts["errors"], "skipped": counts["skipped"]}
    else:
        summary = {"total": 0, "passed": 0, "failed": 0, "errors": 1, "skipped": 0}
    return result.returncode, summary


def artifact_hashes(config):
    return {key: sha256_file(config.output(key)) for key in ("btc_csv", "eth_csv", "truth_json", "ema_csv", "trades_csv", "equity_csv", "eth_metadata") if config.output(key).exists()}


def main():
    args = parser(__doc__, offline=True).parse_args()
    config = setup(args)
    client = HttpClient(config["http"], offline=args.offline)
    before = artifact_hashes(config)
    commands = []
    tests = {"total": 0, "passed": 0, "failed": 0, "errors": 0, "skipped": 0}
    current_stage = ""
    try:
        for current_stage, action in (
            ("fetch_btc_1h.py" + (" --offline" if args.offline else ""), lambda: fetch_btc(config, client)),
            ("verify_v05.py", lambda: verify_reference(config)),
            ("fetch_eth_transfers.py" + (" --offline" if args.offline else ""), lambda: fetch_eth(config, client)),
            ("validate_data.py --dataset all", lambda: validate_datasets(config)),
        ):
            logging.info("Stage: %s", current_stage)
            action()
            commands.append({"command": "[in-process] " + current_stage, "exit_code": 0})
        offline_status = "NOT_RUN"
        if not args.offline:
            current_stage = "offline reconstruction with network-disabled client"
            reference = artifact_hashes(config)
            replay = HttpClient(config["http"], offline=True)
            try:
                fetch_btc(config, replay)
                verify_reference(config, quiet=True)
                fetch_eth(config, replay)
            finally:
                replay.close()
            if artifact_hashes(config) != reference:
                raise IntegrityError("Independent offline reconstruction changed artifact hashes")
            commands.append({"command": "[in-process] offline rebuild of BTC/ETH/reference; network disabled; hashes compared", "exit_code": 0})
            offline_status = "PASS (network-disabled client rebuilt both datasets and reference; all seven artifact hashes matched)"
        quality = validate_datasets(config)
        current_stage = "python -m pytest -v tests/python"
        code, tests = run_tests(config)
        commands.append({"command": current_stage, "exit_code": code})
        if code != 0 or tests["skipped"]:
            raise TestError("Python tests failed or skipped; delivery not PASS")
        after = artifact_hashes(config)
        if args.offline:
            if before and before != after:
                raise IntegrityError("Offline rebuild changed published CSV/reference/metadata hashes")
            offline_status = "PASS (network disabled; frozen snapshots rebuilt and hashes matched)" if before else "PASS (network disabled; rebuilt from frozen snapshots, no prior published hashes)"
        build_manifest(config, quality, tests)
        write_delivery(config, tests, commands, offline_status)
        print(f"W1 Python P0 PASS; {tests['passed']} tests passed, zero skipped; C++ integration BLOCKED")
    except W1Error as exc:
        if not commands or commands[-1]["command"] != current_stage:
            commands.append({"command": "[in-process] " + current_stage, "exit_code": exc.code})
        write_delivery(config, tests, commands, "NOT_RUN", status="BLOCKED" if exc.code in (3, 7) else "FAIL", error=str(exc))
        raise
    finally:
        client.close()


if __name__ == "__main__":
    raise SystemExit(execute(main))
