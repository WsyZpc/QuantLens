"""Download/rebuild the frozen, checksummed Binance Spot BTCUSDT hourly dataset."""

from quantlens_data.cli import execute, parser, setup
from quantlens_data.http_client import HttpClient
from quantlens_data.market import fetch_btc


def main():
    args = parser(__doc__, offline=True).parse_args()
    config = setup(args)
    client = HttpClient(config["http"], offline=args.offline)
    try:
        result = fetch_btc(config, client)
        print(f"BTC PASS: {result['rows']} rows; SHA-256 {result['sha256']}")
    finally:
        client.close()


if __name__ == "__main__":
    raise SystemExit(execute(main))
