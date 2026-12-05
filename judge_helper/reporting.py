"""Printable competition results and judge-owned in-app notifications."""

from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from flask import Blueprint, jsonify, request, send_file
import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .auth import current_user, login_required
from .competition import list_results
from .db import get_db


bp = Blueprint("reporting", __name__)
CATEGORIES = ("Дети", "Юниоры", "Взрослые", "Ветераны")
FONT_NAME = "JudgeHelperSans"


def _register_font():
    """Use an embedded freely licensed font that actually covers Russian."""
    if FONT_NAME in pdfmetrics.getRegisteredFontNames():
        return FONT_NAME
    candidates = (
        Path(__file__).parent / "static" / "fonts" / "DejaVuSans.ttf",
        Path(__file__).parent / "static" / "fonts" / "NotoSans-Regular.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/dejavu/DejaVuSans.ttf"),
        Path("C:/Windows/Fonts/DejaVuSans.ttf"),
        Path(reportlab.__file__).parent / "fonts" / "Vera.ttf",
    )
    for font_path in candidates:
        if font_path.is_file():
            font = TTFont(FONT_NAME, str(font_path))
            if all(ord(char) in font.face.charToGlyph for char in "СудьяЁё"):
                pdfmetrics.registerFont(font)
                return FONT_NAME
    raise RuntimeError("Не найден свободный шрифт с кириллицей: DejaVuSans.ttf")


def render_protocol(rows, judge_email):
    """Render already ranked, scored rows without changing their order."""
    font_name = _register_font()
    stream = BytesIO()
    document = SimpleDocTemplate(
        stream,
        pagesize=A4,
        rightMargin=42,
        leftMargin=42,
        topMargin=40,
        bottomMargin=44,
        title="Помощник судьи - итоговый протокол",
        author="Помощник судьи",
    )
    body = ParagraphStyle("ProtocolBody", fontName=font_name, fontSize=9, leading=13)
    title = ParagraphStyle(
        "ProtocolTitle", parent=body, fontSize=16, leading=21, spaceAfter=8
    )
    cell = ParagraphStyle("ProtocolCell", parent=body, fontSize=8, leading=11)
    center = ParagraphStyle("ProtocolCenter", parent=cell, alignment=TA_CENTER)

    def paragraph(value, style=cell):
        return Paragraph(escape(str(value)), style)

    generated_at = datetime.now(timezone.utc).strftime("%d.%m.%Y %H:%M UTC")
    story = [
        paragraph("Помощник судьи", title),
        paragraph("Итоговый протокол соревнований", body),
        paragraph(f"Дата формирования: {generated_at}", body),
        paragraph(f"Судья: {judge_email}", body),
        paragraph(f"Оценённых участников: {len(rows)}", body),
        Spacer(1, 14),
    ]
    table_rows = [[
        paragraph("Место", center),
        paragraph("Участник"),
        paragraph("Категория"),
        paragraph("Техника", center),
        paragraph("Артистизм", center),
        paragraph("Итог", center),
    ]]
    for row in rows:
        table_rows.append([
            paragraph(row["rank"], center),
            paragraph(f'{row["last_name"]} {row["first_name"]}'),
            paragraph(row["category"]),
            paragraph(f'{row["technique"]:.2f}', center),
            paragraph(f'{row["artistry"]:.2f}', center),
            paragraph(f'{row["total"]:.2f}', center),
        ])
    table = Table(table_rows, colWidths=[35, 165, 92, 72, 72, 75], repeatRows=1)
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e7eef5")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f6f8fa")]),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor("#8799ad")),
        ("GRID", (0, 1), (-1, -1), 0.3, colors.HexColor("#d8dfe7")),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(table)
    story.append(KeepTogether([
        Spacer(1, 22),
        paragraph("Главный судья: ____________________    Подпись: __________", body),
        Spacer(1, 13),
        paragraph("Секретарь: ________________________    Подпись: __________", body),
    ]))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(font_name, 8)
        canvas.setFillColor(colors.HexColor("#506074"))
        canvas.drawString(42, 24, "Помощник судьи. Итоговый протокол")
        canvas.drawRightString(A4[0] - 42, 24, f"Страница {doc.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return stream.getvalue()


@bp.get("/api/protocol.pdf")
@login_required
def protocol():
    category = request.args.get("category") or None
    if category is not None and category not in CATEGORIES:
        return jsonify(error="Неизвестная категория"), 400
    judge = current_user()
    rows = list_results(judge["id"], category=category, sort="score")
    if not rows:
        return jsonify(error="Для протокола нужен хотя бы один оценённый участник"), 400
    pdf = render_protocol(rows, judge["email"])
    response = send_file(
        BytesIO(pdf),
        mimetype="application/pdf",
        as_attachment=True,
        download_name="judge-helper-protocol.pdf",
        max_age=0,
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/api/notifications")
@login_required
def notifications():
    judge = current_user()
    rows = get_db().execute(
        "SELECT id, message, created_at, is_read FROM notifications "
        "WHERE user_id = ? ORDER BY id DESC", (judge["id"],)
    ).fetchall()
    items = [{**dict(row), "is_read": bool(row["is_read"])} for row in rows]
    return jsonify(notifications=items, enabled=bool(judge["notifications"]))


@bp.patch("/api/notifications/settings")
@login_required
def notification_settings():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or type(data.get("enabled")) is not bool:
        return jsonify(error="enabled должен быть логическим значением"), 400
    connection = get_db()
    connection.execute(
        "UPDATE users SET notifications = ? WHERE id = ?",
        (int(data["enabled"]), current_user()["id"]),
    )
    connection.commit()
    return jsonify(enabled=data["enabled"])


@bp.post("/api/notifications/read")
@login_required
def read_notifications():
    connection = get_db()
    connection.execute(
        "UPDATE notifications SET is_read = 1 WHERE user_id = ?", (current_user()["id"],)
    )
    connection.commit()
    return jsonify(ok=True)
