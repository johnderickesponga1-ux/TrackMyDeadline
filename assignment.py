"""Defines the Assignment model: its fields, computed status/countdown/priority
properties, recurrence (next-occurrence) logic, and JSON (de)serialization."""
from datetime import date, datetime, time as dtime, timedelta

DATE_FORMAT = "%m/%d/%Y"          # MM/DD/YYYY, matches the console interface
TIME_FORMAT = "%I:%M %p"          # e.g. "11:59 PM"
DEFAULT_DUE_TIME = dtime(23, 59)  # used when no specific time is given (end of day)
DUE_SOON_THRESHOLD = 3            # days; due within this many calendar days = "Due Soon"

RECURRENCE_OPTIONS = ("None", "Daily", "Weekly", "Monthly")

# Eisenhower Matrix quadrants, in display/sort order:
# urgent+important always leads the list, "Eliminate" always trails it.
PRIORITY_LEVELS = ("Do First", "Schedule", "Delegate", "Eliminate")
PRIORITY_RANK = {level: rank for rank, level in enumerate(PRIORITY_LEVELS)}

# Lets old data saved before this update (High/Medium/Low) load without crashing.
_LEGACY_PRIORITY_MAP = {"high": "Do First", "medium": "Schedule", "low": "Eliminate"}


def quadrant_from(urgent, important):
    """Maps an (urgent, important) Y/N pair to its Eisenhower Matrix quadrant label."""
    if urgent and important:
        return "Do First"
    if important:
        return "Schedule"
    if urgent:
        return "Delegate"
    return "Eliminate"


def normalize_priority(value):
    """Matches a priority string to its canonical quadrant label, case-insensitively.
    Also accepts old High/Medium/Low values so previously saved data keeps working."""
    cleaned = (value or "").strip().lower()
    for level in PRIORITY_LEVELS:
        if cleaned == level.lower():
            return level
    if cleaned in _LEGACY_PRIORITY_MAP:
        return _LEGACY_PRIORITY_MAP[cleaned]
    return "Schedule"


def add_months(source_date, months):
    """Adds a number of months to a date, clamping the day for shorter months."""
    month_index = source_date.month - 1 + months
    year = source_date.year + month_index // 12
    month = month_index % 12 + 1
    days_in_month = [31,
                      29 if (year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)) else 28,
                      31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    day = min(source_date.day, days_in_month[month - 1])
    return date(year, month, day)


class Assignment:
    """Represents a single assignment/requirement."""

    def __init__(self, assignment_id, title, subject, due_date, due_time=None,
                 priority="Schedule", completed=False, recurrence="None"):
        self.id = assignment_id
        self.title = title
        self.subject = subject
        self.due_date = due_date                      # datetime.date object
        self.due_time = due_time or DEFAULT_DUE_TIME   # datetime.time object (display only)
        self.priority = normalize_priority(priority)   # "Do First", "Schedule", "Delegate", or "Eliminate"
        self.completed = completed
        self.recurrence = recurrence.capitalize() if recurrence in RECURRENCE_OPTIONS else "None"

    # ---------- computed properties ----------

    @property
    def due_datetime(self):
        """Combines due_date and due_time into a single datetime (used for sorting/display)."""
        return datetime.combine(self.due_date, self.due_time)

    @property
    def days_remaining(self):
        """Whole number of calendar days left until the due date (negative if overdue).
        Kept for reference; status/countdown below use the full due date+time instead,
        so a deadline earlier today (e.g. 12:00 AM) is correctly OVERDUE, not 'due today'."""
        return (self.due_date - date.today()).days

    @property
    def time_remaining(self):
        """Time left until the exact due date+time (negative timedelta if already overdue)."""
        return self.due_datetime - datetime.now()

    @property
    def status(self):
        """Returns one of: Completed, Overdue, Due Soon, Upcoming (based on the exact due
        date AND time, not just the calendar date)."""
        if self.completed:
            return "COMPLETED"
        seconds_left = self.time_remaining.total_seconds()
        if seconds_left < 0:
            return "OVERDUE"
        if seconds_left <= DUE_SOON_THRESHOLD * 86400:
            return "DUE SOON"
        return "UPCOMING"

    @property
    def countdown_text(self):
        """Short human-readable countdown, kept compact so it fits a narrow table column.
        Uses the exact due date+time, so same-day deadlines show hours, not just 'today'."""
        if self.completed:
            return "-"
        seconds_left = self.time_remaining.total_seconds()

        if seconds_left < 0:
            overdue = -self.time_remaining
            days = overdue.days
            if days >= 1000:
                return f"Overdue {days // 365}y"      # keeps very old items inside the column
            if days > 0:
                return f"Overdue {days}d"
            hours = overdue.seconds // 3600
            if hours > 0:
                return f"Overdue {hours}h"
            return "Overdue now"

        days = int(seconds_left // 86400)
        if days >= 2:
            return f"{days}d left"
        if days == 1:
            return "1 day left"
        hours = int(seconds_left // 3600)
        if hours >= 1:
            return f"{hours}h left"
        minutes = max(1, int(seconds_left // 60))
        return f"{minutes}m left"

    # ---------- recurrence ----------

    def next_occurrence(self, new_id):
        """Builds the next Assignment instance if this one repeats, else returns None.

        The new due date is the first repeat that is still in the FUTURE. So if a
        repeating assignment is completed late (e.g. it was weeks overdue), the new one
        doesn't instantly show up as OVERDUE as well -- it skips ahead to the next
        upcoming date instead.
        """
        if self.recurrence not in ("Daily", "Weekly", "Monthly"):
            return None

        step = 1
        while True:
            # Always measure from the original due date (not from the previous
            # result) so month-end dates don't drift, e.g. Jan 31 -> Feb 28 -> Mar 31.
            if self.recurrence == "Daily":
                new_due = self.due_date + timedelta(days=step)
            elif self.recurrence == "Weekly":
                new_due = self.due_date + timedelta(weeks=step)
            else:
                new_due = add_months(self.due_date, step)

            if datetime.combine(new_due, self.due_time) > datetime.now():
                break
            step += 1

        return Assignment(new_id, self.title, self.subject, new_due, self.due_time,
                           self.priority, completed=False, recurrence=self.recurrence)

    # ---------- (de)serialization for file storage ----------

    def to_dict(self):
        """Converts this Assignment into a plain dict for JSON storage."""
        return {
            "id": self.id,
            "title": self.title,
            "subject": self.subject,
            "due_date": self.due_date.strftime(DATE_FORMAT),
            "due_time": self.due_time.strftime(TIME_FORMAT),
            "priority": self.priority,
            "completed": self.completed,
            "recurrence": self.recurrence,
        }

    @staticmethod
    def from_dict(data):
        """Rebuilds an Assignment object from a dict loaded from JSON."""
        due_time_str = data.get("due_time", DEFAULT_DUE_TIME.strftime(TIME_FORMAT))
        return Assignment(
            assignment_id=data["id"],
            title=data["title"],
            subject=data["subject"],
            due_date=datetime.strptime(data["due_date"], DATE_FORMAT).date(),
            due_time=datetime.strptime(due_time_str, TIME_FORMAT).time(),
            priority=data.get("priority", "Schedule"),
            completed=data.get("completed", False),
            recurrence=data.get("recurrence", "None"),
        )

    def __str__(self):
        return (f"[{self.id}] {self.title} ({self.subject}) - due "
                f"{self.due_date.strftime(DATE_FORMAT)} {self.due_time.strftime(TIME_FORMAT)} - {self.status}")