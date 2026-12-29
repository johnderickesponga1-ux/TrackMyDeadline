# -----------------------------------------------------------------------------
# Program Title : TrackMyDeadline
# Course        : ITE 260
# Programmed by : Esponga, John Derick
#                 Ambrosio, Yumi
#                 Padilla, Tasty
#                 Etong, Jonnhel
#                 Pangan, Roni
# Description   : A console-based academic deadline tracker. Lets a student
#                 add, view, update, complete, and delete assignments; keeps
#                 due-date reminders (Overdue / Due Soon / Upcoming); ranks
#                 assignments using the Eisenhower Matrix (Urgent/Important);
#                 supports recurring assignments (Daily/Weekly/Monthly); and
#                 persists everything to a local JSON file between runs.
# -----------------------------------------------------------------------------
"""Console entry point for TrackMyDeadline: menu loop and per-option handlers."""

from assignment import Assignment, TIME_FORMAT, quadrant_from
from storage import load_assignments, save_assignments
from utils import (
    validate_title, parse_date, parse_time, validate_recurrence, ask_yes_no, clear_screen,
    next_id, find_by_id, sort_and_renumber, has_pending_occurrence,
    print_main_menu, print_welcome_banner, print_reminder_summary, print_assignment_table,
    print_error, print_success,
)

# Shown on the welcome screen and used in the header above.
COURSE = "ITE 260"
PROGRAMMERS = (
    "Esponga, John Derick",
    "Ambrosio, Yumi",
    "Padilla, Tasty",
    "Etong, Jonnhel",
    "Pangan, Roni",
)


def prompt_for_id(prompt):
    """Repeatedly asks for a whole number (an assignment ID) until one is given.

    `str.isdigit()` only accepts characters 0-9, so a minus sign, letters, or a
    blank line are all rejected here automatically -- this is our negative
    number / invalid numeric input guard for every ID-based menu action.
    """
    while True:
        raw = input(prompt).strip()
        if raw.isdigit():
            return int(raw)
        print_error("Invalid ID. Please enter a positive whole number.")


def ask_priority():
    """Asks two Yes/No questions and converts the answers into an Eisenhower
    Matrix quadrant label (Do First / Schedule / Delegate / Eliminate)."""
    print(" Priority (Eisenhower Matrix): answer each with Y or N.")
    urgent = ask_yes_no("   Is it URGENT?   [Y]es / [N]o: ")
    important = ask_yes_no("   Is it IMPORTANT? [Y]es / [N]o: ")
    priority = quadrant_from(urgent, important)
    print_success(f"Priority set to: {priority}")
    return priority


def is_duplicate(assignments, title, subject, due_date):
    """Checks whether an assignment with the same title, subject, and due date
    already exists, so the user can catch an accidental double entry."""
    for a in assignments:
        if (a.title.strip().lower() == title.strip().lower()
                and a.subject.strip().lower() == subject.strip().lower()
                and a.due_date == due_date):
            return True
    return False


def add_assignment(assignments):
    """Walks the user through adding one new assignment, field by field.

    Every field loops back on invalid input instead of cancelling the whole
    form, and a possible duplicate (same title + subject + due date) is
    flagged before the assignment is actually saved.
    """
    clear_screen()
    print("\n--- ADD NEW ASSIGNMENT ---")

    while True:
        title = input(" Assignment Title    : ").strip()
        if validate_title(title):
            break
        print_error("Assignment title cannot be empty.")

    while True:
        subject = input(" Subject / Course    : ").strip()
        if validate_title(subject):
            break
        print_error("Subject cannot be empty.")

    while True:
        date_str = input(" Due Date (MM/DD/YYYY): ").strip()
        try:
            due_date = parse_date(date_str)
            break
        except ValueError:
            print_error("Invalid date format. Please use MM/DD/YYYY.")

    # Duplicate check: same title + subject + due date as an existing entry.
    if is_duplicate(assignments, title, subject, due_date):
        if not ask_yes_no(" An assignment with this title, subject, and due date "
                           "already exists. Add it anyway? [Y]es / [N]o: "):
            print(" Add cancelled.")
            return

    while True:
        time_str = input(" Due Time (HH:MM AM/PM) [blank = 11:59 PM]: ").strip()
        if not time_str:
            due_time = None
            break
        try:
            due_time = parse_time(time_str)
            break
        except ValueError:
            print_error("Invalid time format. Please use HH:MM AM/PM (e.g. 11:59 PM).")

    priority = ask_priority()

    while True:
        recurrence = input(" Repeats (None/Daily/Weekly/Monthly) [blank = None]: ").strip() or "None"
        if validate_recurrence(recurrence):
            break
        print_error("Repeat option must be None, Daily, Weekly, or Monthly.")

    new_assignment = Assignment(next_id(assignments), title, subject, due_date, due_time,
                                 priority, recurrence=recurrence.capitalize())
    assignments.append(new_assignment)
    sort_and_renumber(assignments)             # IDs follow priority order, so the new one may land at ID 1
    print_success(f"Assignment added successfully. It is now ID {new_assignment.id}.")


def view_assignments(assignments):
    """Shows a sub-menu so the user can view All, Pending-only, or Completed-only
    assignments as separate tables instead of one mixed list."""
    clear_screen()
    print("\n--- VIEW ASSIGNMENTS ---")
    print(" [1] All")
    print(" [2] Pending Only")
    print(" [3] Completed Only")

    while True:
        choice = input(" Choose view (1-3) [blank = All]: ").strip() or "1"
        if choice in ("1", "2", "3"):
            break
        print_error("Invalid choice. Please enter 1, 2, or 3.")

    if choice == "2":
        pending = [a for a in assignments if not a.completed]
        print_assignment_table(pending, empty_message="No pending assignments. You're all caught up!")
    elif choice == "3":
        completed = [a for a in assignments if a.completed]
        print_assignment_table(completed, empty_message="No completed assignments yet.")
    else:
        print_assignment_table(assignments)


def update_assignment(assignments):
    """Lets the user edit one existing assignment. Leaving a field blank keeps
    its current value; an invalid non-blank entry loops back on that same
    field instead of cancelling the whole edit."""
    clear_screen()
    print_assignment_table(assignments)
    if not assignments:
        return

    target_id = prompt_for_id(" Enter the ID of the assignment to update: ")
    target = find_by_id(assignments, target_id)
    if not target:
        print_error("Assignment not found.")
        return

    print(" Leave a field blank to keep its current value.")
    new_title = input(f" Title [{target.title}]: ").strip()
    new_subject = input(f" Subject [{target.subject}]: ").strip()

    while True:
        new_date = input(f" Due Date [{target.due_date.strftime('%m/%d/%Y')}]: ").strip()
        if not new_date:
            break
        try:
            target.due_date = parse_date(new_date)
            break
        except ValueError:
            print_error("Invalid date format. Please use MM/DD/YYYY.")

    while True:
        new_time = input(f" Due Time [{target.due_time.strftime(TIME_FORMAT)}]: ").strip()
        if not new_time:
            break
        try:
            target.due_time = parse_time(new_time)
            break
        except ValueError:
            print_error("Invalid time format. Please use HH:MM AM/PM (e.g. 11:59 PM).")

    if ask_yes_no(f" Change priority? (current: {target.priority}) [Y]es / [N]o: "):
        target.priority = ask_priority()

    while True:
        new_recurrence = input(f" Repeats [{target.recurrence}]: ").strip()
        if not new_recurrence:
            break
        if validate_recurrence(new_recurrence):
            target.recurrence = new_recurrence.capitalize()
            break
        print_error("Repeat option must be None, Daily, Weekly, or Monthly.")

    if new_title:
        target.title = new_title
    if new_subject:
        target.subject = new_subject

    sort_and_renumber(assignments)             # priority/date may have changed, so re-order the IDs
    print_success(f"Assignment updated successfully. It is now ID {target.id}.")


def mark_completed(assignments):
    """Marks a PENDING assignment as completed. Already-completed assignments are not
    listed (so they can't be completed twice). If the assignment repeats, the next
    occurrence is created -- but only if its series doesn't already have a pending one,
    so completing never doubles up the pending list."""
    clear_screen()
    pending = [a for a in assignments if not a.completed]
    if not pending:
        print("\n No pending assignments to complete. You're all caught up!\n")
        return
    print_assignment_table(pending)

    while True:
        target_id = prompt_for_id(" Enter the ID of the assignment to mark as completed: ")
        target = find_by_id(assignments, target_id)
        if target is None:
            print_error("Assignment not found. Pick an ID from the table above.")
        elif target.completed:
            print_error("That assignment is already completed. Pick a pending one.")
        else:
            break

    target.completed = True
    print_success(f"'{target.title}' marked as completed.")

    if target.recurrence != "None":
        if has_pending_occurrence(assignments, target):
            print(f" (Repeats {target.recurrence.lower()}, but a pending copy already exists - "
                  f"no new one created.)")
        else:
            next_assignment = target.next_occurrence(next_id(assignments))
            if next_assignment:
                assignments.append(next_assignment)
                print_success(f"Repeats {target.recurrence.lower()} - next one created, "
                               f"due {next_assignment.due_date.strftime('%m/%d/%Y')}.")

    sort_and_renumber(assignments)             # completed items move to the end, pending IDs close up


def delete_assignment(assignments):
    """Deletes the chosen assignment after a Yes/No confirmation, then
    renumbers the remaining IDs so there's never a gap in the sequence."""
    clear_screen()
    print_assignment_table(assignments)
    if not assignments:
        return

    target_id = prompt_for_id(" Enter the ID of the assignment to delete: ")
    target = find_by_id(assignments, target_id)
    if not target:
        print_error("Assignment not found.")
        return

    if ask_yes_no(f" Delete '{target.title}'? [Y]es / [N]o: "):
        assignments.remove(target)
        sort_and_renumber(assignments)
        print_success("Assignment deleted successfully.")
    else:
        print(" Deletion cancelled.")


def main():
    """Program entry point: shows the welcome screen once, then loops the
    main menu until the user chooses to exit (option 6)."""
    clear_screen()
    assignments = load_assignments()          # variable: list of Assignment objects loaded from disk
    sort_and_renumber(assignments)            # IDs always follow priority order (Do First = ID 1)
    print_welcome_banner(assignments, COURSE, PROGRAMMERS)
    print_reminder_summary(assignments)
    input("\n Press ENTER to continue...")
    clear_screen()

    is_running = True                          # loop control flag (Boolean variable)
    while is_running:
        print_main_menu()
        choice = input(" Enter your choice (1-6): ").strip()

        if choice == "1":
            add_assignment(assignments)
        elif choice == "2":
            view_assignments(assignments)
        elif choice == "3":
            update_assignment(assignments)
        elif choice == "4":
            mark_completed(assignments)
        elif choice == "5":
            delete_assignment(assignments)
        elif choice == "6":
            save_assignments(assignments)
            print("\n Data saved. Goodbye!")
            is_running = False
        else:
            print_error("Invalid menu choice. Please enter a number from 1 to 6.")

        if is_running:
            save_assignments(assignments)  # persist changes after every action
            input("\n Press ENTER to continue...")
            clear_screen()


if __name__ == "__main__":
    main()