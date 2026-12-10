from datetime import date, timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from users.models import CustomUser
from finance.models import DailyBilling, Purchase, ExpenseCategory, Expense, CashLedger, BalanceAdjustment
from finance.ledger_services import cascade_ledger_from

User = get_user_model()

class SFMSBackendTests(APITestCase):
    def setUp(self):
        # Create Users with different roles
        self.owner = User.objects.create_user(
            email="owner@sfms.com",
            username="owner",
            name="Owner User",
            role="OWNER"
        )
        self.owner.set_password("owner123")
        self.owner.save()

        self.manager = User.objects.create_user(
            email="manager@sfms.com",
            username="manager",
            name="Manager User",
            role="MANAGER"
        )
        self.manager.set_password("manager123")
        self.manager.save()

        self.cashier = User.objects.create_user(
            email="cashier@sfms.com",
            username="cashier",
            name="Cashier User",
            role="STAFF"
        )
        self.cashier.set_password("cashier123")
        self.cashier.save()

        self.default_user = User.objects.create_user(
            email="default@sfms.com",
            username="default",
            name="Default User",
            role="DEFAULT"
        )
        self.default_user.set_password("default123")
        self.default_user.save()

        # Set up a category for expenses
        self.category = ExpenseCategory.objects.create(name="Rent", is_fixed=True, fixed_amount=Decimal("1000.00"))

    def test_jwt_login_custom_claims(self):
        """
        Verify that login returns token and custom user details.
        """
        url = reverse('token_obtain_pair')
        data = {
            "username": "owner",
            "password": "owner123"
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)
        self.assertIn('user', response.data)
        
        user_data = response.data['user']
        self.assertEqual(user_data['email'], "owner@sfms.com")
        self.assertEqual(user_data['role'], "OWNER")
        self.assertEqual(user_data['name'], "Owner User")

    def test_billing_permissions_and_historic_dates(self):
        """
        Test that billing entries can be read/written by cashiers, but historic dates
        can only be modified by Owner.
        """
        # Authenticate cashier
        self.client.force_authenticate(user=self.cashier)

        # Create billing for today (allowed for cashier)
        today_str = date.today().isoformat()
        url = reverse('billing-list')
        data = {
            "date": today_str,
            "total_bills": 10,
            "cash_amount": "150.00",
            "gpay_amount": "250.00",
            "note": "Today's sales"
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        # Cashier can modify today's billing
        detail_url = reverse('billing-detail', args=[today_str])
        update_data = {
            "total_bills": 12,
            "cash_amount": "200.00",
            "gpay_amount": "300.00"
        }
        response = self.client.patch(detail_url, update_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Create historical billing (e.g. yesterday) manually in DB
        yesterday_str = (date.today() - timedelta(days=1)).isoformat()
        billing_hist = DailyBilling.objects.create(
            date=yesterday_str,
            total_bills=5,
            cash_amount=Decimal("100.00"),
            gpay_amount=Decimal("150.00"),
            created_by=self.owner
        )

        # Cashier tries to modify yesterday's billing (should be blocked)
        hist_detail_url = reverse('billing-detail', args=[yesterday_str])
        response = self.client.patch(hist_detail_url, {"total_bills": 8}, format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        # Owner tries to modify yesterday's billing (should be allowed)
        self.client.force_authenticate(user=self.owner)
        response = self.client.patch(hist_detail_url, {"total_bills": 8}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_ledger_cascading(self):
        """
        Verify that changing past transactions cascades opening/closing balances to future days.
        """
        self.client.force_authenticate(user=self.owner)

        day_1 = date.today() - timedelta(days=2)
        day_2 = date.today() - timedelta(days=1)
        day_3 = date.today()

        # Step 1: Create transaction on day 1
        DailyBilling.objects.create(
            date=day_1,
            total_bills=10,
            cash_amount=Decimal("1000.00"),
            gpay_amount=Decimal("0.00"),
            created_by=self.owner
        )

        # Check ledger of day 1: open = 0.00 (default), close = 1000.00
        ledger_1 = CashLedger.objects.get(date=day_1)
        self.assertEqual(ledger_1.opening_balance, Decimal("0.00"))
        self.assertEqual(ledger_1.closing_balance, Decimal("1000.00"))

        # Step 2: Create transaction on day 2
        DailyBilling.objects.create(
            date=day_2,
            total_bills=5,
            cash_amount=Decimal("500.00"),
            gpay_amount=Decimal("0.00"),
            created_by=self.owner
        )

        # Check ledger of day 2: open = 1000.00, close = 1500.00
        ledger_2 = CashLedger.objects.get(date=day_2)
        self.assertEqual(ledger_2.opening_balance, Decimal("1000.00"))
        self.assertEqual(ledger_2.closing_balance, Decimal("1500.00"))

        # Step 3: Create transaction on day 3
        DailyBilling.objects.create(
            date=day_3,
            total_bills=2,
            cash_amount=Decimal("200.00"),
            gpay_amount=Decimal("0.00"),
            created_by=self.owner
        )

        # Check ledger of day 3: open = 1500.00, close = 1700.00
        ledger_3 = CashLedger.objects.get(date=day_3)
        self.assertEqual(ledger_3.opening_balance, Decimal("1500.00"))
        self.assertEqual(ledger_3.closing_balance, Decimal("1700.00"))

        # Step 4: Update day 1 transaction by adding 1000 to total sale
        b1 = DailyBilling.objects.get(date=day_1)
        b1.grand_total = Decimal("2000.00")
        b1.save() # Triggers signal to cascade from day 1

        # Check that closing balance of day 1, and both open/close balances of day 2 and day 3 are updated correctly
        ledger_1.refresh_from_db()
        ledger_2.refresh_from_db()
        ledger_3.refresh_from_db()

        self.assertEqual(ledger_1.opening_balance, Decimal("0.00"))
        self.assertEqual(ledger_1.closing_balance, Decimal("2000.00"))

        self.assertEqual(ledger_2.opening_balance, Decimal("2000.00"))
        self.assertEqual(ledger_2.closing_balance, Decimal("2500.00"))

        self.assertEqual(ledger_3.opening_balance, Decimal("2500.00"))
        self.assertEqual(ledger_3.closing_balance, Decimal("2700.00"))

    def test_system_locked_category_cannot_be_deleted(self):
        self.client.force_authenticate(user=self.owner)
        locked_cat = ExpenseCategory.objects.create(name="Salaries", is_system=True, show_in_quick_expense=False)
        custom_cat = ExpenseCategory.objects.create(name="Office Tea", is_system=False, show_in_quick_expense=True)

        res_locked = self.client.delete(reverse('category-detail', args=[locked_cat.id]))
        self.assertEqual(res_locked.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(ExpenseCategory.objects.filter(id=locked_cat.id).exists())

        res_custom = self.client.delete(reverse('category-detail', args=[custom_cat.id]))
        self.assertEqual(res_custom.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(ExpenseCategory.objects.filter(id=custom_cat.id).exists())

    def test_daily_billing_auto_cash_credit_due_expenses_and_audit_log(self):
        from finance.models import DailyBillingAuditLog
        from parties.models import Customer, CustomerSale, CustomerPayment

        self.client.force_authenticate(user=self.owner)
        yesterday = date.today() - timedelta(days=1)
        today = date.today()

        # Setup: Customer owes ₹1,000 from yesterday, repays ₹600 Cash + ₹400 GPay today;
        # Another credit sale today of ₹1,500 (₹500 paid upfront -> ₹1,000 unpaid credit today)
        cust = Customer.objects.create(name="Suresh", phone="9847000111")
        CustomerSale.objects.create(
            customer=cust,
            date=yesterday,
            description="Yesterday credit bill",
            total_amount=Decimal("1000.00"),
            amount_paid=Decimal("0.00"),
            payment_mode="CREDIT",
            created_by=self.owner,
        )
        CustomerPayment.objects.create(
            customer=cust,
            date=today,
            amount=Decimal("600.00"),
            payment_mode="CASH",
            include_in_ledger=True,
            notes="Cash due recovery",
            created_by=self.owner,
        )
        CustomerPayment.objects.create(
            customer=cust,
            date=today,
            amount=Decimal("400.00"),
            payment_mode="GPAY",
            include_in_ledger=True,
            notes="GPay due recovery",
            created_by=self.owner,
        )
        today_sale = CustomerSale.objects.create(
            customer=cust,
            date=today,
            description="Today partial credit bill",
            total_amount=Decimal("1500.00"),
            amount_paid=Decimal("500.00"),
            payment_mode="CASH",
            created_by=self.owner,
        )
        CustomerPayment.objects.create(
            customer=cust,
            sale=today_sale,
            date=today,
            amount=Decimal("500.00"),
            payment_mode="CASH",
            include_in_ledger=False,
            created_by=self.owner,
        )

        # Daily expense today: ₹800 Rent
        Expense.objects.create(
            date=today,
            category=self.category,
            paid_to="Landlord",
            amount=Decimal("800.00"),
            created_by=self.owner,
        )

        # 1. Check day-summary endpoint
        summary_res = self.client.get(reverse('billing-day-summary'), {'date': today.isoformat()})
        self.assertEqual(summary_res.status_code, status.HTTP_200_OK)
        self.assertEqual(summary_res.data['credit_amount'], '1000.00')
        self.assertEqual(summary_res.data['due_collection'], '1000.00')
        self.assertEqual(summary_res.data['due_collection_cash'], '600.00')
        self.assertEqual(summary_res.data['due_collection_digital'], '400.00')
        self.assertEqual(summary_res.data['expenses_total'], '800.00')

        # 2. Validation guard: GPay (9500) + Credit (1000) > Total (10000) -> 400
        bad_res = self.client.post(
            reverse('billing-list'),
            {
                "date": today.isoformat(),
                "opening_balance": "2000.00",
                "total_bills": 40,
                "grand_total": "10000.00",
                "gpay_amount": "9500.00",
                "after_12am_cash_sale": "300.00",
            },
            format='json',
        )
        self.assertEqual(bad_res.status_code, status.HTTP_400_BAD_REQUEST)

        # 3. Valid billing creation: Total 10000, GPay 4000, Credit 1000 -> Cash auto-calculated = 5000!
        # Closing Cash = Opening (2000) + Cash (5000) + DueCash (600) + After12am (300) - Expenses (800) = 7100!
        create_res = self.client.post(
            reverse('billing-list'),
            {
                "date": today.isoformat(),
                "opening_balance": "2000.00",
                "total_bills": 40,
                "grand_total": "10000.00",
                "gpay_amount": "4000.00",
                "after_12am_cash_sale": "300.00",
                "note": "Initial closing",
            },
            format='json',
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(create_res.data['cash_amount'], '5000.00')
        self.assertEqual(create_res.data['gpay_amount'], '4000.00')
        self.assertEqual(create_res.data['credit_amount'], '1000.00')
        self.assertEqual(create_res.data['due_collection'], '1000.00')
        self.assertEqual(create_res.data['expenses_total'], '800.00')
        self.assertEqual(create_res.data['closing_cash'], '7100.00')
        self.assertEqual(create_res.data['audit_count'], 1)

        # CashLedger billing_total = (10000 - 1000 credit) + 300 after12am = 9300, customer_receipts = 1000
        ledger = CashLedger.objects.get(date=today)
        self.assertEqual(ledger.billing_total, Decimal("9300.00"))
        self.assertEqual(ledger.customer_receipts_total, Decimal("1000.00"))

        # 4. Edit entry -> Audit log records exact diff (Total 11000, GPay 4000, Credit 1000 -> Cash auto = 6000!)
        patch_res = self.client.patch(
            reverse('billing-detail', args=[today.isoformat()]),
            {"grand_total": "11000.00", "note": "Corrected POS total"},
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.data['cash_amount'], '6000.00')
        self.assertEqual(patch_res.data['gpay_amount'], '4000.00')
        self.assertEqual(patch_res.data['closing_cash'], '8100.00')

        audit_res = self.client.get(reverse('billing-audit-logs'), {'date': today.isoformat()})
        self.assertEqual(audit_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(audit_res.data), 2)
        latest_audit = audit_res.data[0]
        self.assertEqual(latest_audit['action'], 'UPDATED')
        self.assertEqual(latest_audit['changes']['grand_total'], {'old': '10000.00', 'new': '11000.00'})
        self.assertEqual(latest_audit['changes']['cash_amount'], {'old': '5000.00', 'new': '6000.00'})

        # 5. Non-owner cannot DELETE today's entry or CREATE a past date
        self.client.force_authenticate(user=self.cashier)
        del_staff = self.client.delete(reverse('billing-detail', args=[today.isoformat()]))
        self.assertEqual(del_staff.status_code, status.HTTP_403_FORBIDDEN)

        past_staff = self.client.post(
            reverse('billing-list'),
            {"date": yesterday.isoformat(), "total_bills": 5, "grand_total": "500.00", "gpay_amount": "0.00"},
            format='json',
        )
        self.assertEqual(past_staff.status_code, status.HTTP_403_FORBIDDEN)

        # 6. Owner delete records DELETED audit log
        self.client.force_authenticate(user=self.owner)
        del_owner = self.client.delete(reverse('billing-detail', args=[today.isoformat()]))
        self.assertEqual(del_owner.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(DailyBillingAuditLog.objects.filter(billing_date=today, action='DELETED').count(), 1)

    def test_dashboard_summary_endpoint_role_aggregates(self):
        from defaults.models import VendorType, Designation
        from parties.models import Customer, CustomerSale, CustomerPayment, Vendor, VendorPayment
        from staff.models import StaffProfile, SalarySlip
        from notes.models import NoticeNote

        today = date.today()
        # 1. Seed Billing + Expense
        DailyBilling.objects.create(
            date=today,
            total_bills=25,
            grand_total=Decimal("12000.00"),
            gpay_amount=Decimal("4000.00"),
            cash_amount=Decimal("8000.00"),
            created_by=self.owner,
        )
        Expense.objects.create(
            date=today,
            category=self.category,
            paid_to="Landlord",
            amount=Decimal("1500.00"),
            created_by=self.owner,
        )

        # 2. Seed Customer with ₹2,500 credit due (₹3,000 sale - ₹500 paid)
        cust = Customer.objects.create(name="Kiran", phone="9847000222")
        CustomerSale.objects.create(
            customer=cust,
            date=today,
            description="Bulk groceries",
            total_amount=Decimal("3000.00"),
            amount_paid=Decimal("500.00"),
            payment_mode="CASH",
            created_by=self.owner,
        )
        CustomerPayment.objects.create(
            customer=cust,
            date=today,
            amount=Decimal("500.00"),
            payment_mode="CASH",
            include_in_ledger=False,
            created_by=self.owner,
        )

        # 3. Seed Vendor with ₹4,000 payable due (₹6,000 purchase - ₹2,000 paid)
        vt, _ = VendorType.objects.get_or_create(name="Supplier")
        vendor = Vendor.objects.create(name="Metro Supply", phone="9847000333", vendor_type=vt)
        Purchase.objects.create(
            date=today,
            type="Supplier",
            vendor=vendor,
            supplier_name=vendor.name,
            description="Stock lot",
            amount=Decimal("6000.00"),
            amount_paid=Decimal("2000.00"),
            payment_mode="CASH",
            created_by=self.owner,
        )
        VendorPayment.objects.create(
            vendor=vendor,
            date=today,
            amount=Decimal("2000.00"),
            payment_mode="CASH",
            add_to_expense=False,
            created_by=self.owner,
        )

        # 4. Seed unpaid Staff Salary Slip ₹3,500 (visible in Owner total_amount_to_pay, hidden from Manager)
        desig, _ = Designation.objects.get_or_create(name="Helper", defaults={"default_role": "STAFF"})
        st = StaffProfile.objects.create(
            name="Arjun",
            phone="9847000444",
            designation=desig,
            join_date=today,
            hourly_rate=Decimal("100.00"),
        )
        SalarySlip.objects.create(
            staff=st,
            month="2026-12",
            working_days=31,
            present_days=Decimal("5.0"),
            hourly_rate_snapshot=Decimal("100.00"),
            total_hours=Decimal("60.00"),
            gross=Decimal("6000.00"),
            net=Decimal("6000.00"),
            amount_paid=Decimal("2500.00"),
            is_paid=False,
        )

        # 5. Seed Pinned Note
        NoticeNote.objects.create(
            date=today,
            title="Check stock",
            body="Reorder milk",
            is_pinned=True,
            assigned_to="Owner",
            created_by=self.owner,
        )

        url = reverse('dashboard-summary')

        # Owner gets full summary including pending salaries (4000 + 3500 = 7500) and chart_data
        self.client.force_authenticate(user=self.owner)
        res_owner = self.client.get(url, {'date': today.isoformat()})
        self.assertEqual(res_owner.status_code, status.HTTP_200_OK)
        self.assertEqual(res_owner.data['daily_revenue'], '12000.00')
        self.assertEqual(res_owner.data['bills_count'], 25)
        self.assertEqual(res_owner.data['daily_expense'], '1500.00')
        self.assertEqual(res_owner.data['total_customer_credit'], '2500.00')
        self.assertEqual(res_owner.data['due_customers_count'], 1)
        self.assertEqual(res_owner.data['vendor_and_purchase_payable'], '4000.00')
        self.assertEqual(res_owner.data['pending_salaries_total'], '3500.00')
        self.assertEqual(res_owner.data['total_amount_to_pay'], '7500.00')
        self.assertEqual(len(res_owner.data['pinned_notes']), 1)
        self.assertIn('chart_data', res_owner.data)

        # Manager gets customer credit & vendor payable only (no pending salaries, no chart_data)
        self.client.force_authenticate(user=self.manager)
        res_mgr = self.client.get(url, {'date': today.isoformat()})
        self.assertEqual(res_mgr.status_code, status.HTTP_200_OK)
        self.assertEqual(res_mgr.data['total_customer_credit'], '2500.00')
        self.assertEqual(res_mgr.data['total_amount_to_pay'], '4000.00')
        self.assertEqual(res_mgr.data['pending_salaries_total'], '0.00')
        self.assertNotIn('chart_data', res_mgr.data)

        # Staff gets today's billing & expense summary only
        self.client.force_authenticate(user=self.cashier)
        res_staff = self.client.get(url, {'date': today.isoformat()})
        self.assertEqual(res_staff.status_code, status.HTTP_200_OK)
        self.assertEqual(res_staff.data['daily_revenue'], '12000.00')
        self.assertNotIn('total_customer_credit', res_staff.data)

        # Default user is blocked
        self.client.force_authenticate(user=self.default_user)
        res_def = self.client.get(url)
        self.assertEqual(res_def.status_code, status.HTTP_403_FORBIDDEN)

    def test_system_code_survives_category_rename_in_ledger_and_billing(self):
        from django.utils import timezone
        from finance.billing_services import compute_billing_day_summary

        today = timezone.localdate()
        sal_cat = ExpenseCategory.get_system_category('SALARIES', 'Salaries')
        sal_cat.name = 'Staff Payroll'
        sal_cat.save(update_fields=['name'])

        pur_cat = ExpenseCategory.get_system_category('PURCHASES', 'Purchases')
        pur_cat.name = 'Inventory Buying'
        pur_cat.save(update_fields=['name'])

        # Resolving by system_code returns renamed category without creating a duplicate
        self.assertEqual(ExpenseCategory.get_system_category('SALARIES', 'Salaries').id, sal_cat.id)
        self.assertEqual(ExpenseCategory.get_system_category('PURCHASES', 'Purchases').id, pur_cat.id)

        # Log a regular expense, a renamed-salary expense, and an ad-hoc purchase with add_to_expense=True
        Expense.objects.create(
            date=today,
            category=self.category,
            paid_to="Shop Utility",
            amount=Decimal("500.00"),
            created_by=self.owner,
        )
        Expense.objects.create(
            date=today,
            category=sal_cat,
            paid_to="Ravi",
            amount=Decimal("2000.00"),
            created_by=self.owner,
        )
        Purchase.objects.create(
            date=today,
            type='Shop',
            purchased_from='Local Mart',
            description='Paper cups',
            amount=Decimal("750.00"),
            payment_mode='CASH',
            add_to_expense=True,
            created_by=self.owner,
        )

        # CashLedger must exclude both renamed system categories from expense_total (only ₹500 regular expense)
        ledger = CashLedger.objects.get(date=today)
        self.assertEqual(ledger.expense_total, Decimal("500.00"))
        self.assertEqual(ledger.purchase_total, Decimal("750.00"))

        # DailyBilling summary breakdown must still categorize by immutable system_code
        summary = compute_billing_day_summary(today)
        self.assertEqual(summary['expenses_total'], Decimal("3250.00"))
        self.assertEqual(summary['expense_breakdown']['regular_expenses'], '500.00')
        self.assertEqual(summary['expense_breakdown']['salaries_expense'], '2000.00')
        self.assertEqual(summary['expense_breakdown']['shop_purchases_expense'], '750.00')

    def test_persistent_audit_logs_and_reports_summary_export(self):
        from django.utils import timezone

        today = timezone.localdate()
        month_str = f"{today.year:04d}-{today.month:02d}"

        self.client.force_authenticate(user=self.owner)
        # Create billing & expense via API to populate persistent AuditLog
        bill_res = self.client.post(
            reverse('billing-list'),
            {
                "date": today.isoformat(),
                "opening_balance": "1000.00",
                "total_bills": 12,
                "grand_total": "9000.00",
                "gpay_amount": "3000.00",
                "after_12am_cash_sale": "0.00",
            },
            format='json',
        )
        self.assertEqual(bill_res.status_code, status.HTTP_201_CREATED)

        exp_res = self.client.post(
            reverse('expense-list'),
            {
                "date": today.isoformat(),
                "category": str(self.category.id),
                "paid_to": "BESCOM",
                "amount": "1200.00",
            },
            format='json',
        )
        self.assertEqual(exp_res.status_code, status.HTTP_201_CREATED)

        # Owner can read persistent PostgreSQL audit logs
        audit_res = self.client.get(reverse('audit-logs'))
        self.assertEqual(audit_res.status_code, status.HTTP_200_OK)
        models_logged = {row['model_name'] for row in audit_res.data}
        self.assertIn('DailyBilling', models_logged)
        self.assertIn('Expense', models_logged)

        # Staff cannot read audit logs or reports
        self.client.force_authenticate(user=self.cashier)
        self.assertEqual(self.client.get(reverse('audit-logs')).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(reverse('reports-summary')).status_code, status.HTTP_403_FORBIDDEN)

        # Owner gets server-aggregated daily, weekly, and monthly reports + real CSV export
        self.client.force_authenticate(user=self.owner)
        daily = self.client.get(reverse('reports-summary'), {'mode': 'daily', 'date': today.isoformat()})
        self.assertEqual(daily.status_code, status.HTTP_200_OK)
        self.assertTrue(daily.data['has_data'])
        self.assertEqual(daily.data['grand_total'], 9000.0)
        self.assertEqual(daily.data['normal_expenses_total'], 1200.0)

        weekly = self.client.get(reverse('reports-summary'), {'mode': 'weekly', 'date': today.isoformat()})
        self.assertEqual(weekly.status_code, status.HTTP_200_OK)
        self.assertTrue(weekly.data['has_data'])
        self.assertEqual(weekly.data['total_revenue'], 9000.0)

        monthly = self.client.get(reverse('reports-summary'), {'mode': 'monthly', 'month': month_str})
        self.assertEqual(monthly.status_code, status.HTTP_200_OK)
        self.assertTrue(monthly.data['has_data'])
        self.assertEqual(monthly.data['revenue'], 9000.0)
        self.assertEqual(monthly.data['net_profit'], 7800.0)

        csv_res = self.client.get(reverse('reports-export'), {'mode': 'monthly', 'month': month_str})
        self.assertEqual(csv_res.status_code, status.HTTP_200_OK)
        self.assertIn('text/csv', csv_res['Content-Type'])
        csv_body = csv_res.content.decode('utf-8-sig')
        self.assertIn('Monthly P&L Financial Report', csv_body)
        self.assertIn('9000.00', csv_body)

    def test_expense_multipart_receipt_upload_and_validation(self):
        import tempfile
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        from django.utils import timezone

        today = timezone.localdate()
        self.client.force_authenticate(user=self.owner)

        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                valid_pdf = SimpleUploadedFile('bill.pdf', b'%PDF-1.4 test receipt', content_type='application/pdf')
                res_ok = self.client.post(
                    reverse('expense-list'),
                    {
                        'date': today.isoformat(),
                        'category': str(self.category.id),
                        'paid_to': 'Power Corp',
                        'amount': '450.00',
                        'receipt': valid_pdf,
                    },
                    format='multipart',
                )
                self.assertEqual(res_ok.status_code, status.HTTP_201_CREATED)
                self.assertTrue(res_ok.data['receipt'].endswith('.pdf'))

                bad_file = SimpleUploadedFile('virus.exe', b'MZbad', content_type='application/octet-stream')
                res_bad = self.client.post(
                    reverse('expense-list'),
                    {
                        'date': today.isoformat(),
                        'category': str(self.category.id),
                        'paid_to': 'Unknown',
                        'amount': '100.00',
                        'receipt': bad_file,
                    },
                    format='multipart',
                )
                self.assertEqual(res_bad.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn('receipt', res_bad.data)

    def test_all_date_forms_save_cleanly_on_ist_localdate(self):
        from django.utils import timezone
        from defaults.models import Designation, VendorType

        today_str = timezone.localdate().isoformat()
        self.client.force_authenticate(user=self.owner)

        # 1. Daily Billing
        r_bill = self.client.post(
            reverse('billing-list'),
            {
                'date': today_str,
                'opening_balance': '1000.00',
                'total_bills': 10,
                'grand_total': '5000.00',
                'gpay_amount': '2000.00',
                'after_12am_cash_sale': '0.00',
            },
            format='json',
        )
        self.assertEqual(r_bill.status_code, status.HTTP_201_CREATED, r_bill.data)

        # 2. Expense
        r_exp = self.client.post(
            reverse('expense-list'),
            {
                'date': today_str,
                'category': str(self.category.id),
                'paid_to': 'Power Corp',
                'amount': '300.00',
            },
            format='json',
        )
        self.assertEqual(r_exp.status_code, status.HTTP_201_CREATED, r_exp.data)

        # 3. Balance Adjustment
        r_adj = self.client.post(
            reverse('adjustment-list'),
            {'date': today_str, 'amount': '500.00', 'reason': 'Opening float'},
            format='json',
        )
        self.assertEqual(r_adj.status_code, status.HTTP_201_CREATED, r_adj.data)

        # 4. Vendor + Supplier Purchase + Vendor Payment
        vt, _ = VendorType.objects.get_or_create(name='Supplier')
        r_vendor = self.client.post(
            reverse('vendor-list'),
            {'name': 'Fresh Farms', 'phone': '9847001122', 'vendor_type': str(vt.id)},
            format='json',
        )
        self.assertEqual(r_vendor.status_code, status.HTTP_201_CREATED, r_vendor.data)
        vendor_id = r_vendor.data['id']

        r_pur = self.client.post(
            reverse('purchase-list'),
            {
                'date': today_str,
                'type': 'Supplier',
                'vendor': vendor_id,
                'description': 'Fresh produce lot',
                'amount': '2000.00',
                'payment_mode': 'CREDIT',
                'initial_paid_amount': '0.00',
                'add_to_expense': False,
            },
            format='json',
        )
        self.assertEqual(r_pur.status_code, status.HTTP_201_CREATED, r_pur.data)

        r_vpay = self.client.post(
            reverse('vendor-payment-list'),
            {
                'vendor': vendor_id,
                'date': today_str,
                'amount': '500.00',
                'payment_mode': 'CASH',
                'add_to_expense': True,
            },
            format='json',
        )
        self.assertEqual(r_vpay.status_code, status.HTTP_201_CREATED, r_vpay.data)

        # 5. Customer + Customer Sale + Customer Payment
        r_cust = self.client.post(
            reverse('customer-list'),
            {'name': 'Anil Kumar', 'phone': '9847002233'},
            format='json',
        )
        self.assertEqual(r_cust.status_code, status.HTTP_201_CREATED, r_cust.data)
        cust_id = r_cust.data['id']

        r_sale = self.client.post(
            reverse('customer-sale-list'),
            {
                'customer': cust_id,
                'date': today_str,
                'description': 'Groceries pack',
                'total_amount': '1000.00',
                'payment_mode': 'CREDIT',
                'initial_paid_amount': '0.00',
            },
            format='json',
        )
        self.assertEqual(r_sale.status_code, status.HTTP_201_CREATED, r_sale.data)

        r_cpay = self.client.post(
            reverse('customer-payment-list'),
            {
                'customer': cust_id,
                'date': today_str,
                'amount': '400.00',
                'payment_mode': 'CASH',
                'include_in_ledger': True,
            },
            format='json',
        )
        self.assertEqual(r_cpay.status_code, status.HTTP_201_CREATED, r_cpay.data)

        # 6. Staff Profile + Attendance + Advance Loan
        desig, _ = Designation.objects.get_or_create(name='Cashier', defaults={'default_role': 'STAFF'})
        r_staff = self.client.post(
            reverse('staff-list'),
            {
                'name': 'Meera Nair',
                'phone': '9847003344',
                'designation': desig.name,
                'join_date': today_str,
                'hourly_rate': '100.00',
            },
            format='json',
        )
        self.assertEqual(r_staff.status_code, status.HTTP_201_CREATED, r_staff.data)
        staff_id = r_staff.data['id']

        r_att = self.client.post(
            reverse('attendance-bulk-save'),
            {
                'dateStr': today_str,
                'gridRecords': [{'staff_id': staff_id, 'status': 'PRESENT', 'hours_worked': '12.00'}],
            },
            format='json',
        )
        self.assertEqual(r_att.status_code, status.HTTP_200_OK, r_att.data)

        r_adv = self.client.post(
            reverse('advance-list'),
            {
                'staff_id': staff_id,
                'given_on': today_str,
                'amount': '1000.00',
                'payment_mode': 'CASH',
                'monthly_deduction': '250.00',
                'reason': 'Personal need',
            },
            format='json',
        )
        self.assertEqual(r_adv.status_code, status.HTTP_201_CREATED, r_adv.data)

        # 7. Note
        r_note = self.client.post(
            reverse('note-list'),
            {
                'date': today_str,
                'title': 'Check milk stock',
                'body': 'Verify morning delivery count',
                'assigned_to': 'Owner',
            },
            format='json',
        )
        self.assertEqual(r_note.status_code, status.HTTP_201_CREATED, r_note.data)


class AdminDatePrimaryKeyTests(APITestCase):
    def test_parse_localized_date(self):
        from finance.admin import parse_localized_date
        import datetime
        
        self.assertEqual(parse_localized_date("2026-05-15"), datetime.date(2026, 5, 15))
        self.assertEqual(parse_localized_date("May 15, 2026"), datetime.date(2026, 5, 15))
        self.assertEqual(parse_localized_date("May. 15, 2026"), datetime.date(2026, 5, 15))
        self.assertEqual(parse_localized_date("“May 15, 2026”"), datetime.date(2026, 5, 15))
        self.assertIsNone(parse_localized_date("not-a-date"))
        self.assertIsNone(parse_localized_date(""))

    def test_admin_mixin_cleaning(self):
        from django.test import RequestFactory
        from finance.admin import DatePrimaryKeyAdminMixin
        from django.contrib.admin import ModelAdmin
        from finance.models import CashLedger
        from django.contrib.admin.sites import AdminSite
        
        class DummyAdmin(DatePrimaryKeyAdminMixin, ModelAdmin):
            pass
            
        site = AdminSite()
        dummy_admin = DummyAdmin(CashLedger, site)
        
        factory = RequestFactory()
        # Create a POST request with localized dates in _selected_action
        request = factory.post('/admin/finance/cashledger/', {
            'action': 'delete_selected',
            '_selected_action': ['May 15, 2026', '2026-06-11']
        })
        
        # Clean request.POST using the mixin's internal method
        dummy_admin._clean_action_checkbox_pks(request)
        
        # Verify the dates were converted to YYYY-MM-DD
        self.assertEqual(request.POST.getlist('_selected_action'), ['2026-05-15', '2026-06-11'])


class OwnerNotificationTests(APITestCase):
    def setUp(self):
        self.owner1 = User.objects.create_user(
            username='owner_one', email='o1@ak.test', password='password123', name='Owner One', role='OWNER'
        )
        self.owner2 = User.objects.create_user(
            username='owner_two', email='o2@ak.test', password='password123', name='Owner Two', role='OWNER'
        )
        self.manager = User.objects.create_user(
            username='mgr_one', email='m1@ak.test', password='password123', name='Manager One', role='MANAGER'
        )
        self.staff = User.objects.create_user(
            username='staff_one', email='s1@ak.test', password='password123', name='Staff One', role='STAFF'
        )
        self.cat = ExpenseCategory.objects.create(name='Utilities', is_fixed=False)

    def test_cross_owner_and_staff_notifications_with_independent_seen_state(self):
        from django.utils import timezone

        today_str = timezone.localdate().isoformat()

        # 1. Manager adds an expense -> BOTH Owner 1 and Owner 2 receive unread notification
        self.client.force_authenticate(user=self.manager)
        exp_res = self.client.post(
            reverse('expense-list'),
            {'date': today_str, 'category': str(self.cat.id), 'paid_to': 'KSEB', 'amount': '800.00'},
            format='json',
        )
        self.assertEqual(exp_res.status_code, status.HTTP_201_CREATED)

        # Non-owners are strictly forbidden from accessing notifications
        self.assertEqual(self.client.get(reverse('notification-list')).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(reverse('notification-unread-count')).status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(user=self.staff)
        self.assertEqual(self.client.get(reverse('notification-list')).status_code, status.HTTP_403_FORBIDDEN)

        # Owner 1 sees 1 unread notification with structured details.fields
        self.client.force_authenticate(user=self.owner1)
        o1_list = self.client.get(reverse('notification-list'))
        self.assertEqual(o1_list.status_code, status.HTTP_200_OK)
        self.assertEqual(o1_list.data['unread_count'], 1)
        self.assertEqual(len(o1_list.data['results']), 1)
        first_item = o1_list.data['results'][0]
        o1_receipt_id = first_item['id']
        self.assertIn('fields', first_item.get('details', {}))
        self.assertEqual(first_item['details']['fields'].get('Paid To'), 'KSEB')
        self.assertEqual(first_item['details']['fields'].get('Amount'), '₹800.00')

        # Owner 2 ALSO sees 1 unread notification
        self.client.force_authenticate(user=self.owner2)
        o2_count = self.client.get(reverse('notification-unread-count'))
        self.assertEqual(o2_count.data['unread_count'], 1)

        # 2. Owner 1 marks that notification as seen -> Owner 1 has 0 unread, Owner 2 STILL has 1 unread!
        self.client.force_authenticate(user=self.owner1)
        mark_res = self.client.post(reverse('notification-mark-read', args=[o1_receipt_id]))
        self.assertEqual(mark_res.status_code, status.HTTP_200_OK)
        self.assertTrue(mark_res.data['is_read'])
        self.assertEqual(mark_res.data['unread_count'], 0)

        self.client.force_authenticate(user=self.owner2)
        o2_after = self.client.get(reverse('notification-list'))
        self.assertEqual(o2_after.data['unread_count'], 1)
        self.assertFalse(o2_after.data['results'][0]['is_read'])

        # 2b. Owner 1 updates the expense -> Owner 2 gets UPDATED notification with exact Old -> New diff!
        self.client.force_authenticate(user=self.owner1)
        upd_res = self.client.patch(
            reverse('expense-detail', args=[exp_res.data['id']]),
            {'amount': '950.00', 'paid_to': 'KSEB Bill'},
            format='json',
        )
        self.assertEqual(upd_res.status_code, status.HTTP_200_OK)

        self.client.force_authenticate(user=self.owner2)
        o2_upd = self.client.get(reverse('notification-list'))
        self.assertEqual(o2_upd.data['unread_count'], 2)
        upd_notif = o2_upd.data['results'][0]
        self.assertEqual(upd_notif['action_type'], 'UPDATED')
        changes = upd_notif.get('details', {}).get('changes', {})
        self.assertEqual(changes.get('Amount'), {'old': '₹800.00', 'new': '₹950.00'})
        self.assertEqual(changes.get('Paid To'), {'old': 'KSEB', 'new': 'KSEB Bill'})

        # 3. Owner 1 deletes the expense -> ONLY Owner 2 gets notified (Owner 1 does NOT notify self!)
        self.client.force_authenticate(user=self.owner1)
        del_res = self.client.delete(reverse('expense-detail', args=[exp_res.data['id']]))
        self.assertEqual(del_res.status_code, status.HTTP_204_NO_CONTENT)

        self.assertEqual(self.client.get(reverse('notification-unread-count')).data['unread_count'], 0)

        self.client.force_authenticate(user=self.owner2)
        o2_list2 = self.client.get(reverse('notification-list'))
        self.assertEqual(o2_list2.data['unread_count'], 3)
        self.assertEqual(o2_list2.data['results'][0]['action_type'], 'DELETED')
        self.assertEqual(o2_list2.data['results'][0]['actor_name'], 'Owner One')

        # 4. Owner 2 marks all read -> unread_count becomes 0
        mark_all = self.client.post(reverse('notification-mark-all-read'))
        self.assertEqual(mark_all.status_code, status.HTTP_200_OK)
        self.assertEqual(mark_all.data['marked_count'], 3)
        self.assertEqual(mark_all.data['unread_count'], 0)

    def test_owner_push_token_registration_and_permissions(self):
        from finance.models import DevicePushToken

        # Non-owners cannot register push tokens
        self.client.force_authenticate(user=self.manager)
        r_forbid = self.client.post(
            reverse('notification-register-device'),
            {'token': 'ExponentPushToken[mgr-blocked]', 'platform': 'android'},
            format='json',
        )
        self.assertEqual(r_forbid.status_code, status.HTTP_403_FORBIDDEN)

        # Owner registers and unregisters push token cleanly
        self.client.force_authenticate(user=self.owner1)
        r_reg = self.client.post(
            reverse('notification-register-device'),
            {'token': 'ExponentPushToken[owner-device-1]', 'platform': 'android', 'device_name': 'Pixel'},
            format='json',
        )
        self.assertEqual(r_reg.status_code, status.HTTP_200_OK)
        self.assertTrue(
            DevicePushToken.objects.filter(
                user=self.owner1, token='ExponentPushToken[owner-device-1]', is_active=True
            ).exists()
        )

        r_unreg = self.client.post(
            reverse('notification-unregister-device'),
            {'token': 'ExponentPushToken[owner-device-1]'},
            format='json',
        )
        self.assertEqual(r_unreg.status_code, status.HTTP_200_OK)
        self.assertFalse(
            DevicePushToken.objects.get(token='ExponentPushToken[owner-device-1]').is_active
        )


