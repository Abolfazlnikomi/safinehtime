from collections import Counter
from io import BytesIO

import jdatetime
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.chart import BarChart, PieChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.series import DataPoint
from openpyxl.styles import Alignment, Font, PatternFill

from .services import report_period_label


PALETTE = ("4F46E5", "0D9488", "F59E0B", "DB2777", "0284C7", "7C3AED", "65A30D", "64748B")


def write_row(sheet, number, values, *, accent=None):
    sheet.row_dimensions[number].height = 26 if accent else 22
    fill = PatternFill("solid", fgColor=accent or ("EEF2FF" if number % 2 else "F8FAFC"))
    font = Font(name="Tahoma", size=11, bold=bool(accent), color="FFFFFF" if accent else "1E293B")
    for column, value in enumerate(values, 1):
        cell = sheet.cell(number, column)
        if isinstance(value, str):
            cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)
            cell.data_type = "s"  # User-entered subjects and names are never formulas.
        else:
            cell.value = value
            cell.number_format = "#,##0"
        cell.font = font
        cell.fill = fill
        cell.alignment = Alignment(horizontal="center", vertical="center", shrink_to_fit=True)


def add_chart(sheet, chart, column, count, title, anchor):
    chart.title = title
    chart.width, chart.height = 16, 8
    chart.add_data(Reference(sheet, min_col=column + 1, min_row=6, max_row=5 + count))
    chart.set_categories(Reference(sheet, min_col=column, min_row=6, max_row=5 + count))
    if isinstance(chart, PieChart):
        chart.dataLabels = DataLabelList()
        chart.dataLabels.showPercent = True
        chart.legend.position = "b"
        for index in range(count):
            point = DataPoint(idx=index)
            point.graphicalProperties.solidFill = PALETTE[index]
            chart.series[0].data_points.append(point)
    else:
        chart.type = "col"
        chart.legend = None
        chart.y_axis.scaling.min = 0
        chart.y_axis.title = "دقیقه"
        chart.series[0].graphicalProperties.solidFill = "0D9488"
    sheet.add_chart(chart, anchor)


def study_workbook(student, sessions, period, *, selected_date=None):
    book = Workbook()
    summary = book.active
    summary.title = "نمای کلی"
    details = book.create_sheet("جلسه‌های مطالعه")
    for sheet in book:
        sheet.sheet_view.rightToLeft = True
        sheet.sheet_view.showGridLines = False
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.page_setup.orientation = "landscape"
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0
    for column, width in zip("ABCDE", (26, 17, 4, 26, 17)):
        summary.column_dimensions[column].width = width
    for column, width in zip("ABCD", (22, 48, 20, 55)):
        details.column_dimensions[column].width = width
    details.freeze_panes = "A2"
    write_row(details, 1, ("تاریخ شمسی", "درس", "مدت (دقیقه)", "توضیحات"), accent="4338CA")
    subjects, days = Counter(), Counter()
    count = 0
    for count, session in enumerate(sessions, 1):
        day = jdatetime.date.fromgregorian(date=session.studied_on).strftime("%Y/%m/%d")
        subjects[session.subject] += session.duration_minutes
        days[day] += session.duration_minutes
        write_row(details, count + 1, (day, session.subject, session.duration_minutes, session.description))
    total = sum(days.values())
    details.auto_filter.ref = f"A1:D{count + 1}"
    write_row(details, count + 2, ("جمع کل", "", total), accent="0F766E")

    name = student.user.get_full_name() or student.user.username
    summary.merge_cells("A1:E1")
    write_row(summary, 1, (f"گزارش مطالعه  |  {name}  •  {report_period_label(period, selected_date)}",), accent="1E1B4B")
    write_row(summary, 2, ("کل دقایق", total, "", "تعداد جلسه", count), accent="4338CA")
    write_row(summary, 3, ("روزهای مطالعه", len(days), "", "تعداد درس", len(subjects)), accent="0F766E")
    if count:
        ranking = subjects.most_common()
        slices = ranking if len(ranking) <= 8 else ranking[:7] + [("سایر درس‌ها", sum(v for _, v in ranking[7:]))]
        write_row(summary, 5, ("درس", "دقیقه", "", "تاریخ شمسی", "دقیقه"), accent="334155")
        daily = sorted(days.items())
        for index, pair in enumerate(daily, 6):
            write_row(summary, index, (*(slices[index - 6] if index - 6 < len(slices) else ("", "")), "", *pair))
        for index in range(len(daily), len(slices)):
            write_row(summary, index + 6, slices[index])
        add_chart(summary, PieChart(), 1, len(slices), "سهم درس‌ها از زمان مطالعه", "G1")
        add_chart(summary, BarChart(), 4, len(daily), "زمان مطالعه به تفکیک روز", "G18")
    else:
        summary.merge_cells("A5:E5")
        write_row(summary, 5, ("در این بازه جلسه‌ای ثبت نشده است.",))
    output = BytesIO()
    book.save(output)
    return output.getvalue()
