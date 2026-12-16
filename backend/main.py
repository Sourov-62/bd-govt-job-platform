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
from teletalk_pdf_text import TeletalkPDFExtractionError, extract_teletalk_pdf_text
from notice_metadata_extractor import extract_notice_metadata
from teletalk_pdf_font_diagnostic import (
    TeletalkPDFFontDiagnosticError,
    diagnose_teletalk_pdf_fonts,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="BD Govt Job Tracker backend utilities")
    parser.add_argument(
        "command",
        choices=[
            "seed-sources",
            "scan-sources",
            "scan-teletalk",
            "validate-teletalk-pdfs",
            "extract-teletalk-notices",
            "extract-teletalk-metadata",
            "diagnose-teletalk-pdf-fonts",
        ],
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    if args.command == "seed-sources":
        count = seed_sources()
        logging.info("Source registry ready: %s source records processed.", count)

    elif args.command in ("scan-teletalk", "validate-teletalk-pdfs", "extract-teletalk-notices", "extract-teletalk-metadata", "diagnose-teletalk-pdf-fonts"):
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
                        "[notice:%s] %s | type=%s | date=%s | attachment_type=%s | attachment=%s",
                        notice.externalNoticeId,
                        notice.title,
                        notice.noticeType.value,
                        notice.noticeDate,
                        notice.attachmentType,
                        notice.attachmentUrl,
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

            elif args.command == "validate-teletalk-pdfs":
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

            elif args.command == "extract-teletalk-notices":
                processed = 0
                text_pages = 0
                likely_scanned = 0
                failed = 0
                for notice in notice_candidates:
                    if not notice.pdfUrl:
                        logging.warning("[notice:%s] No safe PDF URL; skipped.", notice.externalNoticeId)
                        continue
                    try:
                        pdf = validate_teletalk_pdf(str(notice.pdfUrl))
                        extracted = extract_teletalk_pdf_text(pdf)
                        processed += 1
                        text_pages += extracted.pages_with_text
                        if extracted.is_likely_scanned:
                            likely_scanned += 1
                        logging.info(
                            "[notice:%s] pages=%s | text_pages=%s | likely_scanned=%s | text_quality=%s | bangla_chars=%s | replacement_chars=%s | suspicious_ratio=%.4f | ocr_status=%s | sha256=%s",
                            notice.externalNoticeId,
                            extracted.page_count,
                            extracted.pages_with_text,
                            extracted.is_likely_scanned,
                            extracted.text_quality,
                            extracted.bangla_char_count,
                            extracted.replacement_char_count,
                            extracted.suspicious_char_ratio,
                            extracted.ocr_status,
                            pdf.sha256,
                        )
                        preview = extracted.text[:1200].strip()
                        if preview:
                            logging.info("[notice:%s] TEXT PREVIEW BEGIN\n%s\nTEXT PREVIEW END", notice.externalNoticeId, preview)
                        else:
                            logging.info("[notice:%s] No selectable text found after OCR fallback.", notice.externalNoticeId)
                    except (TeletalkPDFError, TeletalkPDFExtractionError) as exc:
                        failed += 1
                        logging.warning("[notice:%s] Extraction failed: %s", notice.externalNoticeId, exc)
                    time.sleep(0.25)
                logging.info(
                    "Text extraction summary: %s processed; %s failed; %s likely scanned/image-only; %s pages contained selectable text. No Firestore writes performed.",
                    processed,
                    failed,
                    likely_scanned,
                    text_pages,
                )

            elif args.command == "diagnose-teletalk-pdf-fonts":
                inspected = 0
                failed = 0
                limit = 5
                for notice in notice_candidates:
                    if notice.attachmentType != "pdf" or not notice.pdfUrl:
                        continue
                    if inspected >= limit:
                        break
                    try:
                        pdf = validate_teletalk_pdf(str(notice.pdfUrl))
                        extracted = extract_teletalk_pdf_text(pdf)
                        diagnostic = diagnose_teletalk_pdf_fonts(pdf)
                        inspected += 1
                        logging.info(
                            "[notice:%s] text_quality=%s | bangla_chars=%s | pages=%s | fonts=%s | sha256=%s",
                            notice.externalNoticeId,
                            extracted.text_quality,
                            extracted.bangla_char_count,
                            diagnostic.page_count,
                            len(diagnostic.fonts),
                            pdf.sha256,
                        )
                        for font in diagnostic.fonts:
                            logging.info(
                                "  page=%s | resource=%s | base_font=%s | subtype=%s | encoding=%s | base_encoding=%s | differences=%s | ToUnicode=%s | embedded=%s | embedded_bytes=%s | cmap_codepoints=%s | names=%s | note=%s",
                                font.page_number,
                                font.resource_name,
                                font.base_font,
                                font.subtype,
                                font.encoding,
                                font.base_encoding,
                                font.differences_count,
                                font.has_to_unicode_map,
                                font.embedded_font_kind,
                                font.embedded_font_bytes,
                                font.embedded_cmap_codepoints,
                                font.embedded_font_names,
                                font.inspection_note,
                            )
                        for note in diagnostic.notes:
                            logging.info("  diagnostic_note=%s", note)
                    except (TeletalkPDFError, TeletalkPDFExtractionError, TeletalkPDFFontDiagnosticError) as exc:
                        failed += 1
                        logging.warning("[notice:%s] Font diagnostic failed: %s", notice.externalNoticeId, exc)
                    time.sleep(0.25)
                logging.info(
                    "Font diagnostic summary: %s PDFs inspected; %s failed; maximum=%s. Read-only; no Firestore writes performed.",
                    inspected,
                    failed,
                    limit,
                )

            elif args.command == "extract-teletalk-metadata":
                processed = 0
                failed = 0
                image_only = 0
                skipped = 0
                for notice in notice_candidates:
                    if notice.attachmentType == "image":
                        image_only += 1
                        logging.info(
                            "[notice:%s] Image attachment detected; retained for admin review; OCR not attempted | url=%s",
                            notice.externalNoticeId,
                            notice.attachmentUrl,
                        )
                        continue
                    if notice.attachmentType != "pdf" or not notice.pdfUrl:
                        skipped += 1
                        logging.info(
                            "[notice:%s] No supported PDF attachment; skipped | attachment_type=%s",
                            notice.externalNoticeId,
                            notice.attachmentType,
                        )
                        continue
                    try:
                        pdf = validate_teletalk_pdf(str(notice.pdfUrl))
                        extracted = extract_teletalk_pdf_text(pdf)
                        metadata = extract_notice_metadata(extracted.text)
                        processed += 1
                        logging.info(
                            "[notice:%s] text_quality=%s | bangla_chars=%s | replacement_chars=%s | suspicious_ratio=%.4f | ocr_status=%s | title=%s (confidence=%.2f) | organization=%s (confidence=%.2f) | type=%s (confidence=%.2f) | publication_date=%s | exam_date=%s | sha256=%s",
                            notice.externalNoticeId,
                            extracted.text_quality,
                            extracted.bangla_char_count,
                            extracted.replacement_char_count,
                            extracted.suspicious_char_ratio,
                            extracted.ocr_status,
                            metadata.title,
                            metadata.title_confidence,
                            metadata.organization,
                            metadata.organization_confidence,
                            metadata.notice_type.value,
                            metadata.classification_confidence,
                            metadata.publication_date,
                            metadata.exam_date,
                            pdf.sha256,
                        )
                    except (TeletalkPDFError, TeletalkPDFExtractionError) as exc:
                        failed += 1
                        logging.warning("[notice:%s] Metadata extraction failed: %s", notice.externalNoticeId, exc)
                    time.sleep(0.25)
                logging.info(
                    "Metadata extraction summary: %s PDFs processed; %s failed; %s image attachments retained for admin review; %s unsupported/missing attachments skipped. No Firestore writes performed.",
                    processed,
                    failed,
                    image_only,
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
