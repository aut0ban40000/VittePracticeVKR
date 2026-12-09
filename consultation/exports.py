from io import BytesIO

from django.http import FileResponse
from django.utils import timezone
from docx import Document
from docx.shared import Pt
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from consultation.models import Message

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

def local_stamp(value):
    return timezone.localtime(value).strftime("%d.%m.%Y %H:%M")

def export_answer(ticket, posts):
    document = Document()
    style = document.styles["Normal"]
    style.font.name = "Arial"
    style.font.size = Pt(11)
    document.core_properties.title = f"Ответ по обращению № {ticket.number}"
    document.add_heading(f"Ответ по обращению № {ticket.number}", level=0)
    if ticket.demo:
        document.add_paragraph("Учебное обращение")
    document.add_paragraph("Приемный справочник МУИВ")
    document.add_paragraph(ticket.subject)
    if ticket.direction:
        document.add_paragraph(f"Программа: {ticket.direction}")
    for post in posts:
        heading = "Вопрос" if post.kind == Message.Kind.QUESTION else "Ответ консультанта"
        document.add_heading(heading, level=2)
        document.add_paragraph(local_stamp(post.created_at))
        document.add_paragraph(post.body)
        if post.source_id and post.source.official:
            document.add_paragraph(f"{post.source.title}\n{post.source.url}")
    stream = BytesIO()
    document.save(stream)
    stream.seek(0)
    return FileResponse(stream, as_attachment=True, filename=f"muiv-otvet-{ticket.number}.docx", content_type=DOCX)

def export_queue(tickets):
    book = Workbook()
    sheet = book.active
    sheet.title = "Обращения"
    headers = ("Номер", "Тема", "Программа", "Заголовок", "Статус", "Создано", "Обновлено", "Учебное")
    sheet.append(headers)
    for ticket in tickets.iterator(chunk_size=300):
        sheet.append((
            ticket.number, str(ticket.topic), str(ticket.direction or ""), ticket.subject,
            ticket.get_status_display(), local_stamp(ticket.created_at),
            local_stamp(ticket.updated_at), "Да" if ticket.demo else "Нет",
        ))
        for cell in sheet[sheet.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = "s"
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="172B4D")
    for pos, width in enumerate((12, 24, 40, 50, 20, 23, 23, 13), 1):
        sheet.column_dimensions[get_column_letter(pos)].width = width
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    sheet.freeze_panes = "B2"
    sheet.auto_filter.ref = sheet.dimensions
    stream = BytesIO()
    book.save(stream)
    stream.seek(0)
    return FileResponse(stream, as_attachment=True, filename="muiv-obrashcheniya.xlsx", content_type=XLSX)
