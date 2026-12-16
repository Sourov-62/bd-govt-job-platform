"""Backend command entry point for BD Govt Job Tracker."""
import argparse
import logging
import time

from seed_sources import seed_sources
from source_registry import OFFICIAL_SOURCES
from source_scanner import SourceScanError, scan_source
from teletalk_adapter import TeletalkAPIError, fetch_teletalk_records
from teletalk_notice_adapter import build_notice_candidates
from teletalk_pdf import TeletalkPDFError, validate_teletalk_pdf


def main() -> None:
    parser = argparse.ArgumentParser(description="BD Govt Job Tracker backend utilities")
    parser.add_argument(
        "command",
        choices=["seed-sources", "scan-sources", "scan-teletalk", "validate-teletalk-pdfs"],
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    if args.command == "seed-sources":
        count = seed_sources()
        logging.info("Source registry ready: %s source records processed.", count)

    elif args.command in ("scan-teletalk", "validate-teletalk-pdfs"):
        try:
            result = fetch_teletalk_records()
            notice_candidates = build_notice_candidates(result.notices)
            logging.info(
                "Teletalk jobs: %s reported; %s received; %s candidates built.",
                result.job_count_reported,
                result.job_records_received,
                len(result.candidates),
            )
            logging.info(
                "Teletalk notices: %s reported; %s received; %s candidates built.",
                result.notice_count_reported,
                len(result.notices),
                len(notice_candidates),
            )

            if args.command == "scan-teletalk":
                for notice in notice_candidates[:5]:
                    logging.info(
                        "[notice:%s] %s | type=%s | date=%s | pdf=%s",
                        notice.externalNoticeId,
                        notice.title,
                        notice.noticeType.value,
                        notice.noticeDate,
                        notice.pdfUrl,
                    )
                for candidate in result.candidates[:10]:
                    logging.info(
                        "[%s] %s | %s | deadline=%s | vacancies=%s",
                        candidate.sourceId,
                        candidate.organization,
                        candidate.postTitle,
                        candidate.applyDeadline,
                        candidate.vacancies,
                    )
                if result.skipped_candidates:
                    logging.warning("Skipped %s invalid candidates.", len(result.skipped_candidates))
                logging.info("Read-only scan complete. No Firestore writes performed.")

            else:
                checked = 0
                valid = 0
                skipped = 0
                for notice in notice_candidates:
                    if not notice.pdfUrl:
                        skipped += 1
                        logging.warning("[notice:%s] No safe PDF URL; skipped.", notice.externalNoticeId)
                        continue
                    checked += 1
                    try:
                        pdf = validate_teletalk_pdf(str(notice.pdfUrl))
                        valid += 1
                        logging.info(
                            "[notice:%s] PDF OK | bytes=%s | sha256=%s | url=%s",
                            notice.externalNoticeId,
                            pdf.size_bytes,
                            pdf.sha256,
                            pdf.url,
                        )
                    except TeletalkPDFError as exc:
                        logging.warning("[notice:%s] PDF validation failed: %s", notice.externalNoticeId, exc)
                    time.sleep(0.25)
                logging.info(
                    "PDF validation summary: %s checked; %s valid; %s failed; %s skipped. No Firestore writes performed.",
                    checked,
                    valid,
                    checked - valid,
                    skipped,
                )

        except TeletalkAPIError as exc:
            logging.error("Teletalk API scan failed: %s", exc)

    elif args.command == "scan-sources":
        total = 0
        for source in OFFICIAL_SOURCES:
            if not source.get("enabled"):
                continue
            try:
                documents = scan_source(source)
                total += len(documents)
                for document in documents:
                    logging.info(
                        "[%s] %s | %s | %s",
                        document.source_id,
                        document.document_type,
                        document.title,
                        document.url,
                    )
            except SourceScanError as exc:
                logging.error("Source scan failed for %s: %s", source["id"], exc)
        logging.info(
            "Discovery complete: %s unique notice links found. No Firestore writes performed.",
            total,
        )


if __name__ == "__main__":
    main()
