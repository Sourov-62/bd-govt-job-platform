"""Backend command entry point for BD Govt Job Tracker."""

import argparse
import logging

from seed_sources import seed_sources


def main() -> None:
    parser = argparse.ArgumentParser(description="BD Govt Job Tracker backend utilities")
    parser.add_argument(
        "command",
        choices=["seed-sources"],
        help="The backend task to run.",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    if args.command == "seed-sources":
        count = seed_sources()
        logging.info("Source registry ready: %s source records processed.", count)


if __name__ == "__main__":
    main()
