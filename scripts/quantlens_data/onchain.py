"""Finalized Ethereum mainnet external transfers with receipt and audit evidence."""

from decimal import Decimal, localcontext
import logging
import re

from .config import utc_ms
from .errors import ContractError, IntegrityError, MissingInput, SourceError
from .io_utils import atomic_write, check_files, csv_bytes, file_record, json_bytes, native_path, read_json, sha256_bytes, sha256_file, write_json
from .validation import ADDRESS, ETH_HEADER, LABELS, TX_HASH, validate_csv

LOG = logging.getLogger(__name__)
WEI = 10**18


class RpcError(SourceError):
    def __init__(self, message, transient=False):
        super().__init__(message)
        self.transient = transient


def quantity(raw):
    if not isinstance(raw, str) or re.fullmatch(r"0x[0-9a-fA-F]+", raw) is None:
        raise ContractError(f"Invalid RPC quantity: {raw!r}")
    return int(raw, 16)


def wei_to_eth(value):
    if type(value) is not int or not 0 <= value < 2**256:
        raise ContractError("Wei must be an unsigned 256-bit integer")
    with localcontext() as context:
        context.prec = 100
        return format(Decimal(value) / Decimal(WEI), "f")


def match_batch(request, response):
    if not isinstance(response, list):
        raise RpcError("RPC batch did not return an array")
    expected = {r["id"] for r in request}
    replies = {}
    for row in response:
        if not isinstance(row, dict) or type(row.get("id")) is not int or row["id"] not in expected or row["id"] in replies or row.get("jsonrpc") != "2.0":
            raise RpcError("Unexpected, missing or duplicate RPC response id")
        if "error" in row:
            code = row["error"].get("code") if isinstance(row["error"], dict) else None
            raise RpcError(f"RPC error {row['error']}", transient=code in {-32005, -32002, -32603})
        if "result" not in row:
            raise RpcError("RPC response missing result")
        replies[row["id"]] = row["result"]
    if set(replies) != expected:
        raise RpcError("RPC response id set does not match request")
    return [replies[row["id"]] for row in request]


class RpcSource:
    def __init__(self, config, client, url):
        self.config, self.client, self.url = config, client, url
        self.files = {}

    def batch(self, calls):
        if not calls or len(calls) > self.config["onchain"]["sources"]["rpc_batch_size"]:
            raise ContractError("RPC batch must contain 1..20 calls")
        request = [{"jsonrpc": "2.0", "id": i + 1, "method": method, "params": params} for i, (method, params) in enumerate(calls)]
        key = sha256_bytes(json_bytes({"url": self.url, "request": request}))
        path = native_path(self.config.resolve(f"data/raw/eth/calls/{key}.json"))
        checksum_path = path.with_suffix(".sha256")
        if path.exists():
            if not checksum_path.exists() or checksum_path.read_text(encoding="ascii").strip() != sha256_file(path):
                raise IntegrityError(f"RPC snapshot checksum mismatch: {path.name}")
            envelope = read_json(path)
            if envelope["url"] != self.url or envelope["request"] != request:
                raise IntegrityError("RPC cached request mismatch")
            response = envelope["response"]
        else:
            if self.client.offline:
                raise MissingInput(f"Offline RPC response missing: {path.name}")
            for attempt in range(self.config["http"]["max_attempts"]):
                try:
                    response = self.client.post_json(self.url, request)
                    values = match_batch(request, response)
                    if any(value is None for value in values):
                        raise RpcError("RPC returned null historical data", transient=True)
                    break
                except RpcError as exc:
                    if not exc.transient or attempt + 1 == self.config["http"]["max_attempts"]:
                        raise
                    self.client.sleep(self.config["http"]["retry_base_seconds"] * 2**attempt)
            # Invalid/error/null payloads are never frozen as a successful response.
            payload = json_bytes({"url": self.url, "request": request, "response": response})
            atomic_write(path, payload, immutable=True)
            atomic_write(checksum_path, (sha256_bytes(payload) + "\n").encode("ascii"), immutable=True)
        result = match_batch(request, response)
        for file in (path, checksum_path):
            record = file_record(self.config.root, file)
            self.files[record["path"]] = record
        return result

    def call(self, method, params):
        return self.batch([(method, params)])[0]

    def many(self, calls):
        size = self.config["onchain"]["sources"]["rpc_batch_size"]
        result = []
        for i in range(0, len(calls), size):
            result.extend(self.batch(calls[i:i + size]))
        return result


def validate_block(block, expected_number=None, full=False):
    if not isinstance(block, dict):
        raise SourceError("Missing historical block")
    for key in ("hash", "parentHash"):
        if TX_HASH.fullmatch(str(block.get(key, "")).lower()) is None:
            raise ContractError(f"Invalid block {key}")
    number, timestamp = quantity(block.get("number")), quantity(block.get("timestamp"))
    if expected_number is not None and number != expected_number:
        raise ContractError("RPC returned wrong block height")
    if full and (not isinstance(block.get("transactions"), list) or any(not isinstance(tx, dict) for tx in block["transactions"])):
        raise ContractError("RPC did not return full transactions")
    return number, timestamp


def probe_rpc(rpc):
    chain_id, finalized = rpc.batch([("eth_chainId", []), ("eth_getBlockByNumber", ["finalized", False])])
    if quantity(chain_id) != 1:
        raise ContractError("RPC is not Ethereum mainnet (chain_id=1)")
    validate_block(finalized)
    return {"chain_id": 1, "finalized_number": quantity(finalized["number"]), "finalized_hash": finalized["hash"].lower(), "finalized_timestamp": quantity(finalized["timestamp"])}


def locate_anchor(rpc, end_ms, probe):
    low, high = 0, probe["finalized_number"]
    while low < high:
        middle = (low + high + 1) // 2
        block = rpc.call("eth_getBlockByNumber", [hex(middle), False])
        _, stamp = validate_block(block, middle)
        if stamp * 1000 < end_ms:
            low = middle
        else:
            high = middle - 1
    anchor = rpc.call("eth_getBlockByNumber", [hex(low), False])
    _, timestamp = validate_block(anchor, low)
    if timestamp * 1000 >= end_ms:
        raise ContractError("No finalized anchor before end boundary")
    if low < probe["finalized_number"]:
        following = rpc.call("eth_getBlockByNumber", [hex(low + 1), False])
        _, next_timestamp = validate_block(following, low + 1)
        if next_timestamp * 1000 < end_ms or following["parentHash"].lower() != anchor["hash"].lower():
            raise ContractError("Anchor is not the final block before end boundary")
    return {"number": low, "hash": anchor["hash"].lower(), "timestamp": timestamp}


def load_labels(config):
    path = config.resolve("scripts/config/exchange_labels.json")
    document = read_json(path)
    if document.get("schema_version") != "1.0" or not isinstance(document.get("addresses"), dict):
        raise ContractError("Invalid address label configuration")
    result = {}
    for address, item in document["addresses"].items():
        if ADDRESS.fullmatch(address) is None or item.get("address") != address or item.get("label") not in LABELS - {"unknown"}:
            raise ContractError("Invalid address label record")
        if not item.get("source_url", "").startswith("https://"):
            raise ContractError("Label lacks verifiable source URL")
        utc_ms(item.get("observed_at_utc"))
        utc_ms(item.get("valid_from_utc"))
        result[address] = item
    return document, result


def assign_label(sender, recipient, labels):
    return labels.get(recipient, labels.get(sender, {"label": "unknown"}))["label"]


def label_visible(item, decision_time_ms, historical_availability_verified=False):
    return historical_availability_verified and utc_ms(item["observed_at_utc"]) <= decision_time_ms and utc_ms(item["valid_from_utc"]) <= decision_time_ms


def candidate(block, tx):
    value = quantity(tx.get("value"))
    if value < 10 * WEI or tx.get("to") is None:
        return False
    for key in ("from", "to"):
        if not isinstance(tx.get(key), str) or ADDRESS.fullmatch(tx[key].lower()) is None:
            raise ContractError("Malformed transaction address")
    if TX_HASH.fullmatch(str(tx.get("hash", "")).lower()) is None or tx.get("blockHash", "").lower() != block["hash"].lower() or quantity(tx.get("blockNumber")) != quantity(block["number"]):
        raise ContractError("Transaction/block identity mismatch")
    return True


def canonical_transfer(block, tx, receipt, labels):
    if not isinstance(receipt, dict):
        raise SourceError("Missing transaction receipt; cannot publish incomplete sample")
    for receipt_key, tx_key in (("transactionHash", "hash"), ("blockHash", "blockHash"), ("blockNumber", "blockNumber"), ("transactionIndex", "transactionIndex")):
        if str(receipt.get(receipt_key, "")).lower() != str(tx.get(tx_key, "")).lower():
            raise ContractError(f"Receipt identity mismatch: {receipt_key}")
    if not candidate(block, tx):
        return None
    status = quantity(receipt.get("status"))
    if status == 0:
        return None
    if status != 1:
        raise ContractError("Invalid receipt status")
    event_time = quantity(block["timestamp"]) * 1000
    sender, recipient = tx["from"].lower(), tx["to"].lower()
    return {"tx_hash": tx["hash"].lower(), "block_num": quantity(block["number"]), "t_event_ms": event_time, "t_avail_ms": event_time + 12000,
            "from_addr": sender, "to_addr": recipient, "value_eth": wei_to_eth(quantity(tx["value"])), "label": assign_label(sender, recipient, labels),
            "value_wei": str(quantity(tx["value"])), "transaction_index": quantity(tx["transactionIndex"]), "block_hash": block["hash"].lower()}


def select_transfers(rows, target=5000, minimum=2000):
    seen = set()
    for row in rows:
        if row["tx_hash"] in seen:
            raise ContractError("Duplicate tx_hash during deterministic scan")
        seen.add(row["tx_hash"])
    if len(rows) < minimum:
        raise ContractError(f"Only {len(rows)} qualified ETH transfers; at least {minimum} required")
    selected = sorted(rows, key=lambda x: (x["block_num"], x["transaction_index"], x["tx_hash"]), reverse=True)[:target]
    return sorted(selected, key=lambda x: (x["t_event_ms"], x["block_num"], x["tx_hash"]))


def audit_transfers(rpc, selected, labels):
    indices = [(i * (len(selected) - 1)) // 19 for i in range(20)]
    checks = []
    for index in indices:
        row = selected[index]
        tx, receipt, block = rpc.batch([("eth_getTransactionByHash", [row["tx_hash"]]), ("eth_getTransactionReceipt", [row["tx_hash"]]), ("eth_getBlockByNumber", [hex(row["block_num"]), False])])
        validate_block(block, row["block_num"])
        if not isinstance(tx, dict) or canonical_transfer(block, tx, receipt, labels) != row:
            raise IntegrityError(f"ETH authenticity audit mismatch at index {index}: {row['tx_hash']}")
        checks.append({"index": index, "tx_hash": row["tx_hash"], "block_num": row["block_num"], "block_hash": row["block_hash"], "value_wei": row["value_wei"], "status": "PASS"})
    return {"status": "PASS", "sample_size": 20, "provider": rpc.url, "checks": checks}


def fetch_eth(config, client):
    settings = config["onchain"]
    start, end = [utc_ms(settings[k]) for k in ("start_utc", "end_utc")]
    directory = config.resolve("data/raw/eth")
    index_path = directory / "snapshot.json"
    label_document, labels = load_labels(config)
    signature = {"settings": settings, "labels_sha256": sha256_file(config.resolve("scripts/config/exchange_labels.json"))}
    frozen, probes, failures, sources = None, {}, {}, {}
    if index_path.exists():
        frozen = read_json(index_path)
        if frozen["signature"] != signature:
            raise IntegrityError("Frozen ETH snapshot configuration/label mismatch")
        check_files(config.root, frozen["files"])
        primary = RpcSource(config, client, frozen["primary_provider"])
        audit_rpc = primary if frozen["audit_provider"] == primary.url else RpcSource(config, client, frozen["audit_provider"])
        sources = {rpc.url: rpc for rpc in (primary, audit_rpc)}
        probes, failures, anchor = frozen["probes"], frozen["provider_failures"], frozen["anchor"]
    else:
        if client.offline:
            raise MissingInput("Offline ETH rebuild requires data/raw/eth/snapshot.json")
        for url in dict.fromkeys((settings["sources"]["rpc_primary"], settings["sources"]["rpc_secondary"])):
            rpc = RpcSource(config, client, url)
            try:
                probe = probe_rpc(rpc)
                sources[url], probes[url] = rpc, probe
            except (SourceError, ContractError) as exc:
                failures[url] = str(exc)
                LOG.warning("RPC unavailable: %s (%s)", url, exc)
        if not sources:
            raise SourceError("No Ethereum mainnet finalized RPC provider available")
        # A provider must also serve the target historical anchor.
        primary, anchor = None, None
        for url, rpc in list(sources.items()):
            try:
                candidate_anchor = locate_anchor(rpc, end, probes[url])
                if primary is None:
                    primary, anchor = rpc, candidate_anchor
                elif candidate_anchor != anchor:
                    raise IntegrityError("Independent RPC providers disagree on finalized historical anchor")
            except (SourceError, ContractError) as exc:
                failures[url] = str(exc)
                del sources[url]
        if primary is None:
            raise SourceError("No RPC provider can serve finalized target history")
        audit_rpc = next((rpc for url, rpc in sources.items() if url != primary.url), primary)
    records, scanned, candidate_count, failed_count = [], 0, 0, 0
    previous_block = None
    reached_start = False
    batch_size = settings["sources"]["rpc_batch_size"]
    while scanned < settings["max_scan_blocks"] and not reached_start:
        count = min(batch_size, settings["max_scan_blocks"] - scanned, anchor["number"] - scanned + 1)
        if count <= 0:
            break
        heights = list(range(anchor["number"] - scanned, anchor["number"] - scanned - count, -1))
        blocks = primary.batch([("eth_getBlockByNumber", [hex(height), True]) for height in heights])
        candidates = []
        for height, block in zip(heights, blocks):
            _, stamp = validate_block(block, height, full=True)
            if previous_block is None and block["hash"].lower() != anchor["hash"]:
                raise IntegrityError("Scanned anchor hash differs from finalized anchor")
            if previous_block is not None and (previous_block["parentHash"].lower() != block["hash"].lower() or quantity(previous_block["timestamp"]) <= stamp):
                raise IntegrityError("Broken historical block ancestry/timestamp order")
            previous_block = block
            if stamp * 1000 < start:
                reached_start = True
                continue
            if stamp * 1000 >= end:
                raise ContractError("Scanned block outside configured event range")
            for index, tx in enumerate(block["transactions"]):
                if candidate(block, tx):
                    if quantity(tx.get("transactionIndex")) != index:
                        raise ContractError("Full block transaction index mismatch")
                    candidates.append((block, tx))
        candidate_count += len(candidates)
        receipts = primary.many([("eth_getTransactionReceipt", [tx["hash"]]) for _, tx in candidates]) if candidates else []
        for (block, tx), receipt in zip(candidates, receipts):
            record = canonical_transfer(block, tx, receipt, labels)
            if record is None:
                failed_count += 1
            else:
                records.append(record)
        scanned += count
        log = LOG.info if scanned % 200 == 0 or len(records) >= settings["target_rows"] else LOG.debug
        log("ETH scanned %d blocks; %d successful transfers >= 10 ETH", scanned, len(records))
        if len(records) >= settings["target_rows"]:
            break
    selected = select_transfers(records, settings["target_rows"], settings["minimum_rows"])
    audit = audit_transfers(audit_rpc, selected, labels)
    audit_mode = "same_provider" if primary.url == audit_rpc.url else "independent_provider"
    audit["mode"] = audit_mode
    payload = csv_bytes(ETH_HEADER, ([row[k] for k in ETH_HEADER] for row in selected))
    atomic_write(directory / "candidate.csv", payload, lambda p: validate_csv(p, "eth", config))
    if frozen is None:
        files = {path: record for rpc in sources.values() for path, record in rpc.files.items()}
        frozen = {"signature": signature, "primary_provider": primary.url, "audit_provider": audit_rpc.url, "probes": probes, "provider_failures": failures, "anchor": anchor, "files": [files[key] for key in sorted(files)]}
        write_json(index_path, frozen, immutable=True)
    known = sum(row["label"] != "unknown" for row in selected)
    metadata = {"schema_version": "1.0", "dataset_version": config["project"]["dataset_version"], "chain_id": 1, "asset": "native ETH external transactions", "min_value_eth": settings["min_value_eth"], "min_value_wei": str(10 * WEI),
                "sample_type": settings["sample_type"], "anchor_block": anchor, "scan_first_block": anchor["number"] - scanned + 1, "scan_last_block": anchor["number"], "scanned_blocks": scanned, "candidate_count": candidate_count, "successful_qualified_count": len(records), "failed_transactions_excluded": failed_count, "exported_rows": len(selected),
                "first_t_event_ms": selected[0]["t_event_ms"], "last_t_event_ms": selected[-1]["t_event_ms"], "confirmation_delay_ms": 12000, "availability_mode": "simulated", "historical_availability_verified": False,
                "labels": {"schema_version": label_document["schema_version"], "config_sha256": signature["labels_sha256"], "known_rows": known, "unknown_rows": len(selected) - known, "coverage": known / len(selected), "historical_availability_verified": False, "usage": "descriptive only; never supplied to historical strategy"},
                "primary_provider": primary.url, "provider_failures": failures, "audit": audit, "csv_sha256": sha256_bytes(payload), "snapshot": file_record(config.root, index_path)}
    # All receipts, consistency checks, audit and temporary CSV validation precede publication.
    atomic_write(config.output("eth_csv"), payload, lambda p: validate_csv(p, "eth", config))
    write_json(config.output("eth_metadata"), metadata)
    return metadata
