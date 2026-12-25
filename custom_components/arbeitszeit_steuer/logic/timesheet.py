"""Recognition of timesheets in spreadsheet tables.

Two kinds of tables are understood:

* **rows**: one row per session with begin and end (and usually a date),
* **events**: one row per stamp, a column says whether it is a start or an end.

Columns are found by their header (German and English) and, where the header
says little, by their content. What the user assigned once (``learned``) wins.
All times are local wall clock times without a time zone.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from enum import StrEnum
import re

from .time_input import parse_time_input
from .xlsx import Cell, column_letter, serial_to_datetime

type Rows = Mapping[int, Mapping[int, Cell]]

HEADER_SEARCH_ROWS = 40
# longest session across midnight; anything above is a missing stamp
MAX_OVERNIGHT = timedelta(hours=16)


class Role(StrEnum):
    """Meaning of a column."""

    KIND = "kind"  # start or end (tables with one row per stamp)
    DATE = "date"  # date, or date and time
    TIME = "time"  # time of a stamp if the date is in its own column
    START = "start"
    END = "end"
    BREAK = "break"
    LOCATION = "location"
    NOTE = "note"


class IssueCode(StrEnum):
    """Why a row cannot be imported."""

    MISSING_START = "missing_start"
    MISSING_END = "missing_end"
    NO_DATE = "no_date"
    BAD_TIME = "bad_time"
    UNKNOWN_KIND = "unknown_kind"
    TOO_LONG = "too_long"
    EMPTY = "empty"
    OVERLAP = "overlap"
    BAD_BREAK = "bad_break"


_HEADERS: dict[Role, tuple[str, ...]] = {
    Role.DATE: (
        "datum",
        "tag",
        "arbeitstag",
        "datum und zeit",
        "datum zeit",
        "datum uhrzeit",
        "datum und uhrzeit",
        "zeitpunkt",
        "zeitstempel",
        "date",
        "day",
        "date and time",
        "date time",
        "datetime",
        "timestamp",
    ),
    Role.TIME: ("uhrzeit", "zeit", "time"),
    Role.START: (
        "beginn",
        "arbeitsbeginn",
        "dienstbeginn",
        "anfang",
        "start",
        "startzeit",
        "von",
        "kommen",
        "kommt",
        "gekommen",
        "begin",
        "from",
        "start time",
        "clock in",
        "check in",
    ),
    Role.END: (
        "ende",
        "arbeitsende",
        "dienstende",
        "endzeit",
        "schluss",
        "bis",
        "gehen",
        "geht",
        "gegangen",
        "end",
        "to",
        "until",
        "end time",
        "clock out",
        "check out",
    ),
    Role.BREAK: (
        "pause",
        "pausen",
        "pausenzeit",
        "pausendauer",
        "unterbrechung",
        "break",
        "breaks",
        "break time",
    ),
    Role.LOCATION: (
        "ort",
        "arbeitsort",
        "standort",
        "tätigkeitsort",
        "einsatzort",
        "arbeitsplatz",
        "location",
        "place",
        "work location",
    ),
    Role.NOTE: (
        "notiz",
        "notizen",
        "bemerkung",
        "bemerkungen",
        "kommentar",
        "anmerkung",
        "anmerkungen",
        "hinweis",
        "beschreibung",
        "note",
        "notes",
        "comment",
        "comments",
        "remark",
        "remarks",
        "description",
    ),
}
_ROLE_BY_HEADER = {text: role for role, texts in _HEADERS.items() for text in texts}
_UNITS = frozenset({"min", "minuten", "minutes", "h", "std", "stunden", "hours", "hh", "mm", "uhr"})
_MINUTE_UNITS = frozenset({"min", "minuten", "minutes"})

_START_WORDS = frozenset(
    {
        "start",
        "beginn",
        "anfang",
        "kommen",
        "kommt",
        "kommend",
        "gekommen",
        "ein",
        "in",
        "an",
        "eingestempelt",
        "einstempeln",
        "arbeitsbeginn",
        "dienstbeginn",
        "anwesend",
        "begin",
        "arrive",
        "arrival",
        "clock in",
        "check in",
        "clocked in",
    }
)
_END_WORDS = frozenset(
    {
        "ende",
        "schluss",
        "gehen",
        "geht",
        "gehend",
        "gegangen",
        "aus",
        "out",
        "ab",
        "ausgestempelt",
        "ausstempeln",
        "arbeitsende",
        "dienstende",
        "feierabend",
        "abwesend",
        "stop",
        "stopp",
        "end",
        "leave",
        "departure",
        "clock out",
        "check out",
        "clocked out",
    }
)

_WORDS_RE = re.compile(r"[^0-9a-zäöü]+")
_DATE_DE = re.compile(r"(?<!\d)(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4}|\d{2})(?!\d)")
_DATE_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)")
_TIME_SECONDS = re.compile(r"^(\d{1,2}):(\d{2}):\d{2}(?:\.\d+)?$")
_BREAK_CLOCK = re.compile(r"^(\d{1,2}):(\d{2})(?::\d{2})?(?:\s*(?:h|std|stunden))?$")
_BREAK_NUMBER = re.compile(r"^(\d+(?:[.,]\d+)?)\s*([a-zäöü.]*)$")


def normalize(text: object) -> str:
    """Comparable form of a header or label (lower case, words only)."""
    return _WORDS_RE.sub(" ", str(text).casefold()).strip()


@dataclass(frozen=True, slots=True)
class Layout:
    """Where the data is."""

    header_row: int | None  # ``None``: the table has no header
    columns: Mapping[Role, int]

    @property
    def events(self) -> bool:
        """One row per stamp instead of one row per session."""
        return Role.KIND in self.columns

    def missing(self) -> list[Role]:
        """Columns that still have to be assigned."""
        if self.events:
            return [] if Role.DATE in self.columns else [Role.DATE]
        return [r for r in (Role.START, Role.END) if r not in self.columns]


@dataclass(frozen=True, slots=True)
class Slot:
    """A session read from the table."""

    row: int
    end_row: int
    start: datetime
    end: datetime
    label: str = ""
    break_minutes: int = 0
    note: str | None = None


@dataclass(frozen=True, slots=True)
class Issue:
    """A row that cannot be imported."""

    code: IssueCode
    row: int
    day: date | None = None
    text: str | None = None


@dataclass(slots=True)
class Timesheet:
    """Everything read from a table."""

    slots: list[Slot] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    without_times: int = 0  # rows with a date but neither begin nor end
    repeated: int = 0  # rows that repeat a session exactly


# ---------------------------------------------------------------------------
# Recognition
# ---------------------------------------------------------------------------
def header_text(rows: Rows, header_row: int | None, index: int) -> str:
    """Header of a column; ``Spalte B`` if it has none."""
    value = rows.get(header_row, {}).get(index) if header_row is not None else None
    return value if isinstance(value, str) else f"Spalte {column_letter(index)}"


def _role_of_header(text: str, learned: Mapping[str, Role | None]) -> tuple[Role | None, bool]:
    """Role of a header and whether the user assigned it."""
    words = normalize(text)
    if words in learned:
        return learned[words], True
    if (role := _ROLE_BY_HEADER.get(words)) is None:
        role = _ROLE_BY_HEADER.get(" ".join(w for w in words.split() if w not in _UNITS))
    return role, False


def _is_moment(value: Cell | None) -> bool:
    return isinstance(value, (datetime, timedelta))


def find_header(rows: Rows, learned: Mapping[str, Role | None]) -> int | None:
    """Row with the headers: the one with the most known names."""
    best: tuple[int, int] | None = None
    last_text_row: int | None = None
    first_data = False
    for number in sorted(rows)[:HEADER_SEARCH_ROWS]:
        values = list(rows[number].values())
        if any(not isinstance(v, str) for v in values):
            first_data = first_data or any(_is_moment(v) for v in values)
            continue  # numbers and dates never stand in a header
        roles = {_role_of_header(v, learned)[0] for v in values if isinstance(v, str)} - {None}
        if roles and (best is None or len(roles) > best[0]):
            best = (len(roles), number)
        if not first_data and len(values) >= 2:
            last_text_row = number
    return best[1] if best else last_text_row


def _data_rows(rows: Rows, header_row: int | None) -> list[int]:
    """Rows below the header, without repetitions of it (one block per month)."""
    if header_row is None:
        return sorted(rows)
    header = rows.get(header_row)
    return [n for n in sorted(rows) if n > header_row and rows[n] != header]


def _kind(value: Cell | None) -> bool | None:
    """``True`` for a start, ``False`` for an end, ``None`` for anything else."""
    if not isinstance(value, str):
        return None
    words = normalize(value)
    if words in _START_WORDS:
        return True
    return False if words in _END_WORDS else None


def _kind_column(rows: Rows, numbers: list[int], columns: Iterable[int]) -> int | None:
    """Column that contains (almost) only start and end words, and both of them."""
    for index in columns:
        kinds = [_kind(rows[n][index]) for n in numbers if index in rows[n]]
        known = [k for k in kinds if k is not None]
        if len(known) >= 2 and len(known) >= 0.8 * len(kinds) and True in known and False in known:
            return index
    return None


def _date_column(rows: Rows, numbers: list[int], columns: Iterable[int]) -> int | None:
    """First column in which most cells are dates."""
    for index in columns:
        values = [rows[n][index] for n in numbers if index in rows[n]]
        dates = sum(1 for v in values if isinstance(v, datetime))
        if values and dates >= 0.8 * len(values):
            return index
    return None


def used_columns(rows: Rows, header_row: int | None) -> list[int]:
    """All columns with a header or data below it."""
    numbers = _data_rows(rows, header_row)
    used = {index for n in numbers for index in rows[n]}
    if header_row is not None:
        used |= set(rows.get(header_row, {}))
    return sorted(used)


def detect_layout(
    rows: Rows, learned: Mapping[str, Role | None] | None = None, header_row: int | None = None
) -> Layout:
    """Find the header row and the meaning of the columns."""
    learned = learned or {}
    if header_row is None:
        header_row = find_header(rows, learned)
    numbers = _data_rows(rows, header_row)
    indexes = used_columns(rows, header_row)
    columns: dict[Role, int] = {}
    fixed: set[int] = set()  # assigned (or excluded) by the user
    found: list[tuple[Role, int]] = []
    for index in indexes:
        role, by_user = _role_of_header(header_text(rows, header_row, index), learned)
        if by_user:
            fixed.add(index)
            if role is not None:
                columns.setdefault(role, index)
        elif role is not None:
            found.append((role, index))
    if Role.KIND not in columns:
        kind = _kind_column(rows, numbers, (i for i in indexes if i not in fixed))
        if kind is not None:
            columns[Role.KIND] = kind
    for role, index in found:
        if index not in columns.values():
            columns.setdefault(role, index)
    if Role.KIND in columns:
        columns.pop(Role.START, None)
        columns.pop(Role.END, None)
    else:
        columns.pop(Role.TIME, None)
    if Role.DATE not in columns:
        free = (i for i in indexes if i not in fixed and i not in columns.values())
        if (day := _date_column(rows, numbers, free)) is not None:
            columns[Role.DATE] = day
    return Layout(header_row, columns)


def example(rows: Rows, header_row: int | None, index: int) -> Cell | None:
    """First value of a column, shown next to its header."""
    return next((rows[n][index] for n in _data_rows(rows, header_row) if index in rows[n]), None)


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------
def parse_date(value: Cell | None) -> date | None:
    """Date of a cell (date, serial number or text)."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, float) and not isinstance(value, bool):
        moment = serial_to_datetime(value)
        return moment.date() if moment else None
    if not isinstance(value, str):
        return None
    try:
        if match := _DATE_DE.search(value):
            day, month, year = (int(part) for part in match.groups())
            return date(year + 2000 if year < 100 else year, month, day)
        if match := _DATE_ISO.search(value):
            return date(*(int(part) for part in match.groups()))
    except ValueError:
        return None
    return None


def parse_clock(value: Cell | None) -> timedelta | None:
    """Time of day as the distance to midnight (``24:00`` is one day)."""
    if isinstance(value, datetime):
        return timedelta(hours=value.hour, minutes=value.minute)
    if isinstance(value, timedelta):
        minutes = int(value.total_seconds() // 60)
        return timedelta(minutes=minutes) if 0 <= minutes <= 1440 else None
    if isinstance(value, float) and not isinstance(value, bool):
        if 0 < value < 1:  # a time without a number format
            return timedelta(minutes=round(value * 86400) // 60)
        if serial_to_datetime(value) is not None:
            return parse_clock(serial_to_datetime(value))
        # 8 or 1630; 8.5 may mean 8:30 or 8:50 and stays unread
        value = str(int(value)) if value == int(value) else ""
    if not isinstance(value, str):
        return None
    text = _DATE_ISO.sub("", _DATE_DE.sub("", value)).strip(" ,;T\t")
    if match := _TIME_SECONDS.match(text):
        text = f"{match.group(1)}:{match.group(2)}"
    if text == "24:00":
        return timedelta(days=1)
    clock: time | None = parse_time_input(text)
    return timedelta(hours=clock.hour, minutes=clock.minute) if clock else None


def parse_break(value: Cell | None, header: str = "") -> int | None:
    """Minutes of a break; ``None`` if the value cannot be read."""
    if value is None:
        return 0
    if isinstance(value, timedelta):
        return round(value.total_seconds() / 60)
    if isinstance(value, (bool, datetime)):
        return None
    unit = ""
    if isinstance(value, str):
        text = value.strip().casefold()
        if text in ("-", "–", "keine", "none", "nein", "no"):
            return 0
        if match := _BREAK_CLOCK.match(text):
            return int(match.group(1)) * 60 + int(match.group(2))
        if not (match := _BREAK_NUMBER.match(text)):
            return None
        value = float(match.group(1).replace(",", "."))
        unit = match.group(2).rstrip(".")
    words = {unit} if unit else set(normalize(header).split())
    if unit and unit not in _UNITS | {"m"}:
        return None
    if unit == "m" or words & _MINUTE_UNITS:
        return round(value)
    if words & _UNITS or 0 < value < 5:  # 0.5 or 1 without a unit are hours
        return round(value * 60)
    return round(value)


def _string(value: Cell | None) -> str:
    if isinstance(value, float) and value == int(value):
        value = int(value)
    return "" if value is None else str(value).strip()


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------
class _Reader:
    """Reads one table with a given layout."""

    def __init__(self, rows: Rows, layout: Layout) -> None:
        self._rows = rows
        self._layout = layout
        self._break_header = ""
        if Role.BREAK in layout.columns:
            self._break_header = header_text(rows, layout.header_row, layout.columns[Role.BREAK])
        self.result = Timesheet()

    def _get(self, number: int, role: Role) -> Cell | None:
        index = self._layout.columns.get(role)
        return None if index is None else self._rows[number].get(index)

    def _issue(
        self, code: IssueCode, row: int, day: date | None = None, text: str | None = None
    ) -> None:
        self.result.issues.append(Issue(code, row, day, text or None))

    def _add(self, row: int, end_row: int, start: datetime, end: datetime) -> None:
        """Check a session and remember it."""
        if end == start:
            self._issue(IssueCode.EMPTY, row, start.date(), f"{start:%H:%M}")
            return
        breaks = [
            parse_break(self._get(n, Role.BREAK), self._break_header)
            for n in dict.fromkeys((row, end_row))
        ]
        minutes = -1 if None in breaks else sum(b for b in breaks if b)
        if minutes < 0 or timedelta(minutes=minutes) >= end - start:
            text = next((t for n in (row, end_row) if (t := _string(self._get(n, Role.BREAK)))), "")
            self._issue(IssueCode.BAD_BREAK, row, start.date(), text)
            return
        labels = [_string(self._get(n, Role.LOCATION)) for n in (row, end_row)]
        notes = dict.fromkeys(_string(self._get(n, Role.NOTE)) for n in (row, end_row))
        self.result.slots.append(
            Slot(
                row=row,
                end_row=end_row,
                start=start,
                end=end,
                label=labels[0] or labels[1],
                break_minutes=minutes,
                note=" / ".join(n for n in notes if n) or None,
            )
        )

    def read_rows(self) -> None:
        """One row per session."""
        previous: date | None = None
        for number in _data_rows(self._rows, self._layout.header_row):
            raw_start, raw_end = self._get(number, Role.START), self._get(number, Role.END)
            raw_date = self._get(number, Role.DATE)
            day = parse_date(raw_date)
            if raw_start is None and raw_end is None:
                if day is not None:
                    previous = day
                    self.result.without_times += 1
                continue
            start_date = parse_date(raw_start) or day
            if start_date is None and raw_date is None:
                start_date = previous  # further session of the day above
            if start_date is None:
                self._issue(IssueCode.NO_DATE, number, None, _string(raw_date))
                continue
            previous = start_date
            if raw_start is None or raw_end is None:
                code = IssueCode.MISSING_START if raw_start is None else IssueCode.MISSING_END
                self._issue(code, number, start_date)
                continue
            start_clock, end_clock = parse_clock(raw_start), parse_clock(raw_end)
            if start_clock is None or end_clock is None:
                bad = raw_start if start_clock is None else raw_end
                self._issue(IssueCode.BAD_TIME, number, start_date, _string(bad))
                continue
            midnight = datetime.combine(start_date, time.min)
            start = midnight + start_clock
            end_date = parse_date(raw_end)
            if end_date is not None:
                end = datetime.combine(end_date, time.min) + end_clock
            else:
                end = midnight + end_clock
                if end < start:
                    end += timedelta(days=1)
            if end < start or self._too_long(start, end):
                self._issue(IssueCode.TOO_LONG, number, start_date, f"{start:%H:%M}–{end:%H:%M}")
                continue
            self._add(number, number, start, end)

    def read_events(self) -> None:
        """One row per stamp: pair every start with the next end."""
        stamps: list[tuple[datetime, bool, int]] = []
        previous: date | None = None
        for number in _data_rows(self._rows, self._layout.header_row):
            raw_kind = self._get(number, Role.KIND)
            raw_date = self._get(number, Role.DATE)
            raw_time = self._get(number, Role.TIME)
            if raw_date is None and raw_time is None:
                continue
            day = parse_date(raw_date) or parse_date(raw_time)
            if day is None and raw_date is None:
                day = previous
            if day is None:
                self._issue(IssueCode.NO_DATE, number, None, _string(raw_date))
                continue
            previous = day
            kind = _kind(raw_kind)
            if kind is None:
                self._issue(IssueCode.UNKNOWN_KIND, number, day, _string(raw_kind))
                continue
            raw_clock = raw_date if raw_time is None else raw_time
            clock = parse_clock(raw_clock)
            if clock is None:
                self._issue(IssueCode.BAD_TIME, number, day, _string(raw_clock))
                continue
            stamps.append((datetime.combine(day, time.min) + clock, kind, number))
        # by time; at the same minute an end comes before the next start
        stamps.sort(key=lambda s: (s[0], s[1]))
        opened: tuple[datetime, int] | None = None
        for at, is_start, number in stamps:
            if opened is not None and (is_start or self._too_long(opened[0], at)):
                self._missing(IssueCode.MISSING_END, opened[1], opened[0])
                opened = None
            if is_start:
                opened = (at, number)
            elif opened is None:
                self._missing(IssueCode.MISSING_START, number, at)
            else:
                self._add(opened[1], number, opened[0], at)
                opened = None
        if opened is not None:
            self._missing(IssueCode.MISSING_END, opened[1], opened[0])

    def _missing(self, code: IssueCode, row: int, at: datetime) -> None:
        self._issue(code, row, at.date(), f"{at:%H:%M}")

    @staticmethod
    def _too_long(start: datetime, end: datetime) -> bool:
        return end.date() != start.date() and end - start > MAX_OVERNIGHT

    def finish(self) -> Timesheet:
        """Remove repetitions and overlaps inside the table; sort by time."""
        result = self.result
        kept: list[Slot] = []
        for slot in sorted(result.slots, key=lambda s: (s.start, s.row)):
            last = kept[-1] if kept else None
            if last is None or last.end <= slot.start:
                kept.append(slot)
            elif (last.start, last.end, normalize(last.label)) == (
                slot.start,
                slot.end,
                normalize(slot.label),
            ):
                result.repeated += 1
            else:
                self._issue(
                    IssueCode.OVERLAP,
                    slot.row,
                    slot.start.date(),
                    f"{slot.start:%H:%M}–{slot.end:%H:%M}",
                )
        result.slots = kept
        result.issues.sort(key=lambda i: i.row)
        return result


def read_timesheet(rows: Rows, layout: Layout) -> Timesheet:
    """All sessions of a table and the rows that cannot be read."""
    if layout.missing():
        return Timesheet()
    reader = _Reader(rows, layout)
    if layout.events:
        reader.read_events()
    else:
        reader.read_rows()
    return reader.finish()


def count_labels(slots: Iterable[Slot]) -> list[tuple[str, int]]:
    """Location labels with the number of sessions, most frequent first."""
    names: dict[str, str] = {}
    counts: Counter[str] = Counter()
    for slot in slots:
        key = normalize(slot.label)
        names.setdefault(key, slot.label)
        counts[key] += 1
    return [(names[key], count) for key, count in counts.most_common()]
