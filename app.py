import asyncio
import datetime
import json
import math

import flet as ft

from assignment import Assignment, RECURRENCE_OPTIONS, quadrant_from
from utils import (
    validate_title, next_id, sort_by_due_date, sort_by_priority, renumber_ids,
)

STORAGE_KEY = "trackmydeadline_assignments"
REMINDER_RECHECK_SECONDS = 15 * 60  # re-scan for new overdue/due-soon items every 15 minutes

PRIORITY_COLORS = {
    "Do First": ft.Colors.RED_600,
    "Schedule": ft.Colors.BLUE_600,
    "Delegate": ft.Colors.AMBER_800,
    "Eliminate": ft.Colors.GREY_700,
}

PRIORITY_FLAGS = {
    "Do First": (True, True),
    "Schedule": (False, True),
    "Delegate": (True, False),
    "Eliminate": (False, False),
}

PRIORITY_DESCRIPTIONS = {
    "Do First": "Urgent and important",
    "Schedule": "Important, not urgent",
    "Delegate": "Urgent, less important",
    "Eliminate": "Neither urgent nor important",
}

STATUS_COLORS = {
    "OVERDUE": ft.Colors.RED_600,
    "DUE SOON": ft.Colors.AMBER_700,
    "UPCOMING": ft.Colors.BLUE_600,
    "COMPLETED": ft.Colors.GREEN_600,
}


def reminder_stage(assignment: Assignment) -> str:
    seconds_left = assignment.time_remaining.total_seconds()
    if seconds_left <= 0:
        return "overdue"
    if seconds_left < 24 * 60 * 60:
        return "under-24-hours"
    return f"{math.ceil(seconds_left / (24 * 60 * 60))}-days"


def reminder_message(assignment: Assignment) -> str:
    seconds_left = assignment.time_remaining.total_seconds()
    if seconds_left <= 0:
        return f'"{assignment.title}" is overdue. Please review your plan.'
    if seconds_left < 24 * 60 * 60:
        minutes_left = max(1, int(seconds_left // 60))
        hours, minutes = divmod(minutes_left, 60)
        return (f'Only {hours:02d}:{minutes:02d} left for "{assignment.title}". '
                "Set aside a little time to finish it.")

    days_left = math.ceil(seconds_left / (24 * 60 * 60))
    day_word = "day" if days_left == 1 else "days"
    return (f'Only {days_left} {day_word} left for "{assignment.title}". '
            "Remember to plan time for it.")


def main(page: ft.Page):
    page.title = "TrackMyDeadline"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.theme = ft.Theme(color_scheme_seed=ft.Colors.INDIGO)
    page.dark_theme = ft.Theme(color_scheme_seed=ft.Colors.INDIGO)
    page.padding = 0
    if page.platform in (ft.PagePlatform.WINDOWS, ft.PagePlatform.MACOS, ft.PagePlatform.LINUX):
        page.window.width = 1080
        page.window.height = 820
        page.window.min_width = 600
        page.window.min_height = 620

    sp = ft.SharedPreferences()
    page.services.append(sp)

    # ---------- app state ----------
    assignments: list[Assignment] = []
    deleted_stack: list[Assignment] = []
    notified_reminders: set[tuple[int, str]] = set()

    # ---------- persistence ----------

    async def save_data():
        await sp.set(STORAGE_KEY, json.dumps([a.to_dict() for a in assignments]))

    async def load_data():
        raw = await sp.get(STORAGE_KEY)
        assignments.clear()
        if raw:
            try:
                for item in json.loads(raw):
                    assignments.append(Assignment.from_dict(item))
            except (json.JSONDecodeError, KeyError, ValueError):
                pass

    # ---------- reminder banner ----------

    banner_text = ft.Text("", weight=ft.FontWeight.BOLD, size=15)
    banner = ft.Container(
        content=banner_text,
        padding=ft.Padding(left=16, right=16, top=10, bottom=10),
        border_radius=8,
        margin=ft.Margin(left=14, right=14, top=10, bottom=4),
    )

    def refresh_banner():
        overdue = [a for a in assignments if not a.completed and a.status == "OVERDUE"]
        due_soon = [a for a in assignments if not a.completed and a.status == "DUE SOON"]
        if not overdue and not due_soon:
            banner_text.value = "You're all caught up! No urgent deadlines right now."
            banner.bgcolor = ft.Colors.GREEN_100 if page.theme_mode == ft.ThemeMode.LIGHT else ft.Colors.GREEN_900
            banner_text.color = ft.Colors.GREEN_900 if page.theme_mode == ft.ThemeMode.LIGHT else ft.Colors.GREEN_100
        else:
            if overdue:
                nearest = sort_by_due_date(overdue)[0]
                banner_text.value = f"{len(overdue)} overdue. {reminder_message(nearest)}"
            else:
                nearest = sort_by_due_date(due_soon)[0]
                banner_text.value = reminder_message(nearest)
            banner.bgcolor = ft.Colors.AMBER_100 if page.theme_mode == ft.ThemeMode.LIGHT else ft.Colors.AMBER_900
            banner_text.color = ft.Colors.AMBER_900 if page.theme_mode == ft.ThemeMode.LIGHT else ft.Colors.AMBER_100

    # ---------- notifications (in-app snackbar toasts) ----------

    toast_snack = ft.SnackBar(content=ft.Text(""), duration=7000)
    page.overlay.append(toast_snack)

    def show_toast(message: str):
        toast_snack.content = ft.Text(message)
        toast_snack.open = True
        page.update()

    undo_snack = ft.SnackBar(
        content=ft.Text(""),
        action="UNDO",
        on_action=lambda e: page.run_task(undo_delete),
    )
    page.overlay.append(undo_snack)

    def check_reminders():
        messages = []
        for assignment in assignments:
            if assignment.completed or assignment.status not in ("OVERDUE", "DUE SOON"):
                continue
            stage = reminder_stage(assignment)
            reminder_key = (assignment.id, stage)
            if reminder_key in notified_reminders:
                continue
            messages.append(reminder_message(assignment))
            notified_reminders.add(reminder_key)
        if messages:
            show_toast("\n".join(messages))

    async def reminder_loop():
        while True:
            await asyncio.sleep(REMINDER_RECHECK_SECONDS)
            check_reminders()
            refresh_list()
            page.update()

    # ---------- add / edit dialog ----------

    def build_dialog(existing: Assignment | None = None):
        title_field = ft.TextField(label="Title", value=existing.title if existing else "")
        subject_field = ft.TextField(label="Subject / Course", value=existing.subject if existing else "")

        selected_date = {"value": existing.due_date if existing else None}
        selected_time = {"value": existing.due_time if existing else None}

        date_field = ft.TextField(
            label="Due Date",
            value=selected_date["value"].strftime("%m/%d/%Y") if selected_date["value"] else "",
            read_only=True,
            expand=True,
        )
        time_field = ft.TextField(
            label="Due Time",
            value=selected_time["value"].strftime("%I:%M %p") if selected_time["value"] else "11:59 PM",
            read_only=True,
            expand=True,
        )

        def on_date_change(e):
            if date_picker.value:
                val = date_picker.value
                selected_date["value"] = val.date() if isinstance(val, datetime.datetime) else val
                date_field.value = selected_date["value"].strftime("%m/%d/%Y")
                page.update()

        def on_time_change(e):
            if time_picker.value:
                selected_time["value"] = time_picker.value
                time_field.value = selected_time["value"].strftime("%I:%M %p")
                page.update()

        date_picker = ft.DatePicker(on_change=on_date_change)
        time_picker = ft.TimePicker(on_change=on_time_change)
        page.overlay.extend([date_picker, time_picker])

        def open_date_picker(e):
            date_picker.open = True
            page.update()

        def open_time_picker(e):
            time_picker.open = True
            page.update()

        urgent_value, important_value = PRIORITY_FLAGS.get(
            existing.priority if existing else "Schedule",
            PRIORITY_FLAGS["Schedule"],
        )
        priority_preview = ft.Text(size=14, weight=ft.FontWeight.BOLD)

        def update_priority_preview(e=None):
            priority = quadrant_from(bool(urgent_checkbox.value), bool(important_checkbox.value))
            priority_preview.value = f"{priority} \u2014 {PRIORITY_DESCRIPTIONS[priority]}"
            priority_preview.color = PRIORITY_COLORS[priority]
            if e is not None:
                page.update()

        urgent_checkbox = ft.Checkbox(
            label="Urgent",
            value=urgent_value,
            on_change=update_priority_preview,
        )
        important_checkbox = ft.Checkbox(
            label="Important",
            value=important_value,
            on_change=update_priority_preview,
        )
        priority_section = ft.Column(
            [
                ft.Text("Priority (Eisenhower Matrix)", size=16, weight=ft.FontWeight.BOLD),
                ft.Row([urgent_checkbox, important_checkbox], wrap=True, spacing=12),
                priority_preview,
            ],
            spacing=4,
        )
        update_priority_preview()
        recurrence_dd = ft.Dropdown(
            label="Repeats",
            value=existing.recurrence if existing else "None",
            options=[ft.dropdown.Option(r) for r in RECURRENCE_OPTIONS],
        )

        error_text = ft.Text("", color=ft.Colors.RED_400, size=12)

        async def on_save(e):
            if not validate_title(title_field.value):
                error_text.value = "Title cannot be empty."
                page.update()
                return
            if not validate_title(subject_field.value):
                error_text.value = "Subject cannot be empty."
                page.update()
                return
            if not selected_date["value"]:
                error_text.value = "Please pick a due date."
                page.update()
                return

            due_date = selected_date["value"]
            due_time = selected_time["value"]
            priority = quadrant_from(bool(urgent_checkbox.value), bool(important_checkbox.value))
            recurrence = recurrence_dd.value

            if existing:
                existing.title = title_field.value.strip()
                existing.subject = subject_field.value.strip()
                existing.due_date = due_date
                existing.due_time = due_time or existing.due_time
                existing.priority = priority
                existing.recurrence = recurrence
                notified_reminders.difference_update(
                    {key for key in notified_reminders if key[0] == existing.id}
                )
            else:
                new_assignment = Assignment(
                    next_id(assignments), title_field.value.strip(), subject_field.value.strip(),
                    due_date, due_time, priority, recurrence=recurrence,
                )
                assignments.append(new_assignment)

            await save_data()
            dialog.open = False
            refresh_list()
            check_reminders()
            page.update()

        def on_cancel(e):
            dialog.open = False
            page.update()

        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("Edit Assignment" if existing else "Add New Assignment"),
            content=ft.Container(
                width=320,
                content=ft.Column(
                    [
                        title_field,
                        subject_field,
                        ft.Row([date_field, ft.IconButton(ft.Icons.CALENDAR_MONTH, on_click=open_date_picker)]),
                        ft.Row([time_field, ft.IconButton(ft.Icons.ACCESS_TIME, on_click=open_time_picker)]),
                        priority_section,
                        recurrence_dd,
                        error_text,
                    ],
                    tight=True,
                    spacing=10,
                ),
            ),
            actions=[
                ft.TextButton("Cancel", on_click=on_cancel),
                ft.FilledButton("Save", on_click=on_save),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        return dialog

    def open_add_dialog(e=None):
        dialog = build_dialog()
        page.overlay.append(dialog)
        dialog.open = True
        page.update()

    def open_edit_dialog(assignment: Assignment):
        dialog = build_dialog(existing=assignment)
        page.overlay.append(dialog)
        dialog.open = True
        page.update()

    # ---------- actions ----------

    async def mark_completed(assignment: Assignment):
        assignment.completed = True
        if assignment.recurrence != "None":
            next_assignment = assignment.next_occurrence(next_id(assignments))
            if next_assignment:
                assignments.append(next_assignment)
                show_toast(
                    f"'{assignment.title}' repeats {assignment.recurrence.lower()} \u2014 "
                    f"next one due {next_assignment.due_date.strftime('%m/%d/%Y')}."
                )
        await save_data()
        refresh_list()
        page.update()

    async def undo_delete(e=None):
        if not deleted_stack:
            show_toast("Nothing to undo.")
            return
        restored = deleted_stack.pop()
        assignments.append(restored)
        renumber_ids(assignments)
        notified_reminders.clear()
        await save_data()
        refresh_list()
        page.update()

    async def delete_assignment(assignment: Assignment):
        def do_delete(e):
            confirm_dialog.open = False
            assignments.remove(assignment)
            deleted_stack.append(assignment)
            renumber_ids(assignments)
            notified_reminders.clear()
            page.run_task(save_data)
            refresh_list()
            undo_snack.content = ft.Text(f"Deleted '{assignment.title}'.")
            undo_snack.open = True
            page.update()

        def cancel(e):
            confirm_dialog.open = False
            page.update()

        confirm_dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("Confirm Delete"),
            content=ft.Text(f"Delete '{assignment.title}'?"),
            actions=[ft.TextButton("Cancel", on_click=cancel), ft.TextButton("Delete", on_click=do_delete)],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        page.overlay.append(confirm_dialog)
        confirm_dialog.open = True
        page.update()

    # ---------- assignment card ----------

    def build_card(a: Assignment) -> ft.Control:
        status_color = STATUS_COLORS.get(a.status, ft.Colors.GREY)
        priority_color = PRIORITY_COLORS.get(a.priority, ft.Colors.GREY)

        def chip(text, color):
            return ft.Container(
                content=ft.Text(text, size=12, color=ft.Colors.WHITE, weight=ft.FontWeight.BOLD),
                bgcolor=color,
                padding=ft.Padding(left=8, right=8, top=3, bottom=3),
                border_radius=20,
            )

        chips = [chip(a.status, status_color), chip(a.priority, priority_color), chip(a.countdown_text, ft.Colors.GREY_700)]
        if a.recurrence != "None":
            chips.append(chip(f"\u21bb {a.recurrence}", ft.Colors.PURPLE_400))

        title_style = ft.TextStyle(
            decoration=ft.TextDecoration.LINE_THROUGH if a.completed else None,
        )

        return ft.Container(
            content=ft.Row(
                [
                    ft.Container(width=6, bgcolor=status_color, border_radius=3, height=100),
                    ft.Container(
                        expand=True,
                        padding=ft.Padding(left=12, right=12, top=10, bottom=10),
                        content=ft.Column(
                            [
                                ft.Row(
                                    [
                                        ft.Text(a.title, size=18, weight=ft.FontWeight.BOLD, style=title_style, expand=True),
                                        ft.IconButton(ft.Icons.CHECK_CIRCLE_OUTLINE, icon_color=ft.Colors.GREEN_600,
                                                      tooltip="Mark completed", visible=not a.completed,
                                                      on_click=lambda e, a=a: page.run_task(mark_completed, a)),
                                        ft.IconButton(ft.Icons.EDIT_OUTLINED, tooltip="Edit",
                                                      on_click=lambda e, a=a: open_edit_dialog(a)),
                                        ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_color=ft.Colors.RED_400,
                                                      tooltip="Delete",
                                                      on_click=lambda e, a=a: page.run_task(delete_assignment, a)),
                                    ],
                                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                    wrap=True,
                                ),
                                ft.Text(f"{a.subject}  \u00b7  {a.due_date.strftime('%m/%d/%Y')} {a.due_time.strftime('%I:%M %p')}",
                                        size=14),
                                ft.Row(chips, spacing=6, wrap=True),
                            ],
                            spacing=6,
                        ),
                    ),
                ],
                spacing=0,
            ),
            bgcolor=ft.Colors.SURFACE,
            border_radius=12,
            margin=ft.Margin(left=14, right=14, top=6, bottom=6),
            shadow=ft.BoxShadow(blur_radius=6, color=ft.Colors.with_opacity(0.15, ft.Colors.BLACK), offset=ft.Offset(0, 2)),
        )

    # ---------- list ----------

    assignment_list = ft.ListView(expand=True, spacing=0, padding=ft.Padding(left=0, right=0, top=0, bottom=90))

    def refresh_list():
        assignment_list.controls.clear()
        if not assignments:
            assignment_list.controls.append(
                ft.Container(
                    content=ft.Text("No assignments yet. Tap + to add one.", color=ft.Colors.GREY_500),
                    alignment=ft.Alignment.CENTER,
                    padding=40,
                )
            )
        else:
            for a in sort_by_priority(assignments):
                assignment_list.controls.append(build_card(a))
        refresh_banner()

    # ---------- dark mode toggle ----------

    def toggle_theme(e):
        page.theme_mode = ft.ThemeMode.DARK if page.theme_mode == ft.ThemeMode.LIGHT else ft.ThemeMode.LIGHT
        theme_icon.icon = ft.Icons.LIGHT_MODE if page.theme_mode == ft.ThemeMode.DARK else ft.Icons.DARK_MODE
        refresh_banner()
        page.update()

    theme_icon = ft.IconButton(ft.Icons.DARK_MODE, tooltip="Toggle dark mode", on_click=toggle_theme)

    page.appbar = ft.AppBar(
        title=ft.Text("TrackMyDeadline"),
        center_title=False,
        bgcolor=ft.Colors.SURFACE,
        actions=[
            ft.IconButton(ft.Icons.UNDO, tooltip="Undo last delete", on_click=lambda e: page.run_task(undo_delete)),
            theme_icon,
        ],
    )
    page.floating_action_button = ft.FloatingActionButton(icon=ft.Icons.ADD, on_click=open_add_dialog)

    # ---------- layout ----------

    foreground = ft.Column(
        [
            ft.Container(
                content=ft.Column(
                    [
                        ft.Text("Your deadlines", size=24, weight=ft.FontWeight.BOLD),
                        ft.Text(
                            "For study, work, or personal goals. Sorted by Eisenhower priority, then due date.",
                            size=15,
                        ),
                    ],
                    spacing=4,
                ),
                padding=ft.Padding(left=16, right=16, top=16, bottom=8),
            ),
            banner,
            assignment_list,
        ],
        expand=True,
        spacing=0,
    )
    page.add(
        ft.Container(
            content=foreground,
            max_width=1000,
            expand=True,
            alignment=ft.Alignment.TOP_CENTER,
        )
    )

    async def startup():
        await load_data()
        refresh_list()
        page.update()
        check_reminders()

    page.run_task(startup)
    page.run_task(reminder_loop)


if __name__ == "__main__":
    ft.run(main)