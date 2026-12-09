import csv
import io
from decimal import Decimal
from django.db.models import Sum
from .models import DailyBilling, Purchase, Expense, CashLedger
from .billing_services import compute_billing_day_summary


def _dec(val):
    return Decimal(str(val or '0.00')).quantize(Decimal('0.01'))


def compute_daily_report(target_date):
    billing = DailyBilling.objects.filter(date=target_date).first()
    ledger = CashLedger.objects.filter(date=target_date).first()
    day_summary = compute_billing_day_summary(target_date)

    bills = billing.total_bills if billing else 0
    grand_total = _dec(billing.grand_total) if billing else Decimal('0.00')
    gpay_total = _dec(billing.gpay_amount) if billing else Decimal('0.00')
    credit_amount = _dec(day_summary['credit_amount'])
    cash_total = max(Decimal('0.00'), _dec(grand_total - gpay_total - credit_amount))
    due_collection = _dec(day_summary['due_collection'])
    after_12am_cash_sale = _dec(billing.after_12am_cash_sale) if billing else Decimal('0.00')

    purchases_total = _dec(
        Purchase.objects.filter(date=target_date).aggregate(total=Sum('amount'))['total']
    )

    day_expenses = Expense.objects.filter(date=target_date).select_related('category')
    salaries_total = _dec(
        day_expenses.filter(category__system_code='SALARIES').aggregate(total=Sum('amount'))['total']
    )
    normal_expenses_total = _dec(
        day_expenses.exclude(category__system_code='SALARIES').aggregate(total=Sum('amount'))['total']
    )

    if ledger:
        revenue_inflow = _dec((ledger.billing_total or 0) + (ledger.customer_receipts_total or 0))
        ledger_outflow = _dec(
            (ledger.purchase_total or 0) + (ledger.expense_total or 0) + (ledger.salary_total or 0)
        )
        net_change = _dec(revenue_inflow - ledger_outflow)
    else:
        net_change = _dec(grand_total - purchases_total - normal_expenses_total - salaries_total)

    category_rows = (
        day_expenses.values('category__name', 'category__system_code')
        .annotate(total=Sum('amount'))
        .order_by('-total')
    )
    category_list = [
        {
            'name': row['category__name'] or 'Uncategorized',
            'system_code': row['category__system_code'] or '',
            'total': float(_dec(row['total'])),
        }
        for row in category_rows
    ]

    has_data = bool(
        billing
        or ledger
        or purchases_total > 0
        or normal_expenses_total > 0
        or salaries_total > 0
    )

    return {
        'mode': 'daily',
        'date': target_date.isoformat(),
        'has_data': has_data,
        'bills': bills,
        'grand_total': float(grand_total),
        'cash_total': float(cash_total),
        'gpay_total': float(gpay_total),
        'credit_amount': float(credit_amount),
        'due_collection': float(due_collection),
        'after_12am_cash_sale': float(after_12am_cash_sale),
        'purchases_total': float(purchases_total),
        'normal_expenses_total': float(normal_expenses_total),
        'salaries_total': float(salaries_total),
        'total_expenses': float(_dec(normal_expenses_total + salaries_total)),
        'net_change': float(net_change),
        'category_list': category_list,
    }


def compute_weekly_report(target_date):
    week_ledgers = list(
        CashLedger.objects.filter(date__lte=target_date).order_by('-date')[:7]
    )
    week_ledgers.reverse()

    if not week_ledgers:
        return {
            'mode': 'weekly',
            'date': target_date.isoformat(),
            'has_data': False,
            'chart_data': [],
            'pie_data': [],
            'total_revenue': 0.0,
            'total_purchases': 0.0,
            'total_normal_expenses': 0.0,
            'total_salaries': 0.0,
            'total_expenses': 0.0,
            'net_change': 0.0,
            'peak_revenue': {'date': '', 'amount': 0.0},
            'peak_expense': {'date': '', 'amount': 0.0},
        }

    total_revenue = Decimal('0.00')
    total_purchases = Decimal('0.00')
    total_normal_expenses = Decimal('0.00')
    total_salaries = Decimal('0.00')
    peak_revenue = {'date': '', 'amount': Decimal('0.00')}
    peak_expense = {'date': '', 'amount': Decimal('0.00')}
    chart_data = []

    for item in week_ledgers:
        rev = _dec((item.billing_total or 0) + (item.customer_receipts_total or 0))
        pur = _dec(item.purchase_total)
        exp = _dec(item.expense_total)
        sal = _dec(item.salary_total)
        day_outflow = _dec(pur + exp + sal)

        total_revenue += rev
        total_purchases += pur
        total_normal_expenses += exp
        total_salaries += sal

        if rev >= peak_revenue['amount']:
            peak_revenue = {'date': item.date.isoformat(), 'amount': rev}
        if day_outflow >= peak_expense['amount']:
            peak_expense = {'date': item.date.isoformat(), 'amount': day_outflow}

        chart_data.append({
            'date': item.date.isoformat(),
            'name': item.date.strftime('%d/%m'),
            'Revenue': float(rev),
            'Expenses': float(day_outflow),
        })

    date_list = [item.date for item in week_ledgers]
    cat_rows = (
        Expense.objects.filter(date__in=date_list)
        .values('category__name')
        .annotate(value=Sum('amount'))
        .order_by('-value')
    )
    pie_data = [
        {'name': row['category__name'] or 'Uncategorized', 'value': float(_dec(row['value']))}
        for row in cat_rows
    ]

    total_expenses = _dec(total_normal_expenses + total_salaries)
    net_change = _dec(total_revenue - total_purchases - total_expenses)

    return {
        'mode': 'weekly',
        'date': target_date.isoformat(),
        'start_date': week_ledgers[0].date.isoformat(),
        'end_date': week_ledgers[-1].date.isoformat(),
        'has_data': True,
        'chart_data': chart_data,
        'pie_data': pie_data,
        'total_revenue': float(_dec(total_revenue)),
        'total_purchases': float(_dec(total_purchases)),
        'total_normal_expenses': float(_dec(total_normal_expenses)),
        'total_salaries': float(_dec(total_salaries)),
        'total_expenses': float(total_expenses),
        'net_change': float(net_change),
        'peak_revenue': {'date': peak_revenue['date'], 'amount': float(_dec(peak_revenue['amount']))},
        'peak_expense': {'date': peak_expense['date'], 'amount': float(_dec(peak_expense['amount']))},
    }


def compute_monthly_report(year, month):
    month_str = f"{year:04d}-{month:02d}"
    month_ledgers = list(
        CashLedger.objects.filter(date__year=year, date__month=month).order_by('date')
    )
    cat_rows = list(
        Expense.objects.filter(date__year=year, date__month=month)
        .values('category__name')
        .annotate(value=Sum('amount'))
        .order_by('-value')
    )

    if not month_ledgers and not cat_rows:
        return {
            'mode': 'monthly',
            'month': month_str,
            'has_data': False,
            'week_sums': [],
            'pie_data': [],
            'revenue': 0.0,
            'purchases_amt': 0.0,
            'normal_expenses_amt': 0.0,
            'salaries_amt': 0.0,
            'expenses_amt': 0.0,
            'net_profit': 0.0,
        }

    revenue = Decimal('0.00')
    purchases_amt = Decimal('0.00')
    normal_expenses_amt = Decimal('0.00')
    salaries_amt = Decimal('0.00')

    week_sums = [
        {'name': 'W1', 'Revenue': Decimal('0.00'), 'Expenses': Decimal('0.00')},
        {'name': 'W2', 'Revenue': Decimal('0.00'), 'Expenses': Decimal('0.00')},
        {'name': 'W3', 'Revenue': Decimal('0.00'), 'Expenses': Decimal('0.00')},
        {'name': 'W4', 'Revenue': Decimal('0.00'), 'Expenses': Decimal('0.00')},
    ]

    for item in month_ledgers:
        rev = _dec((item.billing_total or 0) + (item.customer_receipts_total or 0))
        pur = _dec(item.purchase_total)
        exp = _dec(item.expense_total)
        sal = _dec(item.salary_total)

        revenue += rev
        purchases_amt += pur
        normal_expenses_amt += exp
        salaries_amt += sal

        day = item.date.day
        if day <= 7:
            idx = 0
        elif day <= 14:
            idx = 1
        elif day <= 21:
            idx = 2
        else:
            idx = 3

        week_sums[idx]['Revenue'] += rev
        week_sums[idx]['Expenses'] += pur + exp + sal

    expenses_amt = _dec(normal_expenses_amt + salaries_amt)
    net_profit = _dec(revenue - purchases_amt - expenses_amt)

    pie_data = [
        {'name': row['category__name'] or 'Uncategorized', 'value': float(_dec(row['value']))}
        for row in cat_rows
    ]

    return {
        'mode': 'monthly',
        'month': month_str,
        'has_data': True,
        'week_sums': [
            {
                'name': w['name'],
                'Revenue': float(_dec(w['Revenue'])),
                'Expenses': float(_dec(w['Expenses'])),
            }
            for w in week_sums
        ],
        'pie_data': pie_data,
        'revenue': float(_dec(revenue)),
        'purchases_amt': float(_dec(purchases_amt)),
        'normal_expenses_amt': float(_dec(normal_expenses_amt)),
        'salaries_amt': float(_dec(salaries_amt)),
        'expenses_amt': float(expenses_amt),
        'net_profit': float(net_profit),
    }


def build_report_csv(report_data):
    """
    Build a real RFC-4180 CSV document (UTF-8 with BOM for Excel compatibility)
    for daily, weekly, or monthly report payloads.
    """
    buf = io.StringIO()
    buf.write('\ufeff')
    writer = csv.writer(buf)

    mode = report_data.get('mode', 'monthly')

    if mode == 'daily':
        writer.writerow(['Report Type', 'Daily Financial Summary'])
        writer.writerow(['Date', report_data.get('date', '')])
        writer.writerow([])
        writer.writerow(['Metric', 'Amount (INR)'])
        writer.writerow(['Total Bills Logged', report_data.get('bills', 0)])
        writer.writerow(['Total Sales Revenue', f"{report_data.get('grand_total', 0):.2f}"])
        writer.writerow(['Cash Drawer Sales', f"{report_data.get('cash_total', 0):.2f}"])
        writer.writerow(['GPay / UPI Sales', f"{report_data.get('gpay_total', 0):.2f}"])
        writer.writerow(['Customer Credit Sales', f"{report_data.get('credit_amount', 0):.2f}"])
        writer.writerow(['Customer Due Collection', f"{report_data.get('due_collection', 0):.2f}"])
        writer.writerow(['After 12 AM Cash Sale', f"{report_data.get('after_12am_cash_sale', 0):.2f}"])
        writer.writerow(['Supplier & Direct Purchases', f"{report_data.get('purchases_total', 0):.2f}"])
        writer.writerow(['Operational Expenses (Non-Salary)', f"{report_data.get('normal_expenses_total', 0):.2f}"])
        writer.writerow(['Salary & Advance Expenses', f"{report_data.get('salaries_total', 0):.2f}"])
        writer.writerow(['Net Cash Flow', f"{report_data.get('net_change', 0):.2f}"])
        writer.writerow([])
        writer.writerow(['Expense Category', 'Amount (INR)'])
        for cat in report_data.get('category_list', []):
            writer.writerow([cat['name'], f"{cat['total']:.2f}"])
    elif mode == 'weekly':
        writer.writerow(['Report Type', '7-Day Weekly Financial Summary'])
        writer.writerow(['Period', f"{report_data.get('start_date', '')} to {report_data.get('end_date', '')}"])
        writer.writerow([])
        writer.writerow(['Summary Metric', 'Amount (INR)'])
        writer.writerow(['Total Revenue', f"{report_data.get('total_revenue', 0):.2f}"])
        writer.writerow(['Total Purchases Outflow', f"{report_data.get('total_purchases', 0):.2f}"])
        writer.writerow(['Total Operational & Salary Expenses', f"{report_data.get('total_expenses', 0):.2f}"])
        writer.writerow(['Net Balance Change', f"{report_data.get('net_change', 0):.2f}"])
        writer.writerow([])
        writer.writerow(['Date', 'Revenue (INR)', 'Outflows (INR)'])
        for row in report_data.get('chart_data', []):
            writer.writerow([row['date'], f"{row['Revenue']:.2f}", f"{row['Expenses']:.2f}"])
        writer.writerow([])
        writer.writerow(['Expense Category', 'Amount (INR)'])
        for cat in report_data.get('pie_data', []):
            writer.writerow([cat['name'], f"{cat['value']:.2f}"])
    else:
        writer.writerow(['Report Type', 'Monthly P&L Financial Report'])
        writer.writerow(['Month', report_data.get('month', '')])
        writer.writerow([])
        writer.writerow(['Summary Metric', 'Amount (INR)'])
        writer.writerow(['Monthly Revenue', f"{report_data.get('revenue', 0):.2f}"])
        writer.writerow(['Purchases Outflow', f"{report_data.get('purchases_amt', 0):.2f}"])
        writer.writerow(['Operational & Salary Expenses', f"{report_data.get('expenses_amt', 0):.2f}"])
        writer.writerow(['Monthly Net Profit', f"{report_data.get('net_profit', 0):.2f}"])
        writer.writerow([])
        writer.writerow(['Week', 'Revenue (INR)', 'Outflows (INR)'])
        for row in report_data.get('week_sums', []):
            writer.writerow([row['name'], f"{row['Revenue']:.2f}", f"{row['Expenses']:.2f}"])
        writer.writerow([])
        writer.writerow(['Expense Category', 'Amount (INR)'])
        for cat in report_data.get('pie_data', []):
            writer.writerow([cat['name'], f"{cat['value']:.2f}"])

    return buf.getvalue()
