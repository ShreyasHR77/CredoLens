from pathlib import Path
from datetime import datetime

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import select

from app.extensions import db
from app.models import LoginEvent, User


HEADERS = [
    "User ID", "Email", "Registration Date", "Email Verified",
    "Account Status", "Last Login", "Last Login Method",
]


def sync_registered_users_to_excel():
    """Write a safe, complete snapshot of registered users to the local workbook."""
    users = db.session.scalars(select(User).order_by(User.created_at.asc())).all()
    latest_methods = {}
    events = db.session.scalars(
        select(LoginEvent).order_by(LoginEvent.occurred_at.desc())
    ).all()
    for event in events:
        latest_methods.setdefault(event.user_id, event.method)

    output = Path(db.engine.url.database or "instance/credo_lens.db")
    # Keep the workbook in Flask's instance directory, never alongside source files.
    from flask import current_app
    workbook_path = Path(current_app.instance_path) / "CredoLens_Registered_Users.xlsx"
    workbook_path.parent.mkdir(parents=True, exist_ok=True)

    workbook = load_workbook(workbook_path) if workbook_path.exists() else Workbook()
    sheet = workbook.active
    sheet.title = "Registered Users"
    sheet.delete_rows(1, sheet.max_row)
    sheet.append(HEADERS)

    for user in users:
        sheet.append([
            user.id,
            user.email,
            user.created_at.replace(tzinfo=None) if user.created_at else None,
            "Verified" if user.is_email_verified else "Pending",
            "Active" if user.is_active else "Inactive",
            user.last_login_at.replace(tzinfo=None) if user.last_login_at else None,
            latest_methods.get(user.id, "—"),
        ])

    header_fill = PatternFill("solid", fgColor="172B4D")
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center")
    widths = [38, 34, 22, 18, 18, 22, 22]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="center")
        for column in (3, 6):
            sheet.cell(row=row[0].row, column=column).number_format = "yyyy-mm-dd hh:mm:ss"

    workbook.save(workbook_path)
    return workbook_path
