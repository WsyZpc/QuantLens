"""Clearly synthetic Ethereum structures for offline error-path tests."""

from quantlens_data.onchain import WEI

SENDER = "0x" + "1" * 40
RECIPIENT = "0x" + "2" * 40


def block_hash(height):
    return "0x" + format(height, "064x")


def transaction(height=1000, index=0, value=10 * WEI):
    return {"hash": "0x" + format(height * 10000 + index, "064x"), "blockHash": block_hash(height), "blockNumber": hex(height), "transactionIndex": hex(index), "from": SENDER, "to": RECIPIENT, "value": hex(value)}


def block(height=1000, count=1, end_seconds=1795910400):
    return {"number": hex(height), "hash": block_hash(height), "parentHash": block_hash(height - 1), "timestamp": hex(end_seconds - (1001 - height) * 12), "transactions": [transaction(height, index) for index in range(count)]}


def receipt(tx, status=1):
    return {"transactionHash": tx["hash"], "blockHash": tx["blockHash"], "blockNumber": tx["blockNumber"], "transactionIndex": tx["transactionIndex"], "status": hex(status)}
