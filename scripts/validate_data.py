"""Validate byte/schema/numeric/time/provenance contracts independently."""

from quantlens_data.cli import execute, parser, setup
from quantlens_data.reporting import validate_datasets


def main():
    options = parser(__doc__)
    options.add_argument("--dataset", choices=("btc", "eth", "all"), default="all")
    args = options.parse_args()
    config = setup(args)
    datasets = ("btc", "eth") if args.dataset == "all" else (args.dataset,)
    report = validate_datasets(config, datasets)
    for dataset, item in report["datasets"].items():
        print(f"{dataset.upper()} {item['status']}: {item['rows']} rows; SHA-256 {item['sha256']}")


if __name__ == "__main__":
    raise SystemExit(execute(main))
