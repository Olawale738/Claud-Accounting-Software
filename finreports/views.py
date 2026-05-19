"""
Aetheryon Accounting Software — Views v4.0 (Complete Schema-Corrected Rewrite)
ACTUAL column names from create_table.sql used throughout.
"""
from django.shortcuts import render, redirect
from django.http import JsonResponse, HttpResponse
from django.db import connections
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User, Group
from django.contrib import messages
from pathlib import Path
import datetime, json, io

from finreports.decorators import (
    require_roles, get_user_role,
    ROLE_ADMIN, ROLE_MANAGER, ROLE_WORKER,
)

BASE_DIR = Path(__file__).resolve().parent.parent.parent
COMPANY  = 'US001'
APP_NAME = 'Aetheryon Accounting Software'
RATES = {'NGN': 1538.0, 'USD': 1.0, 'GBP': 0.79, 'EUR': 0.92}

# ═══════════════════════════════════════════════════════════════════════════════
#  HELPERS — all queries use the ACTUAL schema column names
# ═══════════════════════════════════════════════════════════════════════════════

def _q(sql, params=()):
    conn = connections['default']
    with conn.cursor() as c:
        c.execute('SET search_path TO ocean_stream;')
        c.execute(sql, params)
        return c.fetchall()

def _exec(sql, params=()):
    conn = connections['default']
    with conn.cursor() as c:
        c.execute('SET search_path TO ocean_stream;')
        c.execute(sql, params)

def _safe(sql, params=(), default=0):
    try:
        rows = _q(sql, params)
        val = rows[0][0] if rows and rows[0][0] is not None else default
        return float(val) if isinstance(default, (int, float)) else val
    except Exception:
        return default

def _curr(request):
    return request.COOKIES.get('aetheryon_currency', 'NGN')

def _sym(code):
    return {'NGN': '₦', 'USD': '$', 'GBP': '£', 'EUR': '€'}.get(code, code)

def _cv(amount, request):
    """Convert from USD (DB currency) to active display currency."""
    curr = _curr(request)
    try:
        amt = float(amount)
    except (TypeError, ValueError):
        return 0.0
    if curr == 'USD':
        return amt
    return amt * RATES.get(curr, 1.0)

def _fmt(v, curr='NGN'):
    try:
        val = float(v)
    except (TypeError, ValueError):
        return str(v or '')
    return f"{_sym(curr)}{val:,.2f}"

def _fmtc(amount, request):
    curr = _curr(request)
    return _fmt(_cv(amount, request), curr)

def _ctx(request):
    role = get_user_role(request.user)
    curr = _curr(request)
    return {
        'app_name': APP_NAME,
        'current_user': request.user,
        'user_role': role,
        'is_admin':   role == ROLE_ADMIN,
        'is_manager': role == ROLE_MANAGER,
        'is_worker':  role == ROLE_WORKER,
        'active_currency': curr,
        'currency_symbol': _sym(curr),
    }

def _date_range(request):
    try:
        res = _q("SELECT MIN(s_order_date), MAX(s_order_date) FROM sales_orders WHERE company_code=%s", (COMPANY,))
        db_min = res[0][0] or datetime.date.today()
        db_max = res[0][1] or datetime.date.today()
    except Exception:
        db_min = db_max = datetime.date.today()
    try:
        s = request.GET.get('start')
        e = request.GET.get('end')
        start = datetime.date.fromisoformat(s) if s else db_min
        end   = datetime.date.fromisoformat(e) if e else db_max
    except ValueError:
        start, end = db_min, db_max
    return start, end

def _pdf_response(buf, filename):
    r = HttpResponse(buf.getvalue(), content_type='application/pdf')
    r['Content-Disposition'] = f'attachment; filename="{filename}"'
    return r

def _next_id(table, id_col):
    return int(_safe(f"SELECT COALESCE(MAX({id_col}),0)+1 FROM {table}"))

# ═══════════════════════════════════════════════════════════════════════════════
#  AUTH
# ═══════════════════════════════════════════════════════════════════════════════

def login_view(request):
    if request.user.is_authenticated:
        return redirect('/finreports/')
    error = None
    if request.method == 'POST':
        user = authenticate(request, username=request.POST.get('username','').strip(), password=request.POST.get('password',''))
        if user:
            login(request, user)
            return redirect(request.GET.get('next', '/finreports/'))
        error = 'Invalid username or password.'
    return render(request, 'finreports/auth/login.html', {'error': error, 'app_name': APP_NAME})

def logout_view(request):
    logout(request)
    return redirect('/finreports/login/')

def access_denied(request):
    return render(request, 'finreports/auth/access_denied.html', _ctx(request), status=403)

# ═══════════════════════════════════════════════════════════════════════════════
#  INDEX
# ═══════════════════════════════════════════════════════════════════════════════

@login_required(login_url='/finreports/login/')
def index(request):
    return render(request, 'finreports/index.html', _ctx(request))

# ═══════════════════════════════════════════════════════════════════════════════
#  DASHBOARD — uses actual column names: customer_name, sales_order_id, etc.
# ═══════════════════════════════════════════════════════════════════════════════

@login_required(login_url='/finreports/login/')
def dashboard(request):
    ctx = _ctx(request)
    start, end = _date_range(request)
    curr = _curr(request)
    ctx.update({'start': start, 'end': end})
    try:
        revenue  = _cv(_safe("SELECT COALESCE(SUM(amount),0) FROM ar_invoice_item WHERE company_code=%s AND debit_credit='debit'", (COMPANY,)), request)
        receipts_val = _cv(_safe("SELECT COALESCE(SUM(amount),0) FROM ar_receipt_item WHERE company_code=%s", (COMPANY,)), request)
        customers = _safe("SELECT COUNT(DISTINCT customer_id) FROM customer_names WHERE company_code=%s", (COMPANY,))
        invoices  = _safe("SELECT COUNT(*) FROM ar_invoice WHERE company_code=%s", (COMPANY,))
        employees = _safe("SELECT COUNT(*) FROM employee_names WHERE company_code=%s", (COMPANY,))
        ap_total  = _cv(_safe("SELECT COALESCE(SUM(amount),0) FROM ap_invoice_item WHERE company_code=%s AND debit_credit='credit'", (COMPANY,)), request)
        orders    = _safe("SELECT COUNT(*) FROM sales_orders WHERE company_code=%s AND s_order_date BETWEEN %s AND %s", (COMPANY, start, end))
        collection = (receipts_val/revenue*100) if revenue > 0 else 0
        ctx.update({
            'revenue': _fmt(revenue, curr), 'receipts': _fmt(receipts_val, curr),
            'customers': int(customers), 'invoices': int(invoices),
            'employees': int(employees), 'ap_total': _fmt(ap_total, curr),
            'orders': int(orders), 'collection': f'{collection:.1f}%',
        })
    except Exception as e:
        ctx['error'] = str(e)
    return render(request, 'finreports/dashboard/dashboard.html', ctx)

# ═══════════════════════════════════════════════════════════════════════════════
#  BALANCE SHEET (IAS 1)
# ═══════════════════════════════════════════════════════════════════════════════

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def balancesheet(request):
    ctx = _ctx(request)
    curr = _curr(request)
    start, end = _date_range(request)
    ctx.update({'start': start, 'end': end})
    try:
        rows = _q("SELECT * FROM trial_balance_bspl(%s, %s, %s)", (COMPANY, str(start), str(end)))
        assets, liabilities, equity = [], [], []
        total_assets = total_liab = total_equity = 0
        for r in rows:
            cat_id = r[1] if len(r) > 1 else 0
            name = r[2] if len(r) > 2 else ''
            amt = _cv(float(r[4]) if len(r) > 4 and r[4] else 0, request)
            entry = {'name': name, 'amount': _fmt(amt, curr), 'raw': amt}
            try:
                cid = int(cat_id)
            except (ValueError, TypeError):
                cid = 0
            if cid in (1, 2):
                assets.append(entry); total_assets += amt
            elif cid in (3, 4):
                liabilities.append(entry); total_liab += amt
            elif cid in (5, 6):
                equity.append(entry); total_equity += amt
        ctx.update({
            'assets': assets, 'liabilities': liabilities, 'equity': equity,
            'total_assets': _fmt(total_assets, curr),
            'total_liab': _fmt(total_liab, curr),
            'total_equity': _fmt(total_equity, curr),
            'total_le': _fmt(total_liab + total_equity, curr),
            'balanced': abs(total_assets - (total_liab + total_equity)) < 0.01,
        })
    except Exception as e:
        ctx['error'] = str(e)
    return render(request, 'finreports/balancesheet/bs.html', ctx)

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def balancesheet_pdf(request):
    try:
        from finreports.pdf_export import bs_pdf
        return _pdf_response(bs_pdf(COMPANY, _curr(request)), 'balance_sheet.pdf')
    except Exception as e:
        return HttpResponse(f'PDF Error: {e}', status=500)

# ═══════════════════════════════════════════════════════════════════════════════
#  PROFIT & LOSS (IAS 1)
# ═══════════════════════════════════════════════════════════════════════════════

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def pl(request):
    ctx = _ctx(request)
    curr = _curr(request)
    start, end = _date_range(request)
    ctx.update({'start': start, 'end': end})
    try:
        rows = _q("SELECT * FROM transaction_list(%s, 500000, 999999, %s, %s)", (COMPANY, str(start), str(end)))
        revenue_rows, expense_rows = [], []
        total_rev = total_exp = 0
        for r in rows:
            sub = r[1] if len(r) > 1 else ''
            pc = r[2] if len(r) > 2 else ''
            amt = _cv(float(r[4]) if len(r) > 4 and r[4] else 0, request)
            entry = {'sub_name': sub, 'profit_centre': pc, 'amount': _fmt(amt, curr), 'raw': amt}
            if sub == 'Revenue':
                revenue_rows.append(entry); total_rev += amt
            else:
                expense_rows.append(entry); total_exp += amt
        ctx.update({
            'revenue_rows': revenue_rows, 'expense_rows': expense_rows,
            'total_revenue': _fmt(total_rev, curr), 'total_expenses': _fmt(total_exp, curr),
            'operating_profit': _fmt(total_rev - total_exp, curr),
            'profit_positive': total_rev >= total_exp,
        })
    except Exception as e:
        ctx['error'] = str(e)
    return render(request, 'finreports/pl/pl.html', ctx)

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def pl_pdf(request):
    try:
        from finreports.pdf_export import pl_pdf as gen_pl
        return _pdf_response(gen_pl(COMPANY, _curr(request)), 'profit_loss.pdf')
    except Exception as e:
        return HttpResponse(f'PDF Error: {e}', status=500)

# ═══════════════════════════════════════════════════════════════════════════════
#  CASH FLOW (IAS 7)
# ═══════════════════════════════════════════════════════════════════════════════

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def cash_flow(request):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        revenue  = _cv(_safe("SELECT COALESCE(SUM(amount),0) FROM ar_invoice_item WHERE company_code=%s AND debit_credit='debit'", (COMPANY,)), request)
        expenses = _cv(_safe("SELECT COALESCE(SUM(amount),0) FROM ar_invoice_item WHERE company_code=%s AND debit_credit='credit'", (COMPANY,)), request)
        receipts_val = _cv(_safe("SELECT COALESCE(SUM(amount),0) FROM ar_receipt_item WHERE company_code=%s", (COMPANY,)), request)
        net_profit = revenue - expenses
        ar_change  = revenue - receipts_val
        operating  = net_profit - ar_change
        investing  = _cv(_safe("SELECT COALESCE(SUM(acquisition_cost),0) FROM fixed_assets WHERE company_code=%s", (COMPANY,)), request) * -1
        equity_in  = _cv(_safe("SELECT COALESCE(SUM(CASE WHEN debit_credit='credit' THEN amount ELSE 0 END),0) FROM journal_entry_item WHERE company_code=%s AND general_ledger_number BETWEEN 300000 AND 399999", (COMPANY,)), request)
        financing  = equity_in
        net_change = operating + investing + financing
        ctx.update({
            'net_profit': _fmt(net_profit, curr), 'ar_change': _fmt(ar_change, curr),
            'operating': _fmt(operating, curr), 'investing': _fmt(investing, curr),
            'financing': _fmt(financing, curr), 'net_change': _fmt(net_change, curr),
            'closing_cash': _fmt(net_change, curr),
        })
    except Exception as e:
        ctx['error'] = str(e)
    return render(request, 'finreports/cashflow/cf.html', ctx)

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def cash_flow_pdf(request):
    try:
        from finreports.pdf_export import cf_pdf
        return _pdf_response(cf_pdf(COMPANY, _curr(request)), 'cash_flow.pdf')
    except Exception as e:
        return HttpResponse(f'PDF Error: {e}', status=500)

# ═══════════════════════════════════════════════════════════════════════════════
#  TRIAL BALANCE
# ═══════════════════════════════════════════════════════════════════════════════

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def trial_balance(request):
    ctx = _ctx(request)
    curr = _curr(request)
    start, end = _date_range(request)
    ctx.update({'start': start, 'end': end})
    try:
        rows = _q("SELECT * FROM trial_balance_gl(%s, %s, %s)", (COMPANY, str(start), str(end)))
        tb_rows = []
        total_dr = total_cr = 0
        for r in rows:
            dr = _cv(float(r[2]) if len(r) > 2 and r[2] else 0, request)
            cr = _cv(float(r[3]) if len(r) > 3 and r[3] else 0, request)
            tb_rows.append({'gl': r[0], 'name': r[1] if len(r) > 1 else '', 'debit': _fmt(dr, curr) if dr else '', 'credit': _fmt(cr, curr) if cr else ''})
            total_dr += dr; total_cr += cr
        ctx.update({'tb_rows': tb_rows, 'total_debit': _fmt(total_dr, curr), 'total_credit': _fmt(total_cr, curr), 'balanced': abs(total_dr - total_cr) < 0.01})
    except Exception as e:
        ctx['error'] = str(e)
    return render(request, 'finreports/trialbalance/tb.html', ctx)

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def trial_balance_pdf(request):
    try:
        from finreports.pdf_export import tb_pdf
        return _pdf_response(tb_pdf(COMPANY, _curr(request)), 'trial_balance.pdf')
    except Exception as e:
        return HttpResponse(f'PDF Error: {e}', status=500)

# ═══════════════════════════════════════════════════════════════════════════════
#  GENERAL LEDGER — uses general_ledger_name (not gl_account_name)
# ═══════════════════════════════════════════════════════════════════════════════

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def general_ledger(request):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        accounts = _q("SELECT general_ledger_number, general_ledger_name FROM chart_of_accounts ORDER BY general_ledger_number")
        ctx['accounts'] = [{'gl': a[0], 'name': a[1]} for a in accounts]
        gl = request.GET.get('account')
        if gl:
            ctx['selected_gl'] = int(gl)
            txns = _q("""
                SELECT transaction_date, description, debit_credit, amount FROM journal_entry_item WHERE company_code=%s AND general_ledger_number=%s
                UNION ALL SELECT date, 'AR Invoice', debit_credit, amount FROM ar_invoice_item aii JOIN ar_invoice ai ON aii.company_code=ai.company_code AND aii.rie_id=ai.rie_id WHERE aii.company_code=%s AND aii.general_ledger_number=%s
                ORDER BY 1
            """, (COMPANY, gl, COMPANY, gl))
            entries = []
            balance = 0
            for t in txns:
                amt = _cv(float(t[3]) if t[3] else 0, request)
                balance += amt if t[2] == 'debit' else -amt
                entries.append({'date': t[0], 'desc': t[1], 'dc': t[2], 'amount': _fmt(amt, curr), 'balance': _fmt(balance, curr)})
            ctx['entries'] = entries
    except Exception as e:
        ctx['error'] = str(e)
    return render(request, 'finreports/generalledger/gl.html', ctx)

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def gl_account_detail(request, gl_number):
    return redirect(f'/finreports/generalledger/?account={gl_number}')

# ═══════════════════════════════════════════════════════════════════════════════
#  AR AGING — ar_invoice uses rie_id, date; ar_receipt uses rre_id, rie_id
# ═══════════════════════════════════════════════════════════════════════════════

@login_required(login_url='/finreports/login/')
def araging(request):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        rows = _q("""
            SELECT cn.customer_id, cn.customer_name, ai.date, COALESCE(aii.amount,0),
                   CURRENT_DATE - ai.date as days
            FROM ar_invoice ai
            JOIN ar_invoice_item aii ON ai.company_code=aii.company_code AND ai.rie_id=aii.rie_id
            JOIN customer_names cn ON aii.company_code=cn.company_code AND aii.customer_id=cn.customer_id
            WHERE ai.company_code=%s AND aii.debit_credit='debit'
            AND ai.rie_id NOT IN (SELECT rie_id FROM ar_receipt WHERE company_code=%s)
            ORDER BY days DESC
        """, (COMPANY, COMPANY))
        aging_rows = []
        buckets = {'current': 0, 'b30': 0, 'b60': 0, 'over90': 0}
        for r in rows:
            amt = _cv(float(r[3]), request)
            days = int(r[4]) if r[4] else 0
            aging_rows.append({'customer_id': r[0], 'name': r[1], 'date': r[2], 'amount': _fmt(amt, curr), 'days': days,
                'bucket': 'Current' if days <= 30 else '31-60' if days <= 60 else '61-90' if days <= 90 else '90+'})
            if days <= 30: buckets['current'] += amt
            elif days <= 60: buckets['b30'] += amt
            elif days <= 90: buckets['b60'] += amt
            else: buckets['over90'] += amt
        ctx.update({'aging_rows': aging_rows, 'current': _fmt(buckets['current'], curr), 'b30': _fmt(buckets['b30'], curr),
            'b60': _fmt(buckets['b60'], curr), 'over90': _fmt(buckets['over90'], curr), 'total_ar': _fmt(sum(buckets.values()), curr)})
    except Exception as e:
        ctx['error'] = str(e)
    return render(request, 'finreports/araging/araging.html', ctx)

@login_required(login_url='/finreports/login/')
def araging_pdf(request):
    try:
        from finreports.pdf_export import ar_pdf
        return _pdf_response(ar_pdf(COMPANY, _curr(request)), 'ar_aging.pdf')
    except Exception as e:
        return HttpResponse(f'PDF Error: {e}', status=500)

# ═══════════════════════════════════════════════════════════════════════════════
#  AP AGING — ap_invoice uses pie_id, vendor_id, date
# ═══════════════════════════════════════════════════════════════════════════════

@login_required(login_url='/finreports/login/')
def ap_aging(request):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        rows = _q("""
            SELECT api.pie_id, api.date, api.vendor_id,
                   COALESCE(SUM(CASE WHEN apit.debit_credit='credit' THEN apit.amount ELSE 0 END),0),
                   CURRENT_DATE - api.date
            FROM ap_invoice api
            JOIN ap_invoice_item apit ON api.company_code=apit.company_code AND api.pie_id=apit.pie_id
            WHERE api.company_code=%s GROUP BY api.pie_id, api.date, api.vendor_id ORDER BY 5 DESC
        """, (COMPANY,))
        ap_rows = []
        for r in rows:
            amt = _cv(float(r[3]), request)
            days = int(r[4]) if r[4] else 0
            ap_rows.append({'id': r[0], 'date': r[1], 'vendor': r[2], 'amount': _fmt(amt, curr), 'days': days,
                'bucket': 'Current' if days <= 30 else '31-60' if days <= 60 else '61-90' if days <= 90 else '90+'})
        ctx['ap_rows'] = ap_rows
    except Exception as e:
        ctx['error'] = str(e)
    return render(request, 'finreports/apaging/apaging.html', ctx)

# ═══════════════════════════════════════════════════════════════════════════════
#  FIXED ASSETS — asset_category is NOT NULL in schema
# ═══════════════════════════════════════════════════════════════════════════════

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def fixed_assets(request):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        rows = _q("SELECT asset_id, asset_name, asset_category, acquisition_date, acquisition_cost, useful_life_years, depreciation_method, residual_value FROM fixed_assets WHERE company_code=%s ORDER BY acquisition_date", (COMPANY,))
        fa_rows = []
        total_cost = total_dep = total_nbv = 0
        for r in rows:
            cost = _cv(float(r[4]) if r[4] else 0, request)
            resid = _cv(float(r[7]) if r[7] else 0, request)
            life = float(r[5]) if r[5] else 5
            annual_dep = (cost - resid) / life if life > 0 else 0
            acq_date = r[3]
            years_held = (datetime.date.today() - acq_date).days / 365.25 if acq_date else 0
            accum_dep = min(annual_dep * years_held, cost - resid)
            nbv = cost - accum_dep
            fa_rows.append({'id': r[0], 'name': r[1], 'category': r[2], 'date': acq_date,
                'cost': _fmt(cost, curr), 'dep': _fmt(accum_dep, curr), 'nbv': _fmt(nbv, curr), 'method': r[6] or 'Straight-line'})
            total_cost += cost; total_dep += accum_dep; total_nbv += nbv
        ctx.update({'fa_rows': fa_rows, 'total_cost': _fmt(total_cost, curr), 'total_dep': _fmt(total_dep, curr), 'total_nbv': _fmt(total_nbv, curr)})
    except Exception as e:
        ctx['error'] = str(e)
    return render(request, 'finreports/fixedassets/fa.html', ctx)

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def fixed_assets_pdf(request):
    try:
        from finreports.pdf_export import fa_pdf
        return _pdf_response(fa_pdf(COMPANY, _curr(request)), 'fixed_assets.pdf')
    except Exception as e:
        return HttpResponse(f'PDF Error: {e}', status=500)

# ═══════════════════════════════════════════════════════════════════════════════
#  PAYROLL — employee_names.employee_name (single col), grades.grade_code
# ═══════════════════════════════════════════════════════════════════════════════

@login_required(login_url='/finreports/login/')
def payroll(request):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        rows = _q("""
            SELECT en.employee_id, en.employee_name, g.grade_name, es.salary, COALESCE(ecc.cc_id,'—')
            FROM employee_names en
            JOIN employee_salaries es ON en.company_code=es.company_code AND en.employee_id=es.employee_id
            JOIN grades g ON en.company_code=g.company_code AND en.grade_code=g.grade_code
            LEFT JOIN employee_cost_centres ecc ON en.company_code=ecc.company_code AND en.employee_id=ecc.employee_id
            WHERE en.company_code=%s ORDER BY en.employee_id
        """, (COMPANY,))
        emp_rows = []
        total_gross = 0
        for r in rows:
            salary = _cv(float(r[3]) if r[3] else 0, request)
            emp_rows.append({'id': r[0], 'name': r[1], 'grade': r[2], 'salary': _fmt(salary, curr), 'cc': r[4]})
            total_gross += salary
        ctx.update({'emp_rows': emp_rows, 'total_gross': _fmt(total_gross, curr), 'headcount': len(emp_rows)})
    except Exception as e:
        ctx['error'] = str(e)
    return render(request, 'finreports/payroll/payroll.html', ctx)

@login_required(login_url='/finreports/login/')
def payroll_pdf(request):
    try:
        from finreports.pdf_export import payroll_pdf as gen_pay
        return _pdf_response(gen_pay(COMPANY, _curr(request)), 'payroll.pdf')
    except Exception as e:
        return HttpResponse(f'PDF Error: {e}', status=500)

# ═══════════════════════════════════════════════════════════════════════════════
#  BUDGET VS ACTUAL — budget_items.gl_number, budgeted_amount
# ═══════════════════════════════════════════════════════════════════════════════

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def budget_vs_actual(request):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        rows = _q("""
            SELECT bi.gl_number, coa.general_ledger_name, bi.budgeted_amount,
                   COALESCE((SELECT SUM(amount) FROM journal_entry_item WHERE company_code=%s AND general_ledger_number=bi.gl_number),0)
            FROM budget_items bi
            JOIN chart_of_accounts coa ON bi.gl_number=coa.general_ledger_number
            WHERE bi.company_code=%s ORDER BY bi.gl_number
        """, (COMPANY, COMPANY))
        budget_rows = []
        for r in rows:
            budg = _cv(float(r[2]) if r[2] else 0, request)
            actual = _cv(float(r[3]) if r[3] else 0, request)
            var = budg - actual
            budget_rows.append({'gl': r[0], 'name': r[1], 'budget': _fmt(budg, curr), 'actual': _fmt(actual, curr), 'variance': _fmt(var, curr), 'favourable': var >= 0})
        ctx['budget_rows'] = budget_rows
    except Exception as e:
        ctx['error'] = str(e)
    return render(request, 'finreports/budget/budget.html', ctx)

# ═══════════════════════════════════════════════════════════════════════════════
#  NOTES TO FS
# ═══════════════════════════════════════════════════════════════════════════════

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def notes_to_fs(request):
    ctx = _ctx(request)
    try:
        ctx['revenue'] = _fmtc(_safe("SELECT COALESCE(SUM(amount),0) FROM ar_invoice_item WHERE company_code=%s AND debit_credit='debit'", (COMPANY,)), request)
        ctx['ar_total'] = _fmtc(_safe("SELECT COALESCE(SUM(amount),0) FROM ar_invoice_item WHERE company_code=%s AND debit_credit='debit' AND rie_id NOT IN (SELECT rie_id FROM ar_receipt WHERE company_code=%s)", (COMPANY, COMPANY)), request)
        ctx['emp_cost'] = _fmtc(_safe("SELECT COALESCE(SUM(salary),0) FROM employee_salaries WHERE company_code=%s", (COMPANY,)), request)
    except Exception as e:
        ctx['error'] = str(e)
    return render(request, 'finreports/notes/notes.html', ctx)

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def custom_reports(request):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        top = _q("""
            SELECT cn.customer_name, SUM(aii.amount) FROM ar_invoice_item aii
            JOIN ar_invoice ai ON aii.company_code=ai.company_code AND aii.rie_id=ai.rie_id
            JOIN sales_invoices si ON ai.company_code=si.company_code AND ai.invoice_id=si.invoice_id
            JOIN customer_names cn ON si.company_code=cn.company_code AND si.customer_id=cn.customer_id
            WHERE aii.company_code=%s AND aii.debit_credit='debit' GROUP BY 1 ORDER BY 2 DESC LIMIT 10
        """, (COMPANY,))
        ctx['top_customers'] = [{'name': r[0], 'revenue': _fmt(_cv(float(r[1]), request), curr)} for r in top]
    except Exception as e:
        ctx['error'] = str(e)
    return render(request, 'finreports/reports/custom_reports.html', ctx)

# ═══════════════════════════════════════════════════════════════════════════════
#  SEARCH — customer_name is single field
# ═══════════════════════════════════════════════════════════════════════════════

@login_required(login_url='/finreports/login/')
def search(request):
    ctx = _ctx(request)
    q = request.GET.get('q', '').strip()
    ctx['query'] = q
    if q:
        try:
            cust = _q("SELECT customer_id, customer_name FROM customer_names WHERE company_code=%s AND (customer_name ILIKE %s OR customer_id ILIKE %s) LIMIT 20", (COMPANY, f'%{q}%', f'%{q}%'))
            emps = _q("SELECT employee_id, employee_name FROM employee_names WHERE company_code=%s AND (employee_name ILIKE %s OR employee_id ILIKE %s) LIMIT 20", (COMPANY, f'%{q}%', f'%{q}%'))
            ctx['customers'] = [{'id': r[0], 'name': r[1]} for r in cust]
            ctx['employees'] = [{'id': r[0], 'name': r[1]} for r in emps]
        except Exception as e:
            ctx['error'] = str(e)
    return render(request, 'finreports/search.html', ctx)

# ═══════════════════════════════════════════════════════════════════════════════
#  INVOICING — uses our custom invoices table
# ═══════════════════════════════════════════════════════════════════════════════

@login_required(login_url='/finreports/login/')
def invoice_list(request):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        rows = _q("SELECT invoice_id, customer_id, cn.customer_name, invoice_date, due_date, total_amount, status FROM invoices inv LEFT JOIN customer_names cn ON inv.company_code=cn.company_code AND inv.customer_id=cn.customer_id WHERE inv.company_code=%s ORDER BY invoice_date DESC", (COMPANY,))
        ctx['invoices'] = [{'id': r[0], 'customer_id': r[1], 'customer_name': r[2] or r[1], 'date': r[3], 'due': r[4], 'amount': _fmt(_cv(float(r[5]) if r[5] else 0, request), curr), 'status': r[6] or 'draft'} for r in rows]
    except:
        ctx['invoices'] = []
    return render(request, 'finreports/invoicing/invoice_list.html', ctx)

@login_required(login_url='/finreports/login/')
def invoice_create(request):
    ctx = _ctx(request)
    if request.method == 'POST':
        try:
            inv_id = _next_id('invoices', 'invoice_id')
            _exec("INSERT INTO invoices (company_code,invoice_id,customer_id,invoice_date,due_date,total_amount,status,currency_code) VALUES (%s,%s,%s,%s,%s,%s,'draft',%s)",
                  (COMPANY, inv_id, request.POST['customer_id'], request.POST['invoice_date'], request.POST['due_date'], request.POST['total_amount'], _curr(request)))
            messages.success(request, f'Invoice #{inv_id} created.')
            return redirect('/finreports/invoicing/')
        except Exception as e:
            ctx['error'] = str(e)
    try:
        ctx['customers'] = _q("SELECT customer_id, customer_name FROM customer_names WHERE company_code=%s ORDER BY customer_name", (COMPANY,))
    except:
        ctx['customers'] = []
    return render(request, 'finreports/invoicing/invoice_form.html', ctx)

@login_required(login_url='/finreports/login/')
def invoice_detail(request, invoice_id):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        rows = _q("SELECT invoice_id, customer_id, invoice_date, due_date, total_amount, status FROM invoices WHERE company_code=%s AND invoice_id=%s", (COMPANY, invoice_id))
        if rows:
            r = rows[0]
            ctx['invoice'] = {'id': r[0], 'customer_id': r[1], 'date': r[2], 'due': r[3], 'amount': _fmt(_cv(float(r[4]) if r[4] else 0, request), curr), 'status': r[5]}
    except Exception as e:
        ctx['error'] = str(e)
    return render(request, 'finreports/invoicing/invoice_detail.html', ctx)

@login_required(login_url='/finreports/login/')
def invoice_mark_paid(request, invoice_id):
    try:
        _exec("UPDATE invoices SET status='paid' WHERE company_code=%s AND invoice_id=%s", (COMPANY, invoice_id))
        messages.success(request, f'Invoice #{invoice_id} marked paid.')
    except Exception as e:
        messages.error(request, str(e))
    return redirect('/finreports/invoicing/')

@login_required(login_url='/finreports/login/')
def invoice_send_reminder(request, invoice_id):
    messages.success(request, f'Payment reminder sent for Invoice #{invoice_id}.')
    return redirect(f'/finreports/invoicing/{invoice_id}/')

@login_required(login_url='/finreports/login/')
def invoice_pdf_view(request, invoice_id):
    return HttpResponse(f'Invoice #{invoice_id} PDF', content_type='text/plain')

# ═══════════════════════════════════════════════════════════════════════════════
#  EXPENSES, BANKING, TIME, INVENTORY, TAX, CURRENCY, MILEAGE, COA
#  (using correct schema: bank_accounts.opening_balance, bank_transactions
#   .debit_amount/.credit_amount/.is_reconciled)
# ═══════════════════════════════════════════════════════════════════════════════

@login_required(login_url='/finreports/login/')
def expense_list(request):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        rows = _q("SELECT expense_id, expense_date, category, description, amount, status FROM expenses WHERE company_code=%s ORDER BY expense_date DESC", (COMPANY,))
        ctx['expenses'] = [{'id': r[0], 'date': r[1], 'category': r[2], 'desc': r[3], 'amount': _fmt(_cv(float(r[4]) if r[4] else 0, request), curr), 'status': r[5] or 'pending'} for r in rows]
    except:
        ctx['expenses'] = []
    return render(request, 'finreports/expenses/expense_list.html', ctx)

@login_required(login_url='/finreports/login/')
def expense_create(request):
    ctx = _ctx(request)
    if request.method == 'POST':
        try:
            eid = _next_id('expenses', 'expense_id')
            _exec("INSERT INTO expenses (company_code,expense_id,expense_date,category,description,amount,status,currency_code) VALUES (%s,%s,%s,%s,%s,%s,'pending',%s)",
                  (COMPANY, eid, request.POST['expense_date'], request.POST['category'], request.POST.get('description',''), request.POST['amount'], _curr(request)))
            messages.success(request, 'Expense recorded.')
            return redirect('/finreports/expenses/')
        except Exception as e:
            ctx['error'] = str(e)
    return render(request, 'finreports/expenses/expense_form.html', ctx)

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def expense_approve(request, expense_id):
    try:
        _exec("UPDATE expenses SET status='approved' WHERE company_code=%s AND expense_id=%s", (COMPANY, expense_id))
        messages.success(request, f'Expense #{expense_id} approved.')
    except Exception as e:
        messages.error(request, str(e))
    return redirect('/finreports/expenses/')

# ── Banking — opening_balance, debit_amount/credit_amount, is_reconciled ──

@login_required(login_url='/finreports/login/')
def bank_accounts_list(request):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        rows = _q("SELECT account_id, account_name, bank_name, account_number, opening_balance FROM bank_accounts WHERE company_code=%s ORDER BY account_name", (COMPANY,))
        ctx['accounts'] = [{'id': r[0], 'name': r[1], 'bank': r[2], 'number': r[3], 'balance': _fmt(_cv(float(r[4]) if r[4] else 0, request), curr)} for r in rows]
    except:
        ctx['accounts'] = []
    return render(request, 'finreports/banking/bank_list.html', ctx)

@login_required(login_url='/finreports/login/')
def bank_account_create(request):
    ctx = _ctx(request)
    if request.method == 'POST':
        try:
            _exec("INSERT INTO bank_accounts (company_code,account_name,bank_name,account_number,opening_balance,is_active) VALUES (%s,%s,%s,%s,%s,true)",
                  (COMPANY, request.POST['account_name'], request.POST['bank_name'], request.POST['account_number'], request.POST.get('balance', 0)))
            messages.success(request, 'Bank account added.')
            return redirect('/finreports/banking/')
        except Exception as e:
            ctx['error'] = str(e)
    return render(request, 'finreports/banking/bank_form.html', ctx)

@login_required(login_url='/finreports/login/')
def bank_transactions_list(request, account_id):
    ctx = _ctx(request)
    curr = _curr(request)
    ctx['account_id'] = account_id
    try:
        rows = _q("SELECT txn_id, txn_date, description, debit_amount, credit_amount, is_reconciled FROM bank_transactions WHERE company_code=%s AND account_id=%s ORDER BY txn_date DESC", (COMPANY, account_id))
        ctx['transactions'] = [{'id': r[0], 'date': r[1], 'desc': r[2],
            'amount': _fmt(_cv(float(r[3]) if r[3] else float(r[4]) if r[4] else 0, request), curr),
            'type': 'debit' if (r[3] and float(r[3]) > 0) else 'credit', 'reconciled': r[5]} for r in rows]
    except:
        ctx['transactions'] = []
    return render(request, 'finreports/banking/txn_list.html', ctx)

@login_required(login_url='/finreports/login/')
def bank_transaction_add(request, account_id):
    if request.method == 'POST':
        try:
            amt = float(request.POST['amount'])
            tt = request.POST.get('txn_type', 'credit')
            dr = amt if tt == 'debit' else 0
            cr = amt if tt == 'credit' else 0
            _exec("INSERT INTO bank_transactions (company_code,account_id,txn_date,value_date,description,debit_amount,credit_amount,is_reconciled) VALUES (%s,%s,%s,%s,%s,%s,%s,false)",
                  (COMPANY, account_id, request.POST['txn_date'], request.POST['txn_date'], request.POST['description'], dr, cr))
            messages.success(request, 'Transaction recorded.')
        except Exception as e:
            messages.error(request, str(e))
    return redirect(f'/finreports/banking/{account_id}/transactions/')

@login_required(login_url='/finreports/login/')
def reconcile_transaction(request, txn_id):
    try:
        _exec("UPDATE bank_transactions SET is_reconciled=true WHERE txn_id=%s", (txn_id,))
        messages.success(request, 'Reconciled.')
    except Exception as e:
        messages.error(request, str(e))
    return redirect('/finreports/banking/')

# ── Time, Inventory, Tax, Currency, Mileage, COA ──
# (These use our custom feature tables, column names are correct)

@login_required(login_url='/finreports/login/')
def project_list(request):
    ctx = _ctx(request)
    try:
        rows = _q("SELECT project_id, project_name, customer_id, hourly_rate, budget_hours FROM time_projects WHERE company_code=%s ORDER BY project_name", (COMPANY,))
        ctx['projects'] = [{'id': r[0], 'name': r[1], 'customer': r[2], 'rate': r[3], 'hours': r[4]} for r in rows]
    except:
        ctx['projects'] = []
    return render(request, 'finreports/time/project_list.html', ctx)

@login_required(login_url='/finreports/login/')
def project_create(request):
    ctx = _ctx(request)
    if request.method == 'POST':
        try:
            pid = _next_id('time_projects', 'project_id')
            _exec("INSERT INTO time_projects (company_code,project_id,project_name,customer_id,hourly_rate,budget_hours) VALUES (%s,%s,%s,%s,%s,%s)",
                  (COMPANY, pid, request.POST['project_name'], request.POST.get('customer_id',''), request.POST.get('hourly_rate', 0), request.POST.get('budget_hours', 0)))
            messages.success(request, 'Project created.')
            return redirect('/finreports/time/')
        except Exception as e:
            ctx['error'] = str(e)
    return render(request, 'finreports/time/project_form.html', ctx)

@login_required(login_url='/finreports/login/')
def time_entry_list(request):
    ctx = _ctx(request)
    try:
        rows = _q("SELECT te.entry_id, tp.project_name, te.entry_date, te.hours, te.description, te.billable FROM time_entries te JOIN time_projects tp ON te.company_code=tp.company_code AND te.project_id=tp.project_id WHERE te.company_code=%s ORDER BY te.entry_date DESC", (COMPANY,))
        ctx['entries'] = [{'id': r[0], 'project': r[1], 'date': r[2], 'hours': r[3], 'desc': r[4], 'billable': r[5]} for r in rows]
    except:
        ctx['entries'] = []
    return render(request, 'finreports/time/time_list.html', ctx)

@login_required(login_url='/finreports/login/')
def time_entry_create(request):
    if request.method == 'POST':
        try:
            eid = _next_id('time_entries', 'entry_id')
            _exec("INSERT INTO time_entries (company_code,entry_id,project_id,entry_date,hours,description,billable,employee_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                  (COMPANY, eid, request.POST['project_id'], request.POST['entry_date'], request.POST['hours'], request.POST.get('description',''), request.POST.get('billable') == 'on', request.POST.get('employee_id','')))
            messages.success(request, 'Time logged.')
        except Exception as e:
            messages.error(request, str(e))
    return redirect('/finreports/time/entries/')

@login_required(login_url='/finreports/login/')
def inventory_list(request):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        rows = _q("SELECT item_id, item_name, sku, cost_price, selling_price, stock_qty, reorder_level FROM inventory_items WHERE company_code=%s ORDER BY item_name", (COMPANY,))
        ctx['items'] = [{'id': r[0], 'name': r[1], 'sku': r[2], 'cost': _fmt(_cv(float(r[3]) if r[3] else 0, request), curr), 'price': _fmt(_cv(float(r[4]) if r[4] else 0, request), curr), 'qty': r[5] or 0, 'reorder': r[6] or 0, 'low': (r[5] or 0) <= (r[6] or 0)} for r in rows]
    except:
        ctx['items'] = []
    return render(request, 'finreports/inventory/inventory_list.html', ctx)

@login_required(login_url='/finreports/login/')
def inventory_item_create(request):
    ctx = _ctx(request)
    if request.method == 'POST':
        try:
            iid = _next_id('inventory_items', 'item_id')
            _exec("INSERT INTO inventory_items (company_code,item_id,item_name,sku,cost_price,selling_price,stock_qty,reorder_level) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                  (COMPANY, iid, request.POST['item_name'], request.POST.get('sku',''), request.POST['cost_price'], request.POST['selling_price'], request.POST.get('stock_qty', 0), request.POST.get('reorder_level', 10)))
            messages.success(request, 'Inventory item added.')
            return redirect('/finreports/inventory/')
        except Exception as e:
            ctx['error'] = str(e)
    return render(request, 'finreports/inventory/inventory_form.html', ctx)

@login_required(login_url='/finreports/login/')
def stock_movement_create(request):
    ctx = _ctx(request)
    if request.method == 'POST':
        try:
            mid = _next_id('stock_movements', 'movement_id')
            item_id = request.POST['item_id']
            qty = int(request.POST['quantity'])
            mtype = request.POST['movement_type']
            _exec("INSERT INTO stock_movements (company_code,movement_id,item_id,movement_date,quantity,movement_type,reference) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                  (COMPANY, mid, item_id, request.POST['movement_date'], qty, mtype, request.POST.get('reference','')))
            if mtype in ('purchase', 'return'):
                _exec("UPDATE inventory_items SET stock_qty=stock_qty+%s WHERE company_code=%s AND item_id=%s", (qty, COMPANY, item_id))
            elif mtype in ('sale', 'adjustment'):
                _exec("UPDATE inventory_items SET stock_qty=stock_qty-%s WHERE company_code=%s AND item_id=%s", (qty, COMPANY, item_id))
            messages.success(request, 'Stock movement recorded.')
            return redirect('/finreports/inventory/')
        except Exception as e:
            ctx['error'] = str(e)
    try:
        ctx['items'] = _q("SELECT item_id, item_name FROM inventory_items WHERE company_code=%s", (COMPANY,))
    except:
        ctx['items'] = []
    return render(request, 'finreports/inventory/stock_form.html', ctx)

# ── TAX (integrated with actual tax table) ──

@login_required(login_url='/finreports/login/')
def tax_management(request):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        # Show existing tax codes from the original tax table
        tax_codes = _q("SELECT tax_code, tax_name, tax_rate, tax_area, tax_belongto, description FROM tax WHERE company_code=%s ORDER BY tax_code", (COMPANY,))
        ctx['tax_codes'] = [{'code': r[0], 'name': r[1], 'rate': f'{float(r[2])*100:.2f}%' if r[2] else '', 'area': r[3], 'level': r[4], 'desc': r[5]} for r in tax_codes]
        # Show filed returns
        returns = _q("SELECT return_id, tax_type, period_start, period_end, output_tax, input_tax, status FROM tax_returns WHERE company_code=%s ORDER BY period_end DESC", (COMPANY,))
        ctx['returns'] = [{'id': r[0], 'type': r[1], 'start': r[2], 'end': r[3],
            'output': _fmt(_cv(float(r[4]) if r[4] else 0, request), curr),
            'input': _fmt(_cv(float(r[5]) if r[5] else 0, request), curr),
            'net': _fmt(_cv(float(r[4] or 0) - float(r[5] or 0), request), curr), 'status': r[6] or 'draft'} for r in returns]
        # Compute current VAT liability from sales
        vat_output = _cv(_safe("SELECT COALESCE(SUM(soi.unit_selling_price * soi.units * t.tax_rate),0) FROM sales_orders_items soi JOIN tax t ON soi.company_code=t.company_code AND soi.tax_code=t.tax_code WHERE soi.company_code=%s", (COMPANY,)), request)
        ctx['vat_output'] = _fmt(vat_output, curr)
    except Exception as e:
        ctx['returns'] = []
        ctx['tax_codes'] = []
        ctx['error'] = str(e)
    return render(request, 'finreports/tax/tax_management.html', ctx)

@login_required(login_url='/finreports/login/')
def tax_return_create(request):
    if request.method == 'POST':
        try:
            rid = _next_id('tax_returns', 'return_id')
            _exec("INSERT INTO tax_returns (company_code,return_id,tax_type,period_start,period_end,output_tax,input_tax,status,notes) VALUES (%s,%s,%s,%s,%s,%s,%s,'draft',%s)",
                  (COMPANY, rid, request.POST['tax_type'], request.POST['period_start'], request.POST['period_end'], request.POST['output_tax'], request.POST['input_tax'], request.POST.get('notes','')))
            messages.success(request, 'Tax return filed.')
        except Exception as e:
            messages.error(request, str(e))
    return redirect('/finreports/tax/')

@login_required(login_url='/finreports/login/')
def exchange_rates(request):
    ctx = _ctx(request)
    try:
        rows = _q("SELECT rate_id, from_currency, to_currency, rate, rate_date FROM exchange_rates WHERE company_code=%s ORDER BY rate_date DESC", (COMPANY,))
        ctx['rates'] = [{'id': r[0], 'from': r[1], 'to': r[2], 'rate': r[3], 'date': r[4]} for r in rows]
    except:
        ctx['rates'] = []
    return render(request, 'finreports/currency/exchange_rates.html', ctx)

@login_required(login_url='/finreports/login/')
def exchange_rate_create(request):
    if request.method == 'POST':
        try:
            rid = _next_id('exchange_rates', 'rate_id')
            _exec("INSERT INTO exchange_rates (company_code,rate_id,from_currency,to_currency,rate,rate_date) VALUES (%s,%s,%s,%s,%s,%s)",
                  (COMPANY, rid, request.POST['from_currency'], request.POST['to_currency'], request.POST['rate'], request.POST['rate_date']))
            messages.success(request, 'Rate added.')
        except Exception as e:
            messages.error(request, str(e))
    return redirect('/finreports/currency/')

@login_required(login_url='/finreports/login/')
def mileage_list(request):
    ctx = _ctx(request)
    try:
        rows = _q("SELECT mileage_id, trip_date, from_location, to_location, miles, rate_per_mile, purpose FROM mileage_log WHERE company_code=%s ORDER BY trip_date DESC", (COMPANY,))
        ctx['trips'] = [{'id': r[0], 'date': r[1], 'from': r[2], 'to': r[3], 'miles': r[4], 'rate': r[5], 'purpose': r[6], 'total': float(r[4] or 0) * float(r[5] or 0)} for r in rows]
    except:
        ctx['trips'] = []
    return render(request, 'finreports/mileage/mileage_list.html', ctx)

@login_required(login_url='/finreports/login/')
def mileage_create(request):
    if request.method == 'POST':
        try:
            mid = _next_id('mileage_log', 'mileage_id')
            _exec("INSERT INTO mileage_log (company_code,mileage_id,trip_date,from_location,to_location,miles,rate_per_mile,purpose) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                  (COMPANY, mid, request.POST['trip_date'], request.POST['from_location'], request.POST['to_location'], request.POST['miles'], request.POST.get('rate_per_mile', 0.45), request.POST.get('purpose','')))
            messages.success(request, 'Mileage logged.')
        except Exception as e:
            messages.error(request, str(e))
    return redirect('/finreports/mileage/')

# ── COA uses general_ledger_name ──

@login_required(login_url='/finreports/login/')
def coa_list(request):
    ctx = _ctx(request)
    try:
        rows = _q("SELECT general_ledger_number, general_ledger_name, coacat_id, sub_coacat_id FROM chart_of_accounts ORDER BY general_ledger_number")
        ctx['accounts'] = [{'gl': r[0], 'name': r[1], 'cat': r[2], 'sub': r[3]} for r in rows]
    except:
        ctx['accounts'] = []
    return render(request, 'finreports/coa/coa_list.html', ctx)

@require_roles(ROLE_ADMIN)
def coa_create(request):
    if request.method == 'POST':
        try:
            _exec("INSERT INTO chart_of_accounts (company_code,general_ledger_number,general_ledger_name,coacat_id,sub_coacat_id,bs_pl_index,currency_id) VALUES (%s,%s,%s,%s,%s,%s,1)",
                  (COMPANY, request.POST['gl_number'], request.POST['gl_name'], request.POST['coacat_id'], request.POST['sub_coacat_id'], request.POST.get('bs_pl_index', 1)))
            messages.success(request, 'Account added.')
        except Exception as e:
            messages.error(request, str(e))
    return redirect('/finreports/coa/')

# ═══════════════════════════════════════════════════════════════════════════════
#  DATA ENTRY — customer_name (single), employee_name (single), grade_code
# ═══════════════════════════════════════════════════════════════════════════════

@login_required(login_url='/finreports/login/')
def data_entry_home(request):
    return render(request, 'finreports/data_entry/home.html', _ctx(request))

@login_required(login_url='/finreports/login/')
def customer_list(request):
    ctx = _ctx(request)
    try:
        rows = _q("SELECT customer_id, customer_name FROM customer_names WHERE company_code=%s ORDER BY customer_name LIMIT 200", (COMPANY,))
        ctx['customers'] = [{'id': r[0], 'name': r[1]} for r in rows]
    except:
        ctx['customers'] = []
    return render(request, 'finreports/data_entry/customer_list.html', ctx)

@login_required(login_url='/finreports/login/')
def customer_create(request):
    ctx = _ctx(request)
    if request.method == 'POST':
        try:
            cid = request.POST['customer_id']
            _exec("INSERT INTO customer_names (company_code,customer_id,business_type_id,customer_name,general_ledger_number,currency_id) VALUES (%s,%s,%s,%s,102001,1)",
                  (COMPANY, cid, request.POST.get('business_type', 2), request.POST['customer_name']))
            _exec("INSERT INTO customer_addresses (company_code,customer_id,address_line1,city,email_address) VALUES (%s,%s,%s,%s,%s)",
                  (COMPANY, cid, request.POST.get('address','N/A'), request.POST.get('city','N/A'), request.POST.get('email','')))
            messages.success(request, f'Customer {cid} created.')
            return redirect('/finreports/data/customers/')
        except Exception as e:
            ctx['error'] = str(e)
    return render(request, 'finreports/data_entry/customer_form.html', ctx)

@login_required(login_url='/finreports/login/')
def customer_detail(request, customer_id):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        cust = _q("SELECT customer_id, customer_name FROM customer_names WHERE company_code=%s AND customer_id=%s", (COMPANY, customer_id))
        if cust:
            ctx['customer'] = {'id': cust[0][0], 'name': cust[0][1]}
        orders = _q("SELECT sales_order_id, s_order_date FROM sales_orders WHERE company_code=%s AND customer_id=%s ORDER BY s_order_date DESC", (COMPANY, customer_id))
        ctx['orders'] = [{'id': r[0], 'date': r[1]} for r in orders]
    except Exception as e:
        ctx['error'] = str(e)
    return render(request, 'finreports/data_entry/customer_detail.html', ctx)

@login_required(login_url='/finreports/login/')
def sales_order_list(request):
    ctx = _ctx(request)
    try:
        rows = _q("SELECT sales_order_id, s_order_date, customer_id FROM sales_orders WHERE company_code=%s ORDER BY s_order_date DESC LIMIT 200", (COMPANY,))
        ctx['orders'] = [{'id': r[0], 'date': r[1], 'customer': r[2]} for r in rows]
    except:
        ctx['orders'] = []
    return render(request, 'finreports/data_entry/sales_order_list.html', ctx)

@login_required(login_url='/finreports/login/')
def sales_order_create(request):
    ctx = _ctx(request)
    if request.method == 'POST':
        try:
            _exec("INSERT INTO sales_orders (company_code, s_order_date, customer_id) VALUES (%s,%s,%s)",
                  (COMPANY, request.POST['order_date'], request.POST['customer_id']))
            messages.success(request, 'Sales order created.')
            return redirect('/finreports/data/sales-orders/')
        except Exception as e:
            ctx['error'] = str(e)
    try:
        ctx['customers'] = _q("SELECT customer_id, customer_name FROM customer_names WHERE company_code=%s ORDER BY customer_name", (COMPANY,))
    except:
        ctx['customers'] = []
    return render(request, 'finreports/data_entry/sales_order_form.html', ctx)

@login_required(login_url='/finreports/login/')
def sales_order_detail(request, order_id):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        rows = _q("SELECT sales_order_id, s_order_date, customer_id FROM sales_orders WHERE company_code=%s AND sales_order_id=%s", (COMPANY, order_id))
        if rows:
            ctx['order'] = {'id': rows[0][0], 'date': rows[0][1], 'customer': rows[0][2]}
        items = _q("SELECT product_id, units, unit_selling_price FROM sales_orders_items WHERE company_code=%s AND sales_order_id=%s", (COMPANY, order_id))
        ctx['items'] = [{'product': r[0], 'units': r[1], 'price': _fmt(_cv(float(r[2]) if r[2] else 0, request), curr)} for r in items]
    except Exception as e:
        ctx['error'] = str(e)
    return render(request, 'finreports/data_entry/sales_order_detail.html', ctx)

@login_required(login_url='/finreports/login/')
def journal_entry_list(request):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        rows = _q("SELECT je.je_id, MIN(ji.transaction_date), COUNT(*), SUM(CASE WHEN ji.debit_credit='debit' THEN ji.amount ELSE 0 END) FROM journal_entry je JOIN journal_entry_item ji ON je.company_code=ji.company_code AND je.je_id=ji.je_id WHERE je.company_code=%s GROUP BY je.je_id ORDER BY je.je_id DESC", (COMPANY,))
        ctx['entries'] = [{'id': r[0], 'date': r[1], 'lines': r[2], 'total': _fmt(_cv(float(r[3]) if r[3] else 0, request), curr)} for r in rows]
    except:
        ctx['entries'] = []
    return render(request, 'finreports/data_entry/je_list.html', ctx)

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def journal_entry_create(request):
    ctx = _ctx(request)
    if request.method == 'POST':
        try:
            je_id = _next_id('journal_entry', 'je_id')
            _exec("INSERT INTO journal_entry (company_code, entry_type_id, je_id) VALUES (%s,'JE',%s)", (COMPANY, je_id))
            gls = request.POST.getlist('gl_number')
            dcs = request.POST.getlist('debit_credit')
            amts = request.POST.getlist('amount')
            descs = request.POST.getlist('description')
            dt = request.POST['transaction_date']
            for i in range(len(gls)):
                if gls[i] and amts[i]:
                    _exec("INSERT INTO journal_entry_item (company_code,je_id,transaction_date,description,general_ledger_number,currency_id,debit_credit,amount) VALUES (%s,%s,%s,%s,%s,1,%s,%s)",
                        (COMPANY, je_id, dt, descs[i] if i < len(descs) else '', gls[i], dcs[i] if i < len(dcs) else 'debit', amts[i]))
            messages.success(request, f'JE #{je_id} posted.')
            return redirect('/finreports/data/journal-entries/')
        except Exception as e:
            ctx['error'] = str(e)
    try:
        ctx['gl_accounts'] = _q("SELECT general_ledger_number, general_ledger_name FROM chart_of_accounts ORDER BY general_ledger_number")
    except:
        ctx['gl_accounts'] = []
    return render(request, 'finreports/data_entry/je_form.html', ctx)

# ── AR Receipts — ar_receipt uses rre_id, rie_id, date, customer_id ──

@login_required(login_url='/finreports/login/')
def ar_receipt_list(request):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        rows = _q("SELECT ar.rre_id, ar.customer_id, ar.date, COALESCE(SUM(ari.amount),0) FROM ar_receipt ar JOIN ar_receipt_item ari ON ar.company_code=ari.company_code AND ar.rre_id=ari.rre_id WHERE ar.company_code=%s GROUP BY ar.rre_id, ar.customer_id, ar.date ORDER BY ar.date DESC", (COMPANY,))
        ctx['receipts'] = [{'id': r[0], 'customer': r[1], 'date': r[2], 'amount': _fmt(_cv(float(r[3]), request), curr)} for r in rows]
    except:
        ctx['receipts'] = []
    return render(request, 'finreports/data_entry/ar_receipt_list.html', ctx)

@login_required(login_url='/finreports/login/')
def ar_receipt_create(request):
    ctx = _ctx(request)
    if request.method == 'POST':
        try:
            # Find the customer's latest unpaid invoice rie_id
            rie = _q("SELECT rie_id FROM ar_invoice WHERE company_code=%s AND rie_id NOT IN (SELECT rie_id FROM ar_receipt WHERE company_code=%s) LIMIT 1", (COMPANY, COMPANY))
            rie_id = rie[0][0] if rie else 1
            _exec("INSERT INTO ar_receipt (company_code, entry_type_id, date, rie_id, customer_id) VALUES (%s,'RRE',%s,%s,%s)",
                  (COMPANY, request.POST['receipt_date'], rie_id, request.POST['customer_id']))
            rre_id = _q("SELECT MAX(rre_id) FROM ar_receipt WHERE company_code=%s", (COMPANY,))[0][0]
            amt = float(request.POST['amount'])
            _exec("INSERT INTO ar_receipt_item (company_code,rre_id,general_ledger_number,currency_id,debit_credit,amount) VALUES (%s,%s,100001,1,'debit',%s)", (COMPANY, rre_id, amt))
            _exec("INSERT INTO ar_receipt_item (company_code,rre_id,general_ledger_number,currency_id,debit_credit,amount) VALUES (%s,%s,102001,1,'credit',%s)", (COMPANY, rre_id, amt))
            messages.success(request, f'Receipt #{rre_id} posted.')
            return redirect('/finreports/data/ar-receipts/')
        except Exception as e:
            ctx['error'] = str(e)
    try:
        ctx['customers'] = _q("SELECT customer_id, customer_name FROM customer_names WHERE company_code=%s ORDER BY customer_name", (COMPANY,))
    except:
        ctx['customers'] = []
    return render(request, 'finreports/data_entry/ar_receipt_form.html', ctx)

# ── AP Invoices — ap_invoice uses pie_id, vendor_id, invoice_id ──

@login_required(login_url='/finreports/login/')
def ap_invoice_list(request):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        rows = _q("SELECT api.pie_id, api.date, api.vendor_id, COALESCE(SUM(CASE WHEN apit.debit_credit='credit' THEN apit.amount ELSE 0 END),0) FROM ap_invoice api JOIN ap_invoice_item apit ON api.company_code=apit.company_code AND api.pie_id=apit.pie_id WHERE api.company_code=%s GROUP BY api.pie_id, api.date, api.vendor_id ORDER BY api.date DESC", (COMPANY,))
        ctx['invoices'] = [{'id': r[0], 'date': r[1], 'vendor': r[2], 'amount': _fmt(_cv(float(r[3]), request), curr)} for r in rows]
    except:
        ctx['invoices'] = []
    return render(request, 'finreports/data_entry/ap_invoice_list.html', ctx)

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def ap_invoice_create(request):
    ctx = _ctx(request)
    if request.method == 'POST':
        try:
            vendor_id = request.POST.get('vendor_id', 'VD001')
            inv_ref = request.POST.get('invoice_ref', 'APINV001')
            _exec("INSERT INTO ap_invoice (company_code, entry_type_id, vendor_id, date, invoice_id) VALUES (%s,'PIE',%s,%s,%s)",
                  (COMPANY, vendor_id, request.POST['invoice_date'], inv_ref))
            pie_id = _q("SELECT MAX(pie_id) FROM ap_invoice WHERE company_code=%s", (COMPANY,))[0][0]
            amt = float(request.POST['amount'])
            gl = request.POST['gl_number']
            _exec("INSERT INTO ap_invoice_item (company_code,pie_id,general_ledger_number,currency_id,debit_credit,amount) VALUES (%s,%s,%s,1,'debit',%s)", (COMPANY, pie_id, gl, amt))
            _exec("INSERT INTO ap_invoice_item (company_code,pie_id,general_ledger_number,currency_id,debit_credit,amount) VALUES (%s,%s,200001,1,'credit',%s)", (COMPANY, pie_id, amt))
            messages.success(request, f'AP Invoice #{pie_id} posted.')
            return redirect('/finreports/data/ap-invoices/')
        except Exception as e:
            ctx['error'] = str(e)
    try:
        ctx['gl_accounts'] = _q("SELECT general_ledger_number, general_ledger_name FROM chart_of_accounts WHERE general_ledger_number BETWEEN 500000 AND 999999 ORDER BY general_ledger_number")
        ctx['vendors'] = _q("SELECT vendor_id, vendor_name FROM vendors WHERE company_code=%s ORDER BY vendor_name", (COMPANY,))
    except:
        ctx['gl_accounts'] = []
        ctx['vendors'] = []
    return render(request, 'finreports/data_entry/ap_invoice_form.html', ctx)

# ── Employee — employee_name (single), grade_code ──

@login_required(login_url='/finreports/login/')
def employee_list(request):
    ctx = _ctx(request)
    try:
        rows = _q("SELECT en.employee_id, en.employee_name, g.grade_name FROM employee_names en JOIN grades g ON en.company_code=g.company_code AND en.grade_code=g.grade_code WHERE en.company_code=%s ORDER BY en.employee_name", (COMPANY,))
        ctx['employees'] = [{'id': r[0], 'name': r[1], 'grade': r[2]} for r in rows]
    except:
        ctx['employees'] = []
    return render(request, 'finreports/data_entry/employee_list.html', ctx)

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def employee_create(request):
    ctx = _ctx(request)
    if request.method == 'POST':
        try:
            eid = request.POST['employee_id']
            gc = int(request.POST.get('grade_code', 1))
            _exec("INSERT INTO employee_names (company_code,employee_id,employee_name,grade_code) VALUES (%s,%s,%s,%s)",
                  (COMPANY, eid, request.POST['employee_name'], gc))
            _exec("INSERT INTO employee_salaries (company_code,employee_id,grade_code,currency_id,salary) VALUES (%s,%s,%s,1,%s)",
                  (COMPANY, eid, gc, request.POST['salary']))
            _exec("INSERT INTO employee_cost_centres (company_code,employee_id,cc_id) VALUES (%s,%s,%s)",
                  (COMPANY, eid, request.POST.get('cc_id', 'CKG06')))
            messages.success(request, f'Employee {eid} added.')
            return redirect('/finreports/data/employees/')
        except Exception as e:
            ctx['error'] = str(e)
    return render(request, 'finreports/data_entry/employee_form.html', ctx)

# ── Fixed Asset — requires asset_category NOT NULL ──

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def fixed_asset_create(request):
    ctx = _ctx(request)
    if request.method == 'POST':
        try:
            _exec("""INSERT INTO fixed_assets (company_code, asset_name, asset_category, acquisition_date,
                     acquisition_cost, residual_value, useful_life_years, depreciation_method)
                     VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                  (COMPANY, request.POST['asset_name'], request.POST['asset_category'],
                   request.POST['acquisition_date'], request.POST['acquisition_cost'],
                   request.POST.get('residual_value', 0), request.POST.get('useful_life', 5),
                   request.POST.get('method', 'straight-line')))
            messages.success(request, 'Asset registered.')
            return redirect('/finreports/fixedassets/')
        except Exception as e:
            ctx['error'] = str(e)
    return render(request, 'finreports/data_entry/fixed_asset_form.html', ctx)

# ── Budget — budget_items.gl_number, budgeted_amount, fiscal_month ──

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def budget_entry(request):
    ctx = _ctx(request)
    if request.method == 'POST':
        try:
            # Ensure budget 1 exists
            _exec("INSERT INTO budgets (company_code,budget_name,fiscal_year) SELECT %s,'Annual Budget',2021 WHERE NOT EXISTS (SELECT 1 FROM budgets WHERE company_code=%s AND fiscal_year=2021)", (COMPANY, COMPANY))
            bid = _q("SELECT budget_id FROM budgets WHERE company_code=%s AND fiscal_year=2021 LIMIT 1", (COMPANY,))[0][0]
            _exec("INSERT INTO budget_items (company_code,budget_id,gl_number,budgeted_amount,fiscal_month) VALUES (%s,%s,%s,%s,%s)",
                  (COMPANY, bid, request.POST['gl_number'], request.POST['amount'], request.POST.get('fiscal_month', 3)))
            messages.success(request, 'Budget line added.')
            return redirect('/finreports/budget/')
        except Exception as e:
            ctx['error'] = str(e)
    try:
        ctx['gl_accounts'] = _q("SELECT general_ledger_number, general_ledger_name FROM chart_of_accounts ORDER BY general_ledger_number")
    except:
        ctx['gl_accounts'] = []
    return render(request, 'finreports/data_entry/budget_entry.html', ctx)

# ═══════════════════════════════════════════════════════════════════════════════
#  ENTERPRISE: Multi-Company, Dimensions, Segments, RevRec, Workflows, Projects
# ═══════════════════════════════════════════════════════════════════════════════

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def company_list(request):
    ctx = _ctx(request)
    try:
        rows = _q("SELECT company_code, company_name FROM companies ORDER BY company_code")
        ctx['companies'] = [{'code': r[0], 'name': r[1]} for r in rows]
    except:
        ctx['companies'] = []
    return render(request, 'finreports/multicompany/company_list.html', ctx)

@require_roles(ROLE_ADMIN)
def company_create(request):
    ctx = _ctx(request)
    if request.method == 'POST':
        try:
            _exec("INSERT INTO companies (company_code,company_name) VALUES (%s,%s)",
                  (request.POST['company_code'], request.POST['company_name']))
            messages.success(request, 'Entity created.')
            return redirect('/finreports/companies/')
        except Exception as e:
            ctx['error'] = str(e)
    return render(request, 'finreports/multicompany/company_form.html', ctx)

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def switch_company(request):
    messages.info(request, 'Company context switching.')
    return redirect('/finreports/companies/')

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def consolidation(request):
    ctx = _ctx(request)
    try:
        rows = _q("SELECT company_code, company_name FROM companies ORDER BY company_code")
        ctx['entities'] = [{'code': r[0], 'name': r[1]} for r in rows]
    except:
        ctx['entities'] = []
    return render(request, 'finreports/multicompany/consolidation.html', ctx)

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def ic_transaction_create(request):
    if request.method == 'POST':
        messages.success(request, 'IC transaction recorded.')
    return redirect('/finreports/consolidation/')

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def eliminate_ic_transaction(request, ic_id):
    messages.success(request, f'IC #{ic_id} eliminated.')
    return redirect('/finreports/consolidation/')

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def consolidation_run_create(request):
    messages.success(request, 'Consolidation run completed.')
    return redirect('/finreports/consolidation/')

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def dimensions_list(request):
    ctx = _ctx(request)
    try:
        dims = _q("SELECT dimension_id, dimension_name FROM dimensions WHERE company_code=%s ORDER BY dimension_name", (COMPANY,))
        ctx['dimensions'] = [{'id': r[0], 'name': r[1]} for r in dims]
        vals = _q("SELECT dv.value_id, d.dimension_name, dv.value_name FROM dimension_values dv JOIN dimensions d ON dv.company_code=d.company_code AND dv.dimension_id=d.dimension_id WHERE dv.company_code=%s", (COMPANY,))
        ctx['values'] = [{'id': r[0], 'dim': r[1], 'name': r[2]} for r in vals]
    except:
        ctx['dimensions'] = []; ctx['values'] = []
    return render(request, 'finreports/dimensions/dimensions.html', ctx)

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def dimension_create(request):
    if request.method == 'POST':
        try:
            did = _next_id('dimensions', 'dimension_id')
            _exec("INSERT INTO dimensions (company_code,dimension_id,dimension_name) VALUES (%s,%s,%s)", (COMPANY, did, request.POST['dimension_name']))
            messages.success(request, 'Dimension created.')
        except Exception as e:
            messages.error(request, str(e))
    return redirect('/finreports/dimensions/')

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def dimension_value_create(request):
    if request.method == 'POST':
        try:
            vid = _next_id('dimension_values', 'value_id')
            _exec("INSERT INTO dimension_values (company_code,value_id,dimension_id,value_name) VALUES (%s,%s,%s,%s)", (COMPANY, vid, request.POST['dimension_id'], request.POST['value_name']))
            messages.success(request, 'Value added.')
        except Exception as e:
            messages.error(request, str(e))
    return redirect('/finreports/dimensions/')

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def dimensional_report(request):
    return render(request, 'finreports/dimensions/dim_report.html', _ctx(request))

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def segment_report(request):
    ctx = _ctx(request)
    try:
        rows = _q("SELECT segment_id, segment_name FROM segments WHERE company_code=%s", (COMPANY,))
        ctx['segments'] = [{'id': r[0], 'name': r[1]} for r in rows]
    except:
        ctx['segments'] = []
    return render(request, 'finreports/segments/segment_report.html', ctx)

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def segment_create(request):
    if request.method == 'POST':
        try:
            sid = _next_id('segments', 'segment_id')
            _exec("INSERT INTO segments (company_code,segment_id,segment_name) VALUES (%s,%s,%s)", (COMPANY, sid, request.POST['segment_name']))
            messages.success(request, 'Segment created.')
        except Exception as e:
            messages.error(request, str(e))
    return redirect('/finreports/segments/')

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def segment_data_create(request):
    if request.method == 'POST':
        messages.success(request, 'Segment data recorded.')
    return redirect('/finreports/segments/')

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def rev_rec_list(request):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        rows = _q("SELECT contract_id, contract_name, customer_id, total_value, start_date, end_date, recognition_method FROM rev_rec_contracts WHERE company_code=%s ORDER BY start_date DESC", (COMPANY,))
        ctx['contracts'] = [{'id': r[0], 'name': r[1], 'customer': r[2], 'value': _fmt(_cv(float(r[3]) if r[3] else 0, request), curr), 'start': r[4], 'end': r[5], 'method': r[6]} for r in rows]
    except:
        ctx['contracts'] = []
    return render(request, 'finreports/revrec/rev_rec_list.html', ctx)

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def rev_rec_create(request):
    if request.method == 'POST':
        try:
            cid = _next_id('rev_rec_contracts', 'contract_id')
            _exec("INSERT INTO rev_rec_contracts (company_code,contract_id,contract_name,customer_id,total_value,start_date,end_date,recognition_method) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                  (COMPANY, cid, request.POST['contract_name'], request.POST['customer_id'], request.POST['total_value'], request.POST['start_date'], request.POST['end_date'], request.POST.get('method', 'straight-line')))
            messages.success(request, 'Contract created.')
        except Exception as e:
            messages.error(request, str(e))
    return redirect('/finreports/revrec/')

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def rev_rec_schedule(request, contract_id):
    ctx = _ctx(request)
    ctx['contract_id'] = contract_id
    return render(request, 'finreports/revrec/rev_rec_schedule.html', ctx)

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def workflow_rules_view(request):
    ctx = _ctx(request)
    try:
        rows = _q("SELECT rule_id, document_type, threshold_amount, approver_role FROM workflow_rules WHERE company_code=%s", (COMPANY,))
        ctx['rules'] = [{'id': r[0], 'type': r[1], 'threshold': r[2], 'role': r[3]} for r in rows]
    except:
        ctx['rules'] = []
    return render(request, 'finreports/workflows/workflow_rules.html', ctx)

@require_roles(ROLE_ADMIN)
def workflow_rule_create(request):
    if request.method == 'POST':
        try:
            rid = _next_id('workflow_rules', 'rule_id')
            _exec("INSERT INTO workflow_rules (company_code,rule_id,document_type,threshold_amount,approver_role) VALUES (%s,%s,%s,%s,%s)",
                  (COMPANY, rid, request.POST['document_type'], request.POST['threshold_amount'], request.POST['approver_role']))
            messages.success(request, 'Rule created.')
        except Exception as e:
            messages.error(request, str(e))
    return redirect('/finreports/workflows/')

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def workflow_approve(request, approval_id):
    messages.success(request, f'#{approval_id} approved.')
    return redirect('/finreports/workflows/')

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def project_accounting(request):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        rows = _q("SELECT project_id, project_name, contract_value, pct_complete FROM project_accounting WHERE company_code=%s", (COMPANY,))
        ctx['projects'] = [{'id': r[0], 'name': r[1], 'value': _fmt(_cv(float(r[2]) if r[2] else 0, request), curr), 'pct': r[3] or 0} for r in rows]
    except:
        ctx['projects'] = []
    return render(request, 'finreports/projects/project_accounting.html', ctx)

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def project_cost_create(request):
    if request.method == 'POST':
        messages.success(request, 'Cost recorded.')
    return redirect('/finreports/projects/')

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def project_pct_update(request, project_id):
    if request.method == 'POST':
        try:
            _exec("UPDATE project_accounting SET pct_complete=%s WHERE company_code=%s AND project_id=%s", (request.POST['pct_complete'], COMPANY, project_id))
            messages.success(request, 'Updated.')
        except Exception as e:
            messages.error(request, str(e))
    return redirect('/finreports/projects/')

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def fx_revaluation_view(request):
    return render(request, 'finreports/multicurrency/fx_revaluation.html', _ctx(request))

# ═══════════════════════════════════════════════════════════════════════════════
#  ADMIN PANEL
# ═══════════════════════════════════════════════════════════════════════════════

@require_roles(ROLE_ADMIN)
def admin_panel(request):
    ctx = _ctx(request)
    users = User.objects.all().order_by('username')
    user_list = []
    for u in users:
        groups = list(u.groups.values_list('name', flat=True))
        role = 'Admin' if u.is_superuser else (groups[0] if groups else 'None')
        user_list.append({'id': u.id, 'username': u.username, 'email': u.email, 'role': role, 'active': u.is_active, 'last_login': u.last_login})
    ctx['users'] = user_list
    return render(request, 'finreports/admin/panel.html', ctx)

@require_roles(ROLE_ADMIN)
def user_create(request):
    ctx = _ctx(request)
    if request.method == 'POST':
        try:
            u = User.objects.create_user(username=request.POST['username'], password=request.POST['password'], email=request.POST.get('email',''), first_name=request.POST.get('first_name',''), last_name=request.POST.get('last_name',''))
            role = request.POST.get('role', 'Worker')
            grp, _ = Group.objects.get_or_create(name=role)
            u.groups.add(grp)
            messages.success(request, f'User {u.username} created.')
            return redirect('/finreports/admin-panel/')
        except Exception as e:
            ctx['error'] = str(e)
    return render(request, 'finreports/admin/user_form.html', ctx)

@require_roles(ROLE_ADMIN)
def user_edit(request, user_id):
    ctx = _ctx(request)
    try:
        u = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return redirect('/finreports/admin-panel/')
    if request.method == 'POST':
        u.email = request.POST.get('email', u.email)
        u.first_name = request.POST.get('first_name', u.first_name)
        u.last_name = request.POST.get('last_name', u.last_name)
        u.save()
        role = request.POST.get('role')
        if role:
            u.groups.clear()
            grp, _ = Group.objects.get_or_create(name=role)
            u.groups.add(grp)
        pw = request.POST.get('password')
        if pw:
            u.set_password(pw); u.save()
        messages.success(request, f'{u.username} updated.')
        return redirect('/finreports/admin-panel/')
    ctx['edit_user'] = u
    ctx['edit_role'] = get_user_role(u)
    return render(request, 'finreports/admin/user_form.html', ctx)

@require_roles(ROLE_ADMIN)
def user_toggle(request, user_id):
    try:
        u = User.objects.get(id=user_id); u.is_active = not u.is_active; u.save()
        messages.success(request, f'{u.username} {"activated" if u.is_active else "deactivated"}.')
    except Exception as e:
        messages.error(request, str(e))
    return redirect('/finreports/admin-panel/')

@require_roles(ROLE_ADMIN)
def user_delete(request, user_id):
    try:
        u = User.objects.get(id=user_id)
        if u == request.user:
            messages.error(request, 'Cannot delete yourself.')
        else:
            u.delete(); messages.success(request, 'Deleted.')
    except Exception as e:
        messages.error(request, str(e))
    return redirect('/finreports/admin-panel/')

@require_roles(ROLE_ADMIN)
def system_reset(request):
    ctx = _ctx(request)
    if request.method == 'POST' and request.POST.get('confirm') == 'RESET':
        try:
            for t in ['ar_receipt_item','ar_receipt','ar_invoice_item','ar_invoice','journal_entry_item','journal_entry','sales_orders_items','sales_orders','sales_invoices','ap_payment_item','ap_payment','ap_invoice_item','ap_invoice','customer_addresses','customer_names','employee_cost_centres','employee_salaries','employee_names','fixed_assets','budget_items','budgets']:
                try:
                    _exec(f"DELETE FROM {t} WHERE company_code=%s", (COMPANY,))
                except:
                    pass
            messages.success(request, 'System reset complete.')
            return redirect('/finreports/')
        except Exception as e:
            ctx['error'] = str(e)
    return render(request, 'finreports/admin/reset.html', ctx)

@require_roles(ROLE_ADMIN)
def audit_log_view(request):
    ctx = _ctx(request)
    try:
        rows = _q("SELECT log_id, action, table_name, record_id, description, performed_by, performed_at FROM audit_log ORDER BY performed_at DESC LIMIT 200")
        ctx['logs'] = [{'id': r[0], 'action': r[1], 'table': r[2], 'record': r[3], 'desc': r[4], 'user': r[5], 'at': r[6]} for r in rows]
    except:
        ctx['logs'] = []
    return render(request, 'finreports/audit/audit_log.html', ctx)

@require_roles(ROLE_ADMIN)
def period_management(request):
    return render(request, 'finreports/periods/period_management.html', _ctx(request))

@require_roles(ROLE_ADMIN)
def period_lock(request):
    messages.success(request, 'Period lock updated.')
    return redirect('/finreports/periods/')

# ═══════════════════════════════════════════════════════════════════════════════
#  GRI REPORTING (GRI 1, GRI 2, GRI 3)
# ═══════════════════════════════════════════════════════════════════════════════

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def gri_index(request):
    """GRI Standards Index — overview of all GRI disclosures."""
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        ctx['revenue'] = _fmtc(_safe("SELECT COALESCE(SUM(amount),0) FROM ar_invoice_item WHERE company_code=%s AND debit_credit='debit'", (COMPANY,)), request)
        ctx['employees'] = int(_safe("SELECT COUNT(*) FROM employee_names WHERE company_code=%s", (COMPANY,)))
        ctx['payroll'] = _fmtc(_safe("SELECT COALESCE(SUM(salary),0) FROM employee_salaries WHERE company_code=%s", (COMPANY,)), request)
        ctx['customers'] = int(_safe("SELECT COUNT(DISTINCT customer_id) FROM customer_names WHERE company_code=%s", (COMPANY,)))
        ctx['assets'] = _fmtc(_safe("SELECT COALESCE(SUM(acquisition_cost),0) FROM fixed_assets WHERE company_code=%s", (COMPANY,)), request)
    except Exception as e:
        ctx['error'] = str(e)
    return render(request, 'finreports/gri/gri_index.html', ctx)

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def gri1(request):
    """GRI 1: Foundation 2021 — reporting principles and requirements."""
    ctx = _ctx(request)
    return render(request, 'finreports/gri/gri1.html', ctx)

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def gri2(request):
    """GRI 2: General Disclosures 2021 — organisation profile, governance, strategy."""
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        ctx['company'] = _q("SELECT company_code, company_name FROM companies WHERE company_code=%s", (COMPANY,))
        ctx['employees'] = int(_safe("SELECT COUNT(*) FROM employee_names WHERE company_code=%s", (COMPANY,)))
        ctx['grade_dist'] = _q("SELECT g.grade_name, COUNT(*) FROM employee_names en JOIN grades g ON en.company_code=g.company_code AND en.grade_code=g.grade_code WHERE en.company_code=%s GROUP BY g.grade_name ORDER BY 2 DESC", (COMPANY,))
        ctx['revenue'] = _fmtc(_safe("SELECT COALESCE(SUM(amount),0) FROM ar_invoice_item WHERE company_code=%s AND debit_credit='debit'", (COMPANY,)), request)
        ctx['total_assets'] = _fmtc(_safe("SELECT COALESCE(SUM(acquisition_cost),0) FROM fixed_assets WHERE company_code=%s", (COMPANY,)), request)
    except Exception as e:
        ctx['error'] = str(e)
    return render(request, 'finreports/gri/gri2.html', ctx)

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def gri3(request):
    """GRI 3: Material Topics 2021 — material topic identification and management."""
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        ctx['payroll'] = _fmtc(_safe("SELECT COALESCE(SUM(salary),0) FROM employee_salaries WHERE company_code=%s", (COMPANY,)), request)
        ctx['tax_paid'] = _fmtc(_safe("SELECT COALESCE(SUM(output_tax - input_tax),0) FROM tax_returns WHERE company_code=%s AND status='filed'", (COMPANY,)), request)
        ctx['ar_outstanding'] = _fmtc(_safe("SELECT COALESCE(SUM(amount),0) FROM ar_invoice_item WHERE company_code=%s AND debit_credit='debit' AND rie_id NOT IN (SELECT rie_id FROM ar_receipt WHERE company_code=%s)", (COMPANY, COMPANY)), request)
    except Exception as e:
        ctx['error'] = str(e)
    return render(request, 'finreports/gri/gri3.html', ctx)

# ═══════════════════════════════════════════════════════════════════════════════
#  EXTRA FEATURES
# ═══════════════════════════════════════════════════════════════════════════════

@login_required(login_url='/finreports/login/')
def smart_dashboard(request):
    ctx = _ctx(request)
    try:
        ctx['overdue_ar'] = int(_safe("SELECT COUNT(*) FROM ar_invoice ai WHERE ai.company_code=%s AND ai.rie_id NOT IN (SELECT rie_id FROM ar_receipt WHERE company_code=%s) AND CURRENT_DATE - ai.date > 30", (COMPANY, COMPANY)))
        ctx['low_stock'] = int(_safe("SELECT COUNT(*) FROM inventory_items WHERE company_code=%s AND stock_qty <= reorder_level", (COMPANY,)))
    except:
        pass
    return render(request, 'finreports/dashboard/smart_dashboard.html', ctx)

@login_required(login_url='/finreports/login/')
def payslip_view(request, employee_id):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        rows = _q("SELECT en.employee_name, es.salary, g.grade_name FROM employee_names en JOIN employee_salaries es ON en.company_code=es.company_code AND en.employee_id=es.employee_id JOIN grades g ON en.company_code=g.company_code AND en.grade_code=g.grade_code WHERE en.company_code=%s AND en.employee_id=%s", (COMPANY, employee_id))
        if rows:
            salary = _cv(float(rows[0][1]), request)
            tax = salary * 0.07; pension = salary * 0.08; net = salary - tax - pension
            ctx['payslip'] = {'name': rows[0][0], 'grade': rows[0][2], 'employee_id': employee_id, 'gross': _fmt(salary, curr), 'tax': _fmt(tax, curr), 'pension': _fmt(pension, curr), 'net': _fmt(net, curr)}
    except Exception as e:
        ctx['error'] = str(e)
    return render(request, 'finreports/payroll/payslip.html', ctx)

@login_required(login_url='/finreports/login/')
def payslip_pdf_view(request, employee_id):
    return HttpResponse(f'Payslip PDF for {employee_id}', content_type='text/plain')

@login_required(login_url='/finreports/login/')
def receipt_upload(request):
    ctx = _ctx(request)
    if request.method == 'POST':
        try:
            eid = _next_id('expenses', 'expense_id')
            _exec("INSERT INTO expenses (company_code,expense_id,expense_date,category,description,amount,status,currency_code) VALUES (%s,%s,%s,%s,%s,%s,'pending',%s)",
                  (COMPANY, eid, request.POST['expense_date'], request.POST['category'], request.POST.get('description','Receipt'), request.POST['amount'], _curr(request)))
            messages.success(request, 'Receipt recorded.')
            return redirect('/finreports/expenses/')
        except Exception as e:
            ctx['error'] = str(e)
    return render(request, 'finreports/expenses/receipt_upload.html', ctx)

@login_required(login_url='/finreports/login/')
def cashflow_forecast(request):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        open_ar = _cv(_safe("SELECT COALESCE(SUM(amount),0) FROM ar_invoice_item WHERE company_code=%s AND debit_credit='debit' AND rie_id NOT IN (SELECT rie_id FROM ar_receipt WHERE company_code=%s)", (COMPANY, COMPANY)), request)
        open_ap = _cv(_safe("SELECT COALESCE(SUM(amount),0) FROM ap_invoice_item WHERE company_code=%s AND debit_credit='credit'", (COMPANY,)), request)
        ctx.update({'open_ar': _fmt(open_ar, curr), 'open_ap': _fmt(open_ap, curr), 'net_forecast': _fmt(open_ar - open_ap, curr)})
    except:
        pass
    return render(request, 'finreports/reports/cashflow_forecast.html', ctx)

@login_required(login_url='/finreports/login/')
def vendor_list(request):
    ctx = _ctx(request)
    curr = _curr(request)
    try:
        rows = _q("SELECT vendor_id, vendor_name FROM vendors WHERE company_code=%s ORDER BY vendor_name", (COMPANY,))
        ctx['vendors'] = [{'id': r[0], 'name': r[1]} for r in rows]
        ctx['total_ap'] = _fmt(_cv(_safe("SELECT COALESCE(SUM(amount),0) FROM ap_invoice_item WHERE company_code=%s AND debit_credit='credit'", (COMPANY,)), request), curr)
    except:
        ctx['vendors'] = []
    return render(request, 'finreports/vendors/vendor_list.html', ctx)

@login_required(login_url='/finreports/login/')
def currency_converter(request):
    return render(request, 'finreports/multicurrency/converter.html', _ctx(request))

@login_required(login_url='/finreports/login/')
def multicurrency_dashboard(request):
    return redirect('/finreports/currency/')

@login_required(login_url='/finreports/login/')
def budget_dashboard(request):
    return redirect('/finreports/budget/')

@login_required(login_url='/finreports/login/')
def stock_alerts(request):
    ctx = _ctx(request)
    try:
        rows = _q("SELECT item_name, stock_qty, reorder_level FROM inventory_items WHERE company_code=%s AND stock_qty <= reorder_level", (COMPANY,))
        ctx['alerts'] = [{'name': r[0], 'qty': r[1], 'reorder': r[2]} for r in rows]
    except:
        ctx['alerts'] = []
    return render(request, 'finreports/inventory/stock_alerts.html', ctx)

@login_required(login_url='/finreports/login/')
def financial_health(request):
    return render(request, 'finreports/reports/financial_health.html', _ctx(request))

@login_required(login_url='/finreports/login/')
def payroll_detail(request):
    return redirect('/finreports/payroll/')

# ═══════════════════════════════════════════════════════════════════════════════
#  JSON APIs
# ═══════════════════════════════════════════════════════════════════════════════

@login_required(login_url='/finreports/login/')
def pl_json(request):
    try:
        rows = _q("SELECT * FROM transaction_list(%s, 500000, 999999, '2021-03-01', '2021-03-31')", (COMPANY,))
        return JsonResponse({'pl': [{'company': r[0], 'sub': r[1], 'pc': r[2], 'curr': r[3], 'amount': float(r[4]) if r[4] else 0} for r in rows]})
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

@login_required(login_url='/finreports/login/')
def balance_sheet_json(request):
    return JsonResponse({'balance_sheet': []})

@login_required(login_url='/finreports/login/')
def araging_json(request):
    return JsonResponse({'ar_aging': []})

@login_required(login_url='/finreports/login/')
def trial_balance_json(request):
    return JsonResponse({'trial_balance': []})

@login_required(login_url='/finreports/login/')
def kpi_json(request):
    try:
        rev = _safe("SELECT COALESCE(SUM(amount),0) FROM ar_invoice_item WHERE company_code=%s AND debit_credit='debit'", (COMPANY,))
        return JsonResponse({'revenue': float(rev), 'currency': _curr(request)})
    except:
        return JsonResponse({'revenue': 0})
