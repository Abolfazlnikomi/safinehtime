from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED
from xml.sax.saxutils import escape

import jdatetime

from .services import report_period_label


def study_workbook(student, sessions, period, *, selected_date=None):
    rows = [["دانش‌آموز", student.user.get_full_name() or student.user.username],
            ["بازه", report_period_label(period, selected_date)],
            ["تاریخ شمسی", "درس", "مدت (دقیقه)"]]
    total = 0
    for session in sessions:
        rows.append([jdatetime.date.fromgregorian(date=session.studied_on).strftime("%Y/%m/%d"),
                     session.subject, session.duration_minutes])
        total += session.duration_minutes
    rows.append(["جمع کل", "", total])
    xml_rows = []
    for number, row in enumerate(rows, 1):
        cells = []
        for column, value in zip("ABC", row):
            ref = f"{column}{number}"
            if isinstance(value, int):
                cells.append(f'<c r="{ref}"><v>{value}</v></c>')
            else:
                safe = escape("".join(char for char in str(value) if ord(char) >= 32 or char in "\t\n\r"))
                cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{safe}</t></is></c>')
        xml_rows.append(f'<row r="{number}">{"".join(cells)}</row>')
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
        archive.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        archive.writestr("xl/workbook.xml", '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="گزارش مطالعه" sheetId="1" r:id="rId1"/></sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
        archive.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0" rightToLeft="1"/></sheetViews><cols><col min="1" max="3" width="25" customWidth="1"/></cols><sheetData>' + "".join(xml_rows) + '</sheetData></worksheet>')
    return output.getvalue()
