"""Stock code normalization and validation.

A-share stock codes are 6 digits. They can be represented in various formats:
- Plain: "600519"
- With exchange prefix: "sh.600519", "sz.000001", "bj.830799"
- With market suffix: "600519.SH", "000001.SZ"
"""

from __future__ import annotations

import re

# Exchange prefixes and their market types
EXCHANGE_PREFIXES = {
    "sh": "上海",
    "sz": "深圳",
    "bj": "北交所",
}

# Code ranges by exchange
CODE_RANGES = {
    # Shanghai (主板)
    "sh": [
        (600000, 609999),  # 主板 A股
        (688000, 689999),  # 科创板
    ],
    # Shenzhen
    "sz": [
        (0, 4999),         # 主板 (000001-004999)
        (300000, 309999),  # 创业板
        (200000, 209999),  # B股
    ],
    # Beijing
    "bj": [
        (830000, 839999),  # 北交所
        (870000, 879999),
        (400000, 409999),  # 退市整理
    ],
}

# A-share stock code pattern (6 digits)
CODE_PATTERN = re.compile(r"^(\d{6})$")
# Prefixed pattern: sh.600519 or sz.000001
PREFIXED_PATTERN = re.compile(r"^(sh|sz|bj)[\.\-](\d{6})$", re.IGNORECASE)
# Suffixed pattern: 600519.SH or 000001.SZ
SUFFIXED_PATTERN = re.compile(r"^(\d{6})[\.\-](SH|SZ|BJ)$", re.IGNORECASE)


def detect_exchange(code: str) -> str:
    """Detect the exchange for a given 6-digit stock code.

    Returns one of 'sh', 'sz', 'bj'.
    """
    if not code.isdigit() or len(code) != 6:
        raise ValueError(f"Invalid stock code: {code}")

    num = int(code)

    # Check Shanghai ranges
    if 600000 <= num <= 609999 or 688000 <= num <= 689999:
        return "sh"

    # Check Shenzhen ranges
    if (0 <= num <= 4999) or (300000 <= num <= 309999) or (200000 <= num <= 209999):
        return "sz"

    # Check Beijing ranges
    if (830000 <= num <= 839999) or (870000 <= num <= 879999) or (400000 <= num <= 409999):
        return "bj"

    raise ValueError(f"Cannot determine exchange for code: {code}")


def normalize_code(raw: str) -> str:
    """Normalize a stock code to plain 6-digit format.

    Examples:
        "sh.600519" -> "600519"
        "600519.SH" -> "600519"
        "600519"    -> "600519"
        "000001"    -> "000001"
    """
    raw = raw.strip()

    # Already plain 6 digits
    if CODE_PATTERN.match(raw):
        return raw

    # sh.600519 format
    m = PREFIXED_PATTERN.match(raw)
    if m:
        return m.group(2)

    # 600519.SH format
    m = SUFFIXED_PATTERN.match(raw)
    if m:
        return m.group(1)

    # Try extracting 6 digits from string
    digits = re.findall(r"\d{6}", raw)
    if len(digits) == 1:
        return digits[0]

    raise ValueError(f"Cannot normalize stock code: {raw}")


def to_akshare_code(code: str) -> str:
    """Convert to akshare format: 'sh600519', 'sz000001'."""
    normalized = normalize_code(code)
    exchange = detect_exchange(normalized)
    return f"{exchange}{normalized}"


def to_tushare_code(code: str) -> str:
    """Convert to tushare format: '600519.SH', '000001.SZ'."""
    normalized = normalize_code(code)
    exchange = detect_exchange(normalized)
    suffix = exchange.upper()
    return f"{normalized}.{suffix}"


def is_valid_a_share(code: str) -> bool:
    """Check if a code is a valid A-share stock code."""
    try:
        normalized = normalize_code(code)
        detect_exchange(normalized)
        return True
    except (ValueError, IndexError):
        return False


def get_market_segment(code: str) -> str:
    """Get the market segment name for a stock code.

    Returns one of: '主板', '科创板', '创业板', '北交所', 'B股', '退市整理'.
    """
    normalized = normalize_code(code)
    num = int(normalized)

    if 600000 <= num <= 609999:
        return "主板"  # 上海主板
    if 0 <= num <= 4999 and num >= 1:
        return "主板"  # 深圳主板
    if 688000 <= num <= 689999:
        return "科创板"
    if 300000 <= num <= 309999:
        return "创业板"
    if 830000 <= num <= 839999 or 870000 <= num <= 879999:
        return "北交所"
    if 200000 <= num <= 209999:
        return "B股"
    if 400000 <= num <= 409999:
        return "退市整理"

    return "其他"


def get_exchange_name(code: str) -> str:
    """Get the exchange name in Chinese."""
    exchange = detect_exchange(normalize_code(code))
    return EXCHANGE_PREFIXES.get(exchange, "未知")
