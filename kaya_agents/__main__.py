"""CLI: python -m kaya_agents level ... | comply ..."""
import argparse
import sys

from .service import run_compliance, run_level_bids


def main() -> None:
    parser = argparse.ArgumentParser(prog="kaya_agents")
    sub = parser.add_subparsers(dest="command", required=True)
    level = sub.add_parser("level", help="level vendor bids")
    level.add_argument("--scope", required=True)
    level.add_argument("--plugs")
    level.add_argument("bids", nargs="+")
    comply = sub.add_parser("comply", help="check a submittal against a spec")
    comply.add_argument("--spec", required=True)
    comply.add_argument("--submittal", required=True)
    args = parser.parse_args()
    try:
        if args.command == "level":
            result = run_level_bids(args.scope, args.bids, args.plugs)
        else:
            result = run_compliance(args.spec, args.submittal)
    except (ValueError, RuntimeError) as exc:
        sys.exit(f"Error: {exc}")
    print(result.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
