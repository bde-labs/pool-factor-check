import json
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, getcontext
from typing import Any, Dict, List, Optional

getcontext().prec = 28
MAX_BYTES = 1000000
DIGITS = "0123456789"
PROGRAMS = ("fannie_fixed", "ginnie_i", "ginnie_ii", "other")


class InputError(Exception):
    """Bad input: the command line prints one stderr line and exits 2."""


class Finding:
    def __init__(self, file: str, check: str, severity: str, message: str) -> None:
        self.file = file
        self.check = check
        self.severity = severity
        self.message = message

    def line(self) -> str:
        return "%s: %s %s: %s" % (self.file, self.check, self.severity, self.message)

    def as_dict(self) -> Dict[str, str]:
        return {"file": self.file, "check": self.check, "severity": self.severity, "message": self.message}


def is_int(value: Any) -> bool:
    return type(value) is int


def decimal_of(text: Any, what: str) -> Decimal:
    ok = isinstance(text, str) and 1 <= len(text) <= 24 and text.count(".") <= 1 and text != "."
    if not ok or any(ch not in DIGITS + "." for ch in text):
        raise InputError("%s must be a non-negative decimal string such as 5.500" % what)
    return Decimal(text)


def places_of(text: str) -> int:
    return len(text.split(".")[1]) if "." in text else 0


def rnd(value: Decimal, places: int) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def show(value: Decimal, places: int) -> str:
    return str(rnd(value, places))


def parse_date(text: Any, what: str) -> date:
    ok = isinstance(text, str) and len(text) == 10 and text[4] == "-" and text[7] == "-"
    if not ok or any(ch not in DIGITS for ch in text[:4] + text[5:7] + text[8:]):
        raise InputError("%s must be a date as YYYY-MM-DD" % what)
    try:
        return date(int(text[:4]), int(text[5:7]), int(text[8:]))
    except ValueError:
        raise InputError("%s is not a real date" % what)


def read_json(path: str) -> Any:
    try:
        with open(path, "rb") as handle:
            raw = handle.read(MAX_BYTES + 1)
    except OSError:
        raise InputError("%s: cannot read file" % path)
    if len(raw) > MAX_BYTES:
        raise InputError("%s: larger than %d bytes" % (path, MAX_BYTES))
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise InputError("%s: not valid UTF-8" % path)
    try:
        return json.loads(text)
    except ValueError:
        raise InputError("%s: invalid JSON" % path)


def count(findings: List[Finding], severity: str) -> int:
    return sum(1 for f in findings if f.severity == severity)


def compare(out: List[Finding], file: str, check: str, what: str, stated: Optional[str], expected: Decimal, places: Optional[int] = None) -> None:
    """Compare a stated decimal string with the expected value rounded half up to the stated decimals."""
    if stated is None:
        return
    digits = places_of(stated) if places is None else places
    want = rnd(expected, digits)
    if Decimal(stated) != want:
        out.append(Finding(file, check, "error", "stated %s %s but expected %s (at %d decimals)" % (what, stated, want, digits)))
