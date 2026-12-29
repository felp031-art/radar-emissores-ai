import argparse
from pathlib import Path

from pipeline.build import DEFAULT_CACHE, DEFAULT_DB, build


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Monta a base do Radar de Emissores com o IF.data do Banco Central.")
    parser.add_argument("--quarters", type=int, default=8)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args(argv)
    if args.quarters < 4 or args.quarters > 12:
        parser.error("--quarters precisa ficar entre 4 e 12")
    build(args.quarters, args.db, args.cache, args.refresh)


if __name__ == "__main__":
    main()
