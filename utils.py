"""Shared helpers used by main.py: input validation, list/sorting utilities,
and every console display function (menus, tables, banners, messages)."""
import os
import shutil
from datetime import datetime

from assignment import DATE_FORMAT, TIME_FORMAT, RECURRENCE_OPTIONS, PRIORITY_LEVELS, PRIORITY_RANK


# ---------- validation ----------

def validate_title(title):
    """Title must not be empty after trimming whitespace."""
    return bool(title and title.strip())


def parse_date(date_str):
    """
    Parses a MM/DD/YYYY string into a date object.
    Raises ValueError if the format is invalid (caller should catch this).
    """
    return datetime.strptime(date_str.strip(), DATE_FORMAT).date()


def parse_time(time_str):
    """
    Parses a time string like "11:59 PM" into a time object.
    Raises ValueError if the format is invalid (caller should catch this).
    """
    return datetime.strptime(time_str.strip().upper(), TIME_FORMAT).time()


def validate_priority(priority):
    """Accepts any Eisenhower Matrix quadrant label (case-insensitive)."""
    return priority.strip().lower() in [level.lower() for level in PRIORITY_LEVELS]


def validate_recurrence(recurrence):
    """Accepts 'None', 'Daily', 'Weekly', or 'Monthly' (case-insensitive)."""
    return recurrence.strip().capitalize() in RECURRENCE_OPTIONS


def ask_yes_no(prompt):
    """Keeps asking until the user answers Y/Yes or N/No (case-insensitive, extra spaces ok)."""
    while True:
        raw = input(prompt).strip().lower()
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print_error("Please answer Y or N.")


# ---------- list helpers ----------

def next_id(assignments):
    """Generates the next sequential assignment ID."""
    if not assignments:
        return 1
    return max(a.id for a in assignments) + 1


def renumber_ids(assignments):
    """Resequences assignment IDs to 1..N based on their current list order,
    so deleting an item closes the gap instead of leaving IDs skipped."""
    for index, a in enumerate(assignments, start=1):
        a.id = index


def sort_by_due_date(assignments):
    """Returns a new list sorted by nearest due date & time first."""
    return sorted(assignments, key=lambda a: a.due_datetime)


def sort_by_priority(assignments):
    """Returns a new list in display order: pending before completed, then by Eisenhower
    quadrant (Do First leads, Eliminate trails), then by nearest due date."""
    return sorted(assignments, key=lambda a: (
        a.completed, PRIORITY_RANK.get(a.priority, len(PRIORITY_RANK)), a.due_datetime))


def sort_and_renumber(assignments):
    """Reorders the list IN PLACE into display order and renumbers the IDs 1..N in that
    same order, so the ID always matches the row position: the Do First item is ID 1,
    the next is ID 2, and so on (pending first, completed at the end)."""
    assignments[:] = sort_by_priority(assignments)
    renumber_ids(assignments)


def has_pending_occurrence(assignments, target):
    """True if another NOT-completed assignment already belongs to the same repeating
    series as `target` (same title, subject, and repeat setting). Used so completing a
    repeating assignment never creates a second pending copy."""
    for a in assignments:
        if (a is not target
                and not a.completed
                and a.recurrence == target.recurrence
                and a.title.strip().lower() == target.title.strip().lower()
                and a.subject.strip().lower() == target.subject.strip().lower()):
            return True
    return False


def find_by_id(assignments, assignment_id):
    """Returns the assignment with the given ID, or None if not found."""
    for a in assignments:
        if a.id == assignment_id:
            return a
    return None


# ---------- console display ----------

def clear_screen():
    """Clears the terminal so menus and tables don't stack on top of each other."""
    os.system("cls" if os.name == "nt" else "clear")


def print_header(text, width=54, ch="="):
    print(ch * width)
    print(text.center(width))
    print(ch * width)


def print_welcome_banner(assignments, course, programmers):
    """Shows the welcome screen: project title, course, student name(s), today's
    date, and a quick at-a-glance summary of the loaded assignments."""
    width = 56
    total = len(assignments)
    completed = sum(1 for a in assignments if a.completed)
    pending = total - completed
    missing = sum(1 for a in assignments if not a.completed and a.status == "OVERDUE")

    print("\u2554" + "\u2550" * (width - 2) + "\u2557")
    print("\u2551" + "T R A C K M Y D E A D L I N E".center(width - 2) + "\u2551")
    print("\u2551" + "Never miss a deadline again.".center(width - 2) + "\u2551")
    print("\u255a" + "\u2550" * (width - 2) + "\u255d")
    print()
    print(f"  Course: {course}")
    print("  Programmed by:")
    for name in programmers:
        print(f"     - {name}")
    print()
    print(f"  Today: {datetime.now().strftime('%A, %B %d, %Y')}")
    print()
    print("  Quick Glance")
    print(f"     Total Assignments : {total}")
    print(f"     Pending           : {pending}")
    print(f"     Missing           : {missing}")
    print(f"     Completed         : {completed}")


def print_main_menu():
    print_header("TRACKMYDEADLINE - MAIN MENU")
    print(" [1] Add New Assignment")
    print(" [2] View Assignments")
    print(" [3] Update an Assignment")
    print(" [4] Mark Assignment as Completed")
    print(" [5] Delete an Assignment")
    print(" [6] Exit")
    print("-" * 54)


def _due_str(a):
    """Formats an assignment's due date + time as one display string."""
    return f"{a.due_date.strftime(DATE_FORMAT)} {a.due_time.strftime(TIME_FORMAT)}"


def print_reminder_summary(assignments):
    """Displays overdue and due-soon assignments on program startup."""
    overdue = [a for a in assignments if not a.completed and a.status == "OVERDUE"]
    due_soon = [a for a in assignments if not a.completed and a.status == "DUE SOON"]

    if not overdue and not due_soon:
        print("\n You're all caught up! No urgent deadlines right now.\n")
        return

    print()
    if overdue:
        print(f" [!] You have {len(overdue)} OVERDUE assignment(s):")
        for a in overdue:
            print(f"     - {a.title} ({a.subject}) - was due {_due_str(a)}")
    if due_soon:
        print(f" [*] You have {len(due_soon)} assignment(s) DUE SOON:")
        for a in due_soon:
            print(f"     - {a.title} ({a.subject}) - due {_due_str(a)}")
    print()


# (header, minimum width, maximum width). TITLE and SUBJECT stretch to use whatever
# room the terminal has; every other column is a fixed size.
def _fit(value, width):
    """Truncates text with an ellipsis if it's longer than its column, so a long
    title/subject never breaks the table's alignment or forces a line wrap."""
    text = str(value)
    if len(text) <= width:
        return text
    if width <= 1:
        return text[:width]
    return text[:width - 1] + "\u2026"


def _table_layout(id_width, usable_width):
    """Chooses column widths + separator so the table fits the terminal window.

    TITLE and SUBJECT stretch or shrink to use the space that is left. If the window
    is too narrow, the separators get tighter first, and REPEATS is dropped last.
    """
    fixed_cols = [("ID", id_width), ("DUE DATE", 10), ("TIME", 8), ("PRIORITY", 9),
                  ("STATUS", 9), ("COUNTDOWN", 12), ("REPEATS", 7)]

    for sep, drop_repeats in ((" | ", False), ("|", False), ("|", True)):
        cols = [c for c in fixed_cols if not (drop_repeats and c[0] == "REPEATS")]
        n_cols = len(cols) + 2                                  # + TITLE and SUBJECT
        spare = usable_width - sum(w for _, w in cols) - len(sep) * (n_cols - 1)
        if spare >= 20:                                         # room for a readable title + subject
            break
    else:
        min_widths = {
            "ID": 2, "TITLE": 6, "SUBJECT": 7, "DUE DATE": 10, "TIME": 8,
            "PRIORITY": 4, "STATUS": 6, "COUNTDOWN": 3, "REPEATS": 1,
        }
        desired_widths = dict(fixed_cols, TITLE=24, SUBJECT=16)
        cols = [("ID", id_width), ("TITLE", 24), ("SUBJECT", 16)] + fixed_cols[1:]
        sep = "|"
        remove_order = ("REPEATS", "COUNTDOWN", "TIME", "PRIORITY", "STATUS", "SUBJECT", "DUE DATE")

        def minimum_total():
            return (sum(min_widths[name] for name, _ in cols)
                    + len(sep) * (len(cols) - 1))

        while minimum_total() > usable_width:
            removable = next((name for name in remove_order
                              if any(column == name for column, _ in cols)), None)
            if removable is None:
                break
            cols = [column for column in cols if column[0] != removable]

        widths = {name: min_widths[name] for name, _ in cols}
        remaining = max(0, usable_width - minimum_total())
        grow_order = ("TITLE", "SUBJECT", "COUNTDOWN", "STATUS", "PRIORITY",
                      "TIME", "DUE DATE", "ID", "REPEATS")
        for name in grow_order:
            if name in widths:
                extra = min(remaining, desired_widths[name] - widths[name])
                widths[name] += extra
                remaining -= extra
        return [(name, widths[name]) for name, _ in cols], sep

    title_w = max(6, min(24, spare * 3 // 5))        # never narrower than its header, so rows stay aligned
    subject_w = max(7, min(16, spare - title_w))
    widths = {"TITLE": title_w, "SUBJECT": subject_w, **dict(cols)}
    order = ["ID", "TITLE", "SUBJECT", "DUE DATE", "TIME", "PRIORITY", "STATUS", "COUNTDOWN"]
    if not drop_repeats:
        order.append("REPEATS")
    return [(name, widths[name]) for name in order], sep


def print_assignment_table(assignments, empty_message="No assignments found. Add one from the main menu."):
    """Prints a pipe-separated table in display order (pending first, then by Eisenhower
    priority, then due date). The columns resize to the terminal width so rows never wrap."""
    if not assignments:
        print(f"\n {empty_message}\n")
        return

    term_width = shutil.get_terminal_size(fallback=(100, 24)).columns
    id_width = max(2, len(str(max(a.id for a in assignments))))
    columns, sep = _table_layout(id_width, term_width - 1)       # -1: avoid auto-wrap on the last column

    header = sep.join(f"{_fit(name, width):<{width}}" for name, width in columns)
    print()
    print(header)
    print("-" * len(header))
    for a in sort_by_priority(assignments):
        cells = {
            "ID": a.id, "TITLE": a.title, "SUBJECT": a.subject,
            "DUE DATE": a.due_date.strftime(DATE_FORMAT), "TIME": a.due_time.strftime(TIME_FORMAT),
            "PRIORITY": a.priority, "STATUS": a.status, "COUNTDOWN": a.countdown_text,
            "REPEATS": a.recurrence,
        }
        print(sep.join(f"{_fit(cells[name], width):<{width}}" for name, width in columns))
    print()


def print_error(message):
    print(f" >> ERROR: {message}")


def print_success(message):
    print(f" >> {message}")
    