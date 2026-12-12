"""Backend command entry point for BD Govt Job Tracker."""
import argparse
import logging

from seed_sources import seed_sources
from source_registry import OFFICIAL_SOURCES
from source_scanner import SourceScanError, scan_source


def main() -> None:
    parser = argparse.ArgumentParser(description="BD Govt Job Tracker backend utilities")
    parser.add_argument("command", choices=["seed-sources", "scan-sources"])
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    if args.command == "seed-sources":
        count = seed_sources()
        logging.info("Source registry ready: %s source records processed.", count)
    elif args.command == "scan-sources":
        total = 0
        for source in OFFICIAL_SOURCES:
            if not source.get("enabled"):
                continue
            try:
                documents = scan_source(source)
                total += len(documents)
                for document in documents:
                    logging.info("[%s] %s | %s | %s", document.source_id, document.document_type, document.title, document.url)
            except SourceScanError as exc:
                logging.error("Source scan failed for %s: %s", source["id"], exc)
        logging.info("Discovery complete: %s unique notice links found. No Firestore writes performed.", total)


if __name__ == "__main__":
    main()
