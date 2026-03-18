from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from dateutil import parser as date_parser

from src.domain.services.interfaces import OcrExtractor, ParsedOcrResult


class EasyOcrExtractor(OcrExtractor):
    """
    OCR extractor that:
    - Uses EasyOCR to read text from the image
    - Detects which payment app / bank the slip belongs to
    - Applies app-specific parsing rules to extract transaction_id, amount, and timestamp
    """

    def __init__(self, languages: Optional[list[str]] = None) -> None:
        self._languages = languages or ["en"]
        self._reader = None

    def _reader_instance(self):
        if self._reader is None:
            import easyocr  # lazy import

            self._reader = easyocr.Reader(self._languages, gpu=False)
        return self._reader

    def extract(self, image: Any) -> ParsedOcrResult:
        reader = self._reader_instance()
        results = reader.readtext(image)
        # Ignore low-confidence hallucinated text (e.g. from selfies/memes) to avoid fake transaction IDs.
        valid_text_lines = []
        for t in results:
            text_string = str(t[1])
            confidence = float(t[2])
            if confidence > 0.40:
                valid_text_lines.append(text_string)
        raw_text = "\n".join(valid_text_lines)

        app_name = self._identify_app(raw_text)
        parsed_data = self._parse_app_data(app_name, raw_text)

        return ParsedOcrResult(
            raw_text=raw_text,
            transaction_id=parsed_data.get("transaction_id"),
            reference_id=None,
            amount=parsed_data.get("amount"),
            timestamp=parsed_data.get("timestamp"),
            metadata={"app_detected": app_name, "items": results},
        )

    # --- ROUTER LOGIC ---

    def _identify_app(self, text: str) -> str:
        text_lower = text.lower()
        if "easypaisa" in text_lower or "id#" in text_lower:
            return "easypaisa"
        if "jazzcash" in text_lower or "securely paid via jazzcash" in text_lower:
            return "jazzcash"
        if "nayapay" in text_lower or "all done!" in text_lower:
            return "nayapay"
        if "sadapay" in text_lower:
            return "sadapay"
        if "reference number:" in text_lower and "pkr" in text_lower:
            return "meezan"
        return "unknown"

    def _parse_app_data(self, app_name: str, text: str) -> Dict[str, Any]:
        if app_name == "easypaisa":
            return self._parse_easypaisa(text)
        if app_name == "jazzcash":
            return self._parse_jazzcash(text)
        if app_name == "nayapay":
            return self._parse_nayapay(text)
        if app_name == "sadapay":
            return self._parse_sadapay(text)
        if app_name == "meezan":
            return self._parse_meezan(text)
        return self._parse_generic(text)

    # --- HELPERS ---

    def _clean_amount(self, amount_str: str) -> Optional[float]:
        try:
            return float(amount_str.replace(",", "").strip())
        except Exception:
            return None

    def _parse_datetime(self, time_str: str) -> Optional[datetime]:
        try:
            # Regex already extracts the exact date string; parse without fuzzy to avoid extra CPU.
            dt_naive = date_parser.parse(time_str.replace("|", " "))
            # Make timezone-aware (Pakistan Standard Time UTC+5) so it can be compared with UTC now.
            pkt = timezone(timedelta(hours=5))
            return dt_naive.replace(tzinfo=pkt)
        except Exception:
            return None

    # --- APP SPECIFIC PARSERS ---

    def _parse_easypaisa(self, text: str) -> Dict[str, Any]:
        tx_match = re.search(r"ID#\s*(\d+)", text, re.IGNORECASE)
        amt_match = re.search(r"(?:Total Amount|Amount)\s*(?:Rs\.?)?\s*([\d\.,]+)", text, re.IGNORECASE)
        time_match = re.search(
            r"(\d{2}\s+[A-Za-z]+\s+\d{4}\s+\d{1,2}:\d{2}(?:\s+[AP]M)?)", text, re.IGNORECASE
        )

        return {
            "transaction_id": tx_match.group(1) if tx_match else None,
            "amount": self._clean_amount(amt_match.group(1)) if amt_match else None,
            "timestamp": self._parse_datetime(time_match.group(1)) if time_match else None,
        }

    def _parse_jazzcash(self, text: str) -> Dict[str, Any]:
        tx_match = re.search(r"TID:\s*(\d+)", text, re.IGNORECASE)
        amt_match = re.search(r"Rs\.\s*([\d\.,]+)", text, re.IGNORECASE)
        time_match = re.search(
            r"On\s+([A-Za-z]+\s+\d{1,2},\s+\d{4}\s+at\s+\d{2}:\d{2})", text, re.IGNORECASE
        )

        return {
            "transaction_id": tx_match.group(1) if tx_match else None,
            "amount": self._clean_amount(amt_match.group(1)) if amt_match else None,
            "timestamp": self._parse_datetime(time_match.group(1)) if time_match else None,
        }

    def _parse_nayapay(self, text: str) -> Dict[str, Any]:
        tx_match = re.search(
            r"Transaction ID\s*[—\-:]\s*([A-Za-z0-9]+)", text, re.IGNORECASE
        )
        amt_match = re.search(
            r"(?:Amount Sent|Total Amount|Rs\.)\s*[—\-:]?\s*(?:Rs\.?)?\s*([\d\.,]+)",
            text,
            re.IGNORECASE,
        )
        time_match = re.search(
            r"(\d{2}\s+[A-Za-z]{3}\s+\d{4},\s+\d{2}:\d{2}(?:\s+[AP]M)?)", text, re.IGNORECASE
        )

        return {
            "transaction_id": tx_match.group(1) if tx_match else None,
            "amount": self._clean_amount(amt_match.group(1)) if amt_match else None,
            "timestamp": self._parse_datetime(time_match.group(1)) if time_match else None,
        }

    def _parse_sadapay(self, text: str) -> Dict[str, Any]:
        tx_match = re.search(
            r"Reference Number\s*([A-Za-z0-9\-]+)", text, re.IGNORECASE
        )
        amt_match = re.search(r"Rs\.\s*([\d\.,]+)", text, re.IGNORECASE)
        time_match = re.search(
            r"(\d{2}\s+[A-Za-z]+\s+\d{4},\s+\d{2}:\d{2}(?:\s+[AP]M)?)", text, re.IGNORECASE
        )

        return {
            "transaction_id": tx_match.group(1) if tx_match else None,
            "amount": self._clean_amount(amt_match.group(1)) if amt_match else None,
            "timestamp": self._parse_datetime(time_match.group(1)) if time_match else None,
        }

    def _parse_meezan(self, text: str) -> Dict[str, Any]:
        tx_match = re.search(r"Reference Number:\s*(\d+)", text, re.IGNORECASE)
        amt_match = re.search(r"PKR\s*([\d\.,]+)", text, re.IGNORECASE)
        time_match = re.search(
            r"([A-Za-z]{3}\s+\d{2},\s+\d{4}\s*\|\s*\d{1,2}:\d{2}(?:\s+[AP]M)?)", text, re.IGNORECASE
        )

        return {
            "transaction_id": tx_match.group(1) if tx_match else None,
            "amount": self._clean_amount(amt_match.group(1)) if amt_match else None,
            "timestamp": self._parse_datetime(time_match.group(1)) if time_match else None,
        }

    def _parse_generic(self, text: str) -> Dict[str, Any]:
        tx_match = re.search(
            r"(?:Transaction ID|Ref|TID|Trace|ID|Reference)\s*[:#-]?\s*([A-Za-z0-9]{6,})",
            text,
            re.IGNORECASE,
        )
        # Prefer Total/Amount so we don't grab "Fee: Rs. 0.00" instead of "Total Amount: Rs. 150.00".
        amt_match = re.search(
            r"(?:Total|Amount)\s*(?:Rs\.?|PKR)?\s*[:\-]?\s*([\d\.,]+)", text, re.IGNORECASE
        )
        if not amt_match:
            amt_match = re.search(
                r"(?:Rs\.?|PKR)\s*[:\-]?\s*([\d\.,]+)", text, re.IGNORECASE
            )
        return {
            "transaction_id": tx_match.group(1) if tx_match else None,
            "amount": self._clean_amount(amt_match.group(1)) if amt_match else None,
            "timestamp": None,
        }

