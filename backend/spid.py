"""SparkPrep Financial Identity System — SPTI and SPSI generators.

SPTI (SparkPrep Transaction ID): unique per payment transaction.
SPSI (SparkPrep Subscription ID): unique per subscription relationship.

Format: {PREFIX}-{YYYYMMDD}-{12-hex}
  48 bits of entropy from secrets.token_hex(6), date-prefixed for readability.
"""
from __future__ import annotations

import secrets
from datetime import datetime, timezone


def generate_spti() -> str:
    date = datetime.now(timezone.utc).strftime("%Y%m%d")
    return f"SPTI-{date}-{secrets.token_hex(6)}"


def generate_spsi() -> str:
    date = datetime.now(timezone.utc).strftime("%Y%m%d")
    return f"SPSI-{date}-{secrets.token_hex(6)}"
