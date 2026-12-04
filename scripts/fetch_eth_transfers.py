"""Collect/rebuild finalized, receipt-verified native Ethereum transfers >=10 ETH."""

from quantlens_data.cli import execute, parser, setup
from quantlens_data.http_client import HttpClient
from quantlens_data.onchain import fetch_eth


def main():
    args = parser(__doc__, offline=True).parse_args()
    config = setup(args)
    client = HttpClient(config["http"], offline=args.offline)
    try:
        result = fetch_eth(config, client)
        print(f"ETH PASS: {result['exported_rows']} rows; 20 audits PASS ({result['audit']['mode']}); SHA-256 {result['csv_sha256']}")
    finally:
        client.close()


if __name__ == "__main__":
    raise SystemExit(execute(main))
