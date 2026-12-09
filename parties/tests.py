from datetime import date, timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from defaults.models import VendorType
from finance.models import Purchase, CashLedger, DailyBilling
from parties.models import Vendor, VendorPayment, Customer, CustomerSale, CustomerPayment

User = get_user_model()


class VendorManagementTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="vendor_owner@sfms.com",
            username="vendor_owner",
            name="Owner",
            role="OWNER",
        )
        self.owner.set_password("owner123")
        self.owner.save()

        self.manager = User.objects.create_user(
            email="vendor_manager@sfms.com",
            username="vendor_manager",
            name="Manager",
            role="MANAGER",
        )
        self.manager.set_password("manager123")
        self.manager.save()

        self.staff = User.objects.create_user(
            email="vendor_staff@sfms.com",
            username="vendor_staff",
            name="Staff",
            role="STAFF",
        )
        self.staff.set_password("staff123")
        self.staff.save()

        self.vt_supplier, _ = VendorType.objects.get_or_create(name="Supplier")
        self.vt_wholesaler, _ = VendorType.objects.get_or_create(name="Wholesaler")

    def test_vendor_crud_and_rbac(self):
        # Staff cannot list vendor types or vendors
        self.client.force_authenticate(user=self.staff)
        res = self.client.get(reverse('vendor-list'))
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        vt_staff_res = self.client.get(reverse('vendor-type-list'))
        self.assertEqual(vt_staff_res.status_code, status.HTTP_403_FORBIDDEN)

        # Manager can list dynamic vendor types and create/list vendors
        self.client.force_authenticate(user=self.manager)
        vt_res = self.client.get(reverse('vendor-type-list'))
        self.assertEqual(vt_res.status_code, status.HTTP_200_OK)
        self.assertTrue(any(item['name'] == 'Wholesaler' for item in vt_res.data))

        create_res = self.client.post(
            reverse('vendor-list'),
            {
                "name": "Fresh Dairy Wholesale",
                "phone": "9876543210",
                "company_name": "Fresh Dairy Pvt Ltd",
                "vendor_type": str(self.vt_wholesaler.id),
                "address": "Market Road",
            },
            format='json',
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        vendor_id = create_res.data['id']
        self.assertEqual(create_res.data['vendor_type_name'], "Wholesaler")
        self.assertEqual(create_res.data['remaining_balance'], "0.00")

        # Manager cannot edit or delete vendor (Owner only)
        patch_res = self.client.patch(
            reverse('vendor-detail', args=[vendor_id]),
            {"name": "Renamed"},
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_403_FORBIDDEN)

        # Owner can update vendor
        self.client.force_authenticate(user=self.owner)
        owner_patch = self.client.patch(
            reverse('vendor-detail', args=[vendor_id]),
            {"name": "Fresh Dairy Main"},
            format='json',
        )
        self.assertEqual(owner_patch.status_code, status.HTTP_200_OK)
        self.assertEqual(owner_patch.data['name'], "Fresh Dairy Main")

    def test_credit_partial_full_purchases_and_cash_ledger(self):
        self.client.force_authenticate(user=self.owner)
        vendor = Vendor.objects.create(
            name="Malabar Spices",
            phone="9988776655",
            vendor_type=self.vt_supplier,
        )

        day_1 = date.today() - timedelta(days=2)
        day_2 = date.today() - timedelta(days=1)
        day_3 = date.today()

        # Seed Day 1 billing ₹20,000 so opening/closing balances are easy to inspect
        DailyBilling.objects.create(
            date=day_1,
            total_bills=20,
            cash_amount=Decimal("20000.00"),
            gpay_amount=Decimal("0.00"),
            created_by=self.owner,
        )

        # 1. Full Credit Purchase on Day 1 (₹10,000, paid 0 now) -> CashLedger purchase_total MUST remain 0.00
        credit_res = self.client.post(
            reverse('purchase-list'),
            {
                "date": day_1.isoformat(),
                "type": "Supplier",
                "vendor": str(vendor.id),
                "description": "Bulk cardamom & pepper",
                "amount": "10000.00",
                "payment_mode": "CREDIT",
                "initial_paid_amount": "0.00",
            },
            format='json',
        )
        self.assertEqual(credit_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(credit_res.data['payment_status'], 'CREDIT')
        self.assertEqual(credit_res.data['remaining_amount'], '10000.00')
        self.assertEqual(VendorPayment.objects.filter(vendor=vendor).count(), 0)

        ledger_1 = CashLedger.objects.get(date=day_1)
        self.assertEqual(ledger_1.purchase_total, Decimal("0.00"))
        self.assertEqual(ledger_1.closing_balance, Decimal("20000.00"))

        # 2. Partial Paid Purchase on Day 2 (₹5,000 total, ₹2,000 paid via BANK_TRANSFER now)
        partial_res = self.client.post(
            reverse('purchase-list'),
            {
                "date": day_2.isoformat(),
                "type": "Supplier",
                "vendor": str(vendor.id),
                "description": "Dry fruits stock",
                "amount": "5000.00",
                "payment_mode": "BANK_TRANSFER",
                "initial_paid_amount": "2000.00",
            },
            format='json',
        )
        self.assertEqual(partial_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(partial_res.data['payment_status'], 'PARTIAL')
        self.assertEqual(partial_res.data['amount_paid'], '2000.00')
        self.assertEqual(partial_res.data['remaining_amount'], '3000.00')

        ledger_2 = CashLedger.objects.get(date=day_2)
        self.assertEqual(ledger_2.purchase_total, Decimal("2000.00"))
        self.assertEqual(ledger_2.closing_balance, Decimal("18000.00"))

        vendor.refresh_from_db()
        self.assertEqual(vendor.total_purchased, Decimal("15000.00"))
        self.assertEqual(vendor.total_paid, Decimal("2000.00"))
        self.assertEqual(vendor.remaining_balance, Decimal("13000.00"))

        # 3. Overpayment guard: paying ₹15,000 when due is ₹13,000 must fail with 400
        overpay_res = self.client.post(
            reverse('vendor-payment-list'),
            {
                "vendor": str(vendor.id),
                "date": day_3.isoformat(),
                "amount": "15000.00",
                "payment_mode": "CASH",
                "add_to_expense": True,
                "notes": "Too much",
            },
            format='json',
        )
        self.assertEqual(overpay_res.status_code, status.HTTP_400_BAD_REQUEST)

        # 4. Future date rejection
        future_res = self.client.post(
            reverse('vendor-payment-list'),
            {
                "vendor": str(vendor.id),
                "date": (date.today() + timedelta(days=1)).isoformat(),
                "amount": "1000.00",
                "payment_mode": "CASH",
                "add_to_expense": True,
            },
            format='json',
        )
        self.assertEqual(future_res.status_code, status.HTTP_400_BAD_REQUEST)

        # 5. Later partial settlement on Day 3 (₹6,000 via CASH) -> CashLedger Day 3 deducts ₹6,000
        settle_res = self.client.post(
            reverse('vendor-payment-list'),
            {
                "vendor": str(vendor.id),
                "date": day_3.isoformat(),
                "amount": "6000.00",
                "payment_mode": "CASH",
                "add_to_expense": True,
                "notes": "Weekly settlement",
            },
            format='json',
        )
        self.assertEqual(settle_res.status_code, status.HTTP_201_CREATED)

        ledger_3 = CashLedger.objects.get(date=day_3)
        self.assertEqual(ledger_3.purchase_total, Decimal("6000.00"))
        self.assertEqual(ledger_3.closing_balance, Decimal("12000.00"))

        vendor.refresh_from_db()
        self.assertEqual(vendor.total_paid, Decimal("8000.00"))
        self.assertEqual(vendor.remaining_balance, Decimal("7000.00"))

        # 6. Deleting a vendor with history returns 400 instead of 500
        del_vendor_res = self.client.delete(reverse('vendor-detail', args=[vendor.id]))
        self.assertEqual(del_vendor_res.status_code, status.HTTP_400_BAD_REQUEST)

        # 7. Deleting the partial purchase cascades its upfront VendorPayment and updates Day 2 & Day 3 ledgers
        partial_purchase_id = partial_res.data['id']
        del_purchase_res = self.client.delete(reverse('purchase-detail', args=[partial_purchase_id]))
        self.assertEqual(del_purchase_res.status_code, status.HTTP_204_NO_CONTENT)

        ledger_2.refresh_from_db()
        ledger_3.refresh_from_db()
        self.assertEqual(ledger_2.purchase_total, Decimal("0.00"))
        self.assertEqual(ledger_2.closing_balance, Decimal("20000.00"))
        self.assertEqual(ledger_3.opening_balance, Decimal("20000.00"))
        self.assertEqual(ledger_3.closing_balance, Decimal("14000.00"))

    def test_adhoc_shop_purchase_cash_vs_credit_ledger(self):
        from finance.models import Expense

        self.client.force_authenticate(user=self.owner)
        today = date.today()
        DailyBilling.objects.create(
            date=today,
            total_bills=5,
            cash_amount=Decimal("5000.00"),
            gpay_amount=Decimal("0.00"),
            created_by=self.owner,
        )

        # Ad-hoc Cash purchase with add_to_expense=True -> adds Expense AND deducts CashLedger ONCE
        res_cash = self.client.post(
            reverse('purchase-list'),
            {
                "date": today.isoformat(),
                "type": "Shop",
                "purchased_from": "Local Market",
                "description": "Packing bags",
                "amount": "500.00",
                "payment_mode": "CASH",
                "add_to_expense": True,
            },
            format='json',
        )
        self.assertEqual(res_cash.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_cash.data['payment_status'], 'PAID')
        self.assertEqual(Expense.objects.filter(date=today, category__name='Purchases').count(), 1)

        # Ad-hoc GPay purchase with add_to_expense=False -> CashLedger deducts, NO Expense created
        res_gpay = self.client.post(
            reverse('purchase-list'),
            {
                "date": today.isoformat(),
                "type": "Shop",
                "purchased_from": "Hardware Store",
                "description": "Tape roll",
                "amount": "200.00",
                "payment_mode": "GPAY",
                "add_to_expense": False,
            },
            format='json',
        )
        self.assertEqual(res_gpay.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Expense.objects.filter(date=today, category__name='Purchases').count(), 1)

        # Ad-hoc Credit purchase -> does NOT deduct cash and does NOT add expense
        res_credit = self.client.post(
            reverse('purchase-list'),
            {
                "date": today.isoformat(),
                "type": "Shop",
                "purchased_from": "Local Bakery",
                "description": "Buns on credit",
                "amount": "300.00",
                "payment_mode": "CREDIT",
            },
            format='json',
        )
        self.assertEqual(res_credit.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_credit.data['payment_status'], 'CREDIT')

        ledger = CashLedger.objects.get(date=today)
        self.assertEqual(ledger.purchase_total, Decimal("700.00"))
        self.assertEqual(ledger.expense_total, Decimal("0.00"))
        self.assertEqual(ledger.closing_balance, Decimal("4300.00"))

        # Deleting the cash purchase cascades its linked Expense and updates ledger
        del_res = self.client.delete(reverse('purchase-detail', args=[res_cash.data['id']]))
        self.assertEqual(del_res.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(Expense.objects.filter(date=today, category__name='Purchases').count(), 0)
        ledger.refresh_from_db()
        self.assertEqual(ledger.purchase_total, Decimal("200.00"))
        self.assertEqual(ledger.closing_balance, Decimal("4800.00"))

    def test_vendor_field_validations(self):
        self.client.force_authenticate(user=self.owner)
        url = reverse('vendor-list')

        # 1. Invalid phone (letters / too short / invalid leading digit)
        for bad_phone in ["abcdefghij", "98765", "1234567890", "9876543210123"]:
            res = self.client.post(
                url,
                {
                    "name": "Valid Vendor",
                    "phone": bad_phone,
                    "vendor_type": str(self.vt_supplier.id),
                },
                format='json',
            )
            self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn('phone', res.data)

        # 2. Invalid name (too short or digits only)
        for bad_name in ["A", "12345"]:
            res = self.client.post(
                url,
                {
                    "name": bad_name,
                    "phone": "9876543211",
                    "vendor_type": str(self.vt_supplier.id),
                },
                format='json',
            )
            self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn('name', res.data)

        # 3. Valid vendor with +91 formatting normalizes cleanly to 10 digits
        ok_res = self.client.post(
            url,
            {
                "name": "  Kerala Traders  ",
                "phone": "+91 98765-43211",
                "vendor_type": str(self.vt_supplier.id),
            },
            format='json',
        )
        self.assertEqual(ok_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(ok_res.data['name'], "Kerala Traders")
        self.assertEqual(ok_res.data['phone'], "9876543211")

        # 4. Duplicate phone is rejected
        dup_res = self.client.post(
            url,
            {
                "name": "Another Vendor",
                "phone": "9876543211",
                "vendor_type": str(self.vt_supplier.id),
            },
            format='json',
        )
        self.assertEqual(dup_res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('phone', dup_res.data)

    def test_vendor_payment_bank_vs_cash_expense_and_ledger_no_double_count(self):
        from finance.models import Expense

        self.client.force_authenticate(user=self.owner)
        today = date.today()
        vendor = Vendor.objects.create(
            name="Cochin Traders",
            phone="9847012345",
            vendor_type=self.vt_supplier,
        )
        DailyBilling.objects.create(
            date=today,
            total_bills=10,
            cash_amount=Decimal("20000.00"),
            gpay_amount=Decimal("0.00"),
            created_by=self.owner,
        )

        # 1. Credit purchase ₹15,000 -> no expense, no ledger deduction
        self.client.post(
            reverse('purchase-list'),
            {
                "date": today.isoformat(),
                "type": "Supplier",
                "vendor": str(vendor.id),
                "description": "Stock lot",
                "amount": "15000.00",
                "payment_mode": "CREDIT",
                "initial_paid_amount": "0.00",
            },
            format='json',
        )
        self.assertEqual(Expense.objects.filter(date=today).count(), 0)
        ledger = CashLedger.objects.get(date=today)
        self.assertEqual(ledger.purchase_total, Decimal("0.00"))
        self.assertEqual(ledger.closing_balance, Decimal("20000.00"))

        # 2. Omitting add_to_expense must fail validation (user must pick Yes or No)
        res_missing = self.client.post(
            reverse('vendor-payment-list'),
            {
                "vendor": str(vendor.id),
                "date": today.isoformat(),
                "amount": "1000.00",
                "payment_mode": "CASH",
            },
            format='json',
        )
        self.assertEqual(res_missing.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('add_to_expense', res_missing.data)

        # 3. add_to_expense=False (e.g. BANK_TRANSFER ₹3,000) -> CashLedger updated, NO daily Expense created
        res_bank = self.client.post(
            reverse('vendor-payment-list'),
            {
                "vendor": str(vendor.id),
                "date": today.isoformat(),
                "amount": "3000.00",
                "payment_mode": "BANK_TRANSFER",
                "add_to_expense": False,
                "notes": "NEFT transfer",
            },
            format='json',
        )
        self.assertEqual(res_bank.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Expense.objects.filter(date=today).count(), 0)
        ledger.refresh_from_db()
        self.assertEqual(ledger.purchase_total, Decimal("3000.00"))
        self.assertEqual(ledger.expense_total, Decimal("0.00"))
        self.assertEqual(ledger.closing_balance, Decimal("17000.00"))

        # 4. add_to_expense=True (CASH ₹4,000) -> daily Expense created AND CashLedger updated ONCE (no double count)
        res_cash = self.client.post(
            reverse('vendor-payment-list'),
            {
                "vendor": str(vendor.id),
                "date": today.isoformat(),
                "amount": "4000.00",
                "payment_mode": "CASH",
                "add_to_expense": True,
                "notes": "Drawer cash",
            },
            format='json',
        )
        self.assertEqual(res_cash.status_code, status.HTTP_201_CREATED)
        cash_expenses = Expense.objects.filter(date=today, category__name='Vendor Payments')
        self.assertEqual(cash_expenses.count(), 1)
        cash_exp = cash_expenses.first()
        self.assertEqual(cash_exp.amount, Decimal("4000.00"))
        self.assertEqual(cash_exp.paid_to, "Cochin Traders")

        ledger.refresh_from_db()
        self.assertEqual(ledger.purchase_total, Decimal("7000.00"))
        self.assertEqual(ledger.expense_total, Decimal("0.00"))
        self.assertEqual(ledger.closing_balance, Decimal("13000.00"))

        # 5. add_to_expense=True (GPAY ₹2,000) -> daily Expense created AND CashLedger updated ONCE
        res_gpay = self.client.post(
            reverse('vendor-payment-list'),
            {
                "vendor": str(vendor.id),
                "date": today.isoformat(),
                "amount": "2000.00",
                "payment_mode": "GPAY",
                "add_to_expense": True,
                "notes": "UPI scan",
            },
            format='json',
        )
        self.assertEqual(res_gpay.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Expense.objects.filter(date=today, category__name='Vendor Payments').count(), 2)
        ledger.refresh_from_db()
        self.assertEqual(ledger.purchase_total, Decimal("9000.00"))
        self.assertEqual(ledger.expense_total, Decimal("0.00"))
        self.assertEqual(ledger.closing_balance, Decimal("11000.00"))

        # 5. Linked Expense cannot be directly deleted from /expenses/; deleting VendorPayment cascades it cleanly
        del_exp_res = self.client.delete(reverse('expense-detail', args=[cash_exp.id]))
        self.assertEqual(del_exp_res.status_code, status.HTTP_400_BAD_REQUEST)

        del_vp_res = self.client.delete(reverse('vendor-payment-detail', args=[res_cash.data['id']]))
        self.assertEqual(del_vp_res.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Expense.objects.filter(id=cash_exp.id).exists())
        ledger.refresh_from_db()
        self.assertEqual(ledger.purchase_total, Decimal("5000.00"))
        self.assertEqual(ledger.closing_balance, Decimal("15000.00"))


class CustomerManagementTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="cust_owner@sfms.com",
            username="cust_owner",
            name="Owner",
            role="OWNER",
        )
        self.owner.set_password("owner123")
        self.owner.save()

        self.manager = User.objects.create_user(
            email="cust_manager@sfms.com",
            username="cust_manager",
            name="Manager",
            role="MANAGER",
        )
        self.manager.set_password("manager123")
        self.manager.save()

        self.staff = User.objects.create_user(
            email="cust_staff@sfms.com",
            username="cust_staff",
            name="Staff",
            role="STAFF",
        )
        self.staff.set_password("staff123")
        self.staff.save()

    def test_customer_crud_rbac_and_validations(self):
        # Staff cannot access customers
        self.client.force_authenticate(user=self.staff)
        res_staff = self.client.get(reverse('customer-list'))
        self.assertEqual(res_staff.status_code, status.HTTP_403_FORBIDDEN)

        # Manager can create & list customers
        self.client.force_authenticate(user=self.manager)
        bad_phone = self.client.post(
            reverse('customer-list'),
            {"name": "Anil Kumar", "phone": "12345"},
            format='json',
        )
        self.assertEqual(bad_phone.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('phone', bad_phone.data)

        bad_name = self.client.post(
            reverse('customer-list'),
            {"name": "123", "phone": "9847123456"},
            format='json',
        )
        self.assertEqual(bad_name.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('name', bad_name.data)

        create_res = self.client.post(
            reverse('customer-list'),
            {"name": "  Anil Kumar  ", "phone": "+91 98471-23456", "address": "MG Road"},
            format='json',
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(create_res.data['name'], "Anil Kumar")
        self.assertEqual(create_res.data['phone'], "9847123456")
        self.assertEqual(create_res.data['remaining_balance'], "0.00")
        customer_id = create_res.data['id']

        # Duplicate phone blocked
        dup_res = self.client.post(
            reverse('customer-list'),
            {"name": "Other Customer", "phone": "9847123456"},
            format='json',
        )
        self.assertEqual(dup_res.status_code, status.HTTP_400_BAD_REQUEST)

        # Manager cannot edit customer
        patch_mgr = self.client.patch(
            reverse('customer-detail', args=[customer_id]),
            {"name": "Anil K."},
            format='json',
        )
        self.assertEqual(patch_mgr.status_code, status.HTTP_403_FORBIDDEN)

        # Owner can edit customer
        self.client.force_authenticate(user=self.owner)
        patch_owner = self.client.patch(
            reverse('customer-detail', args=[customer_id]),
            {"name": "Anil K."},
            format='json',
        )
        self.assertEqual(patch_owner.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_owner.data['name'], "Anil K.")

    def test_customer_sales_payments_and_cash_ledger_integration(self):
        self.client.force_authenticate(user=self.owner)
        customer = Customer.objects.create(name="Ramesh Nair", phone="9895112233")

        day_1 = date.today() - timedelta(days=2)
        day_2 = date.today() - timedelta(days=1)
        day_3 = date.today()

        # Seed Day 1 billing ₹10,000
        DailyBilling.objects.create(
            date=day_1,
            total_bills=10,
            cash_amount=Decimal("10000.00"),
            gpay_amount=Decimal("0.00"),
            created_by=self.owner,
        )

        # 1. Day 1: Full Credit Sale ₹3,000 (included in ₹10,000 Total Sale -> realized CashLedger billing = ₹7,000)
        sale1_res = self.client.post(
            reverse('customer-sale-list'),
            {
                "customer": str(customer.id),
                "date": day_1.isoformat(),
                "description": "Monthly rice & oil",
                "total_amount": "3000.00",
                "payment_mode": "CREDIT",
                "initial_paid_amount": "0.00",
            },
            format='json',
        )
        self.assertEqual(sale1_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(sale1_res.data['payment_status'], 'CREDIT')
        self.assertEqual(sale1_res.data['remaining_amount'], '3000.00')
        ledger_1 = CashLedger.objects.get(date=day_1)
        self.assertEqual(ledger_1.customer_receipts_total, Decimal("0.00"))
        self.assertEqual(ledger_1.billing_total, Decimal("7000.00"))
        self.assertEqual(ledger_1.closing_balance, Decimal("7000.00"))

        # 2. Day 2: Partial Paid Sale ₹2,000 (₹500 paid upfront, include_in_ledger=False to avoid DailyBilling double-count)
        sale2_res = self.client.post(
            reverse('customer-sale-list'),
            {
                "customer": str(customer.id),
                "date": day_2.isoformat(),
                "description": "Groceries pack",
                "total_amount": "2000.00",
                "payment_mode": "CASH",
                "initial_paid_amount": "500.00",
                "include_in_ledger": False,
            },
            format='json',
        )
        self.assertEqual(sale2_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(sale2_res.data['payment_status'], 'PARTIAL')
        self.assertEqual(sale2_res.data['amount_paid'], '500.00')
        self.assertEqual(sale2_res.data['remaining_amount'], '1500.00')

        ledger_2 = CashLedger.objects.get(date=day_2)
        self.assertEqual(ledger_2.customer_receipts_total, Decimal("0.00"))
        self.assertEqual(ledger_2.closing_balance, Decimal("7000.00"))

        customer.refresh_from_db()
        self.assertEqual(customer.total_purchased, Decimal("5000.00"))
        self.assertEqual(customer.total_paid, Decimal("500.00"))
        self.assertEqual(customer.remaining_balance, Decimal("4500.00"))

        # 3. Overpayment guard (> ₹4,500) -> 400
        overpay = self.client.post(
            reverse('customer-payment-list'),
            {
                "customer": str(customer.id),
                "date": day_3.isoformat(),
                "amount": "5000.00",
                "payment_mode": "CASH",
            },
            format='json',
        )
        self.assertEqual(overpay.status_code, status.HTTP_400_BAD_REQUEST)

        # 4. Future date blocked -> 400
        future_pay = self.client.post(
            reverse('customer-payment-list'),
            {
                "customer": str(customer.id),
                "date": (date.today() + timedelta(days=1)).isoformat(),
                "amount": "500.00",
                "payment_mode": "GPAY",
            },
            format='json',
        )
        self.assertEqual(future_pay.status_code, status.HTTP_400_BAD_REQUEST)

        # 5. Day 3: Later credit recovery ₹2,500 (GPAY, include_in_ledger=True default) -> adds to CashLedger!
        pay_res = self.client.post(
            reverse('customer-payment-list'),
            {
                "customer": str(customer.id),
                "date": day_3.isoformat(),
                "amount": "2500.00",
                "payment_mode": "GPAY",
                "notes": "Weekly settlement",
            },
            format='json',
        )
        self.assertEqual(pay_res.status_code, status.HTTP_201_CREATED)
        ledger_3 = CashLedger.objects.get(date=day_3)
        self.assertEqual(ledger_3.customer_receipts_total, Decimal("2500.00"))
        self.assertEqual(ledger_3.closing_balance, Decimal("9500.00"))

        customer.refresh_from_db()
        self.assertEqual(customer.total_paid, Decimal("3000.00"))
        self.assertEqual(customer.remaining_balance, Decimal("2000.00"))

        # 6. Deleting customer with history returns 400
        del_cust = self.client.delete(reverse('customer-detail', args=[customer.id]))
        self.assertEqual(del_cust.status_code, status.HTTP_400_BAD_REQUEST)

        # 7. Deleting payment updates customer balance and CashLedger cleanly
        del_pay = self.client.delete(reverse('customer-payment-detail', args=[pay_res.data['id']]))
        self.assertEqual(del_pay.status_code, status.HTTP_204_NO_CONTENT)
        ledger_3.refresh_from_db()
        self.assertEqual(ledger_3.customer_receipts_total, Decimal("0.00"))
        self.assertEqual(ledger_3.closing_balance, Decimal("7000.00"))
        customer.refresh_from_db()
        self.assertEqual(customer.remaining_balance, Decimal("4500.00"))
