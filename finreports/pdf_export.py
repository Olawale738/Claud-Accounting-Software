"""Aetheryon — PDF Export (simplified, uses reportlab)."""
import io
from django.db import connections

COMPANY = 'US001'

def _q(sql, params=()):
    conn = connections['default']
    with conn.cursor() as c:
        c.execute('SET search_path TO ocean_stream;')
        c.execute(sql, params)
        return c.fetchall()

def _make_pdf(title, headers, rows, curr='NGN'):
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib import colors
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet
    except ImportError:
        buf = io.BytesIO()
        buf.write(b'%PDF-1.4\nInstall reportlab: pip install reportlab')
        buf.seek(0)
        return buf

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=30, bottomMargin=30)
    styles = getSampleStyleSheet()
    elements = []
    sym = {'NGN': '\u20a6', 'USD': '$', 'GBP': '\u00a3', 'EUR': '\u20ac'}.get(curr, curr)
    elements.append(Paragraph(f'<b>Aetheryon Accounting Software</b>', styles['Title']))
    elements.append(Paragraph(f'{title} ({sym} {curr})', styles['Heading2']))
    elements.append(Spacer(1, 12))

    data = [headers] + rows
    t = Table(data, repeatRows=1)
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0b1e33')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f7f8fa')]),
    ]))
    elements.append(t)
    doc.build(elements)
    buf.seek(0)
    return buf

def bs_pdf(company, curr='NGN'):
    rows = _q("SELECT * FROM trial_balance_bspl(%s, '2021-03-01', '2021-03-31')", (company,))
    data = [[str(r[2] if len(r)>2 else ''), f'{float(r[4]) if len(r)>4 and r[4] else 0:,.2f}'] for r in rows]
    return _make_pdf('Statement of Financial Position', ['Account', 'Amount'], data, curr)

def pl_pdf(company, curr='NGN'):
    rows = _q("SELECT * FROM transaction_list(%s, 500000, 999999, '2021-03-01', '2021-03-31')", (company,))
    data = [[str(r[1] if len(r)>1 else ''), str(r[2] if len(r)>2 else ''), f'{float(r[4]) if len(r)>4 and r[4] else 0:,.2f}'] for r in rows]
    return _make_pdf('Statement of Profit or Loss', ['Category', 'Profit Centre', 'Amount'], data, curr)

def cf_pdf(company, curr='NGN'):
    return _make_pdf('Statement of Cash Flows', ['Section', 'Amount'], [['See web report', '']], curr)

def tb_pdf(company, curr='NGN'):
    rows = _q("SELECT * FROM trial_balance_gl(%s, '2021-03-01', '2021-03-31')", (company,))
    data = [[str(r[0]), str(r[1] if len(r)>1 else ''), f'{float(r[2]) if len(r)>2 and r[2] else 0:,.2f}', f'{float(r[3]) if len(r)>3 and r[3] else 0:,.2f}'] for r in rows]
    return _make_pdf('Trial Balance', ['GL #', 'Account', 'Debit', 'Credit'], data, curr)

def ar_pdf(company, curr='NGN'):
    return _make_pdf('AR Aging Report', ['Customer', 'Amount', 'Days'], [['See web report', '', '']], curr)

def fa_pdf(company, curr='NGN'):
    rows = _q("SELECT asset_name, acquisition_cost, useful_life_years FROM fixed_assets WHERE company_code=%s", (company,))
    data = [[str(r[0]), f'{float(r[1]) if r[1] else 0:,.2f}', str(r[2])] for r in rows]
    return _make_pdf('Fixed Assets Register', ['Asset', 'Cost', 'Life (yrs)'], data, curr)

def payroll_pdf(company, curr='NGN'):
    rows = _q("SELECT en.first_name||' '||en.last_name, es.salary FROM employee_names en JOIN employee_salaries es ON en.company_code=es.company_code AND en.employee_id=es.employee_id WHERE en.company_code=%s", (company,))
    data = [[str(r[0]), f'{float(r[1]) if r[1] else 0:,.2f}'] for r in rows]
    return _make_pdf('Payroll Summary', ['Employee', 'Salary'], data, curr)
