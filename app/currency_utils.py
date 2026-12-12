import re

_AMOUNT_RE = re.compile(r"^[0-9]+\.[0-9]{2}$")


def parse_rupees(value):
    if not isinstance(value, str):
        raise ValueError("amount")
    if not _AMOUNT_RE.fullmatch(value):
        raise ValueError("amount")
    rupees_text, paise_text = value.split(".")
    paise = (int(rupees_text) * 100) + int(paise_text)
    if paise <= 0:
        raise ValueError("amount")
    return paise


def format_rupees(paise):
    if isinstance(paise, str):
        paise = parse_rupees(paise)
    return f"{paise // 100}.{paise % 100:02d}"
