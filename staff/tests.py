from datetime import date
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from defaults.models import Designation
from staff.models import StaffProfile, AttendanceRecord, SalarySlip, AdvanceLoan

User = get_user_model()


class HourlyPayrollAndApprovalTests(APITestCase):
    def setUp(self):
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

        self.client.force_authenticate(user=self.owner)

        self.desig_cashier, _ = Designation.objects.get_or_create(name="Cashier", defaults={"default_role": "STAFF"})
        self.desig_manager, _ = Designation.objects.get_or_create(name="Manager", defaults={"default_role": "MANAGER"})

        self.staff = StaffProfile.objects.create(
            name="Shilpa",
            phone="9876543210",
            designation=self.desig_cashier,
            join_date=date(2026, 1, 1),
            hourly_rate=Decimal("100.00"),
            full_day_hours=Decimal("12.00"),
            half_day_hours=Decimal("6.00"),
            is_active=True
        )

    def test_hourly_salary_generation_no_paid_leave_and_flat_extra_hours(self):
        # Day 1: Full day (12h)
        # Day 2: Half day (6h)
        # Day 3: Full day + 1 extra hr (13h -> flat rate 13 * 100 = 1300)
        # Day 4: Leave (0h - no paid leave)
        # Day 5: Absent (0h)
        AttendanceRecord.objects.create(staff=self.staff, date=date(2026, 6, 1), status='PRESENT', hours_worked=Decimal('12.00'), approval_status='APPROVED')
        AttendanceRecord.objects.create(staff=self.staff, date=date(2026, 6, 2), status='HALF', hours_worked=Decimal('6.00'), approval_status='APPROVED')
        AttendanceRecord.objects.create(staff=self.staff, date=date(2026, 6, 3), status='CUSTOM', hours_worked=Decimal('13.00'), approval_status='APPROVED')
        AttendanceRecord.objects.create(staff=self.staff, date=date(2026, 6, 4), status='LEAVE', hours_worked=Decimal('0.00'), approval_status='APPROVED')
        AttendanceRecord.objects.create(staff=self.staff, date=date(2026, 6, 5), status='ABSENT', hours_worked=Decimal('0.00'), approval_status='APPROVED')
        # Day 6: Unapproved manager entry (should NOT be counted in salary!)
        AttendanceRecord.objects.create(staff=self.staff, date=date(2026, 6, 6), status='PRESENT', hours_worked=Decimal('12.00'), approval_status='PENDING')

        url = reverse('salary-generate-salaries')
        response = self.client.post(url, {'month': '2026-06'}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        slip = SalarySlip.objects.get(staff=self.staff, month='2026-06')
        # Total approved hours = 12 + 6 + 13 + 0 + 0 = 31.00 hrs
        self.assertEqual(slip.total_hours, Decimal('31.00'))
        self.assertEqual(slip.hourly_rate_snapshot, Decimal('100.00'))
        self.assertEqual(slip.gross, Decimal('3100.00'))
        self.assertEqual(slip.net, Decimal('3100.00'))
        self.assertEqual(slip.working_days, 30)

        # Generating for a month with 0 approved hours should NOT create an empty slip
        res_empty = self.client.post(url, {'month': '2026-07'}, format='json')
        self.assertEqual(res_empty.status_code, status.HTTP_200_OK)
        self.assertFalse(SalarySlip.objects.filter(staff=self.staff, month='2026-07').exists())

    def test_manager_attendance_submission_and_edit_requires_admin_approval(self):
        bulk_url = reverse('attendance-bulk-save')
        approve_url = reverse('attendance-approve-date')
        reject_url = reverse('attendance-reject-date')

        # 1. Manager submits attendance for a new date -> PENDING
        self.client.force_authenticate(user=self.manager)
        res = self.client.post(bulk_url, {
            'dateStr': '2026-06-10',
            'gridRecords': [
                {'staff_id': str(self.staff.id), 'status': 'PRESENT', 'hours_worked': 12}
            ]
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['approval_status'], 'PENDING')

        rec = AttendanceRecord.objects.get(staff=self.staff, date=date(2026, 6, 10))
        self.assertEqual(rec.approval_status, 'PENDING')
        self.assertEqual(rec.hours_worked, Decimal('12.00'))

        # Manager cannot self-approve
        res_forbid = self.client.post(approve_url, {'dateStr': '2026-06-10'}, format='json')
        self.assertEqual(res_forbid.status_code, status.HTTP_403_FORBIDDEN)

        # 2. Owner approves the date
        self.client.force_authenticate(user=self.owner)
        res_app = self.client.post(approve_url, {'dateStr': '2026-06-10'}, format='json')
        self.assertEqual(res_app.status_code, status.HTTP_200_OK)
        rec.refresh_from_db()
        self.assertEqual(rec.approval_status, 'APPROVED')

        # 3. Manager proposes an edit on the already-approved date (12h -> 13h) -> PENDING_EDIT
        self.client.force_authenticate(user=self.manager)
        res_edit = self.client.post(bulk_url, {
            'dateStr': '2026-06-10',
            'gridRecords': [
                {'staff_id': str(self.staff.id), 'status': 'CUSTOM', 'hours_worked': 13}
            ]
        }, format='json')
        self.assertEqual(res_edit.status_code, status.HTTP_200_OK)
        rec.refresh_from_db()
        self.assertEqual(rec.approval_status, 'PENDING_EDIT')
        # Approved value stays 12.00 until Owner approves!
        self.assertEqual(rec.hours_worked, Decimal('12.00'))
        self.assertEqual(rec.pending_hours_worked, Decimal('13.00'))

        # 4. Owner rejects the edit -> reverts to APPROVED with 12.00h
        self.client.force_authenticate(user=self.owner)
        res_rej = self.client.post(reject_url, {'dateStr': '2026-06-10'}, format='json')
        self.assertEqual(res_rej.status_code, status.HTTP_200_OK)
        rec.refresh_from_db()
        self.assertEqual(rec.approval_status, 'APPROVED')
        self.assertEqual(rec.hours_worked, Decimal('12.00'))
        self.assertIsNone(rec.pending_hours_worked)

        # 5. Owner directly edits the same date without any lock -> immediately APPROVED
        res_owner_edit = self.client.post(bulk_url, {
            'dateStr': '2026-06-10',
            'gridRecords': [
                {'staff_id': str(self.staff.id), 'status': 'CUSTOM', 'hours_worked': 13.5}
            ]
        }, format='json')
        self.assertEqual(res_owner_edit.status_code, status.HTTP_200_OK)
        rec.refresh_from_db()
        self.assertEqual(rec.approval_status, 'APPROVED')
        self.assertEqual(rec.hours_worked, Decimal('13.50'))

    def test_admin_can_edit_staff_profile_and_sync_role(self):
        # Create via API so linked CustomUser is created
        create_url = reverse('staff-list')
        res = self.client.post(create_url, {
            'name': 'Karan Patel',
            'phone': '9123456789',
            'designation': 'Cashier',
            'join_date': '2026-02-01',
            'hourly_rate': '60.00',
            'full_day_hours': '12.00',
            'half_day_hours': '6.00',
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        staff_id = res.data['id']
        profile = StaffProfile.objects.get(id=staff_id)
        self.assertEqual(profile.user.role, 'STAFF')

        # Edit hourly rate and promote designation to Manager
        detail_url = reverse('staff-detail', args=[staff_id])
        res_patch = self.client.patch(detail_url, {
            'hourly_rate': '85.50',
            'designation': 'Manager',
            'name': 'Karan P.'
        }, format='json')
        self.assertEqual(res_patch.status_code, status.HTTP_200_OK)
        profile.refresh_from_db()
        self.assertEqual(profile.hourly_rate, Decimal('85.50'))
        self.assertEqual(profile.user.role, 'MANAGER')
        self.assertEqual(profile.user.name, 'Karan P.')

        # Designations API is read-only and lists active designations
        desig_url = reverse('designation-list')
        res_list = self.client.get(desig_url)
        self.assertEqual(res_list.status_code, status.HTTP_200_OK)
        names = [d['name'] for d in res_list.data]
        self.assertIn('Cashier', names)
        self.assertIn('Manager', names)

        # Creating designation via API is not allowed (managed via Django Super Admin)
        res_post = self.client.post(desig_url, {'name': 'Intern', 'default_role': 'STAFF'}, format='json')
        self.assertEqual(res_post.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_bank_payout_updates_ledger_without_daily_expense_while_cash_adds_expense(self):
        from finance.models import Expense, CashLedger

        # 1. Bank Payout Advance -> updates CashLedger, does NOT create Expense
        adv_url = reverse('advance-list')
        res_bank_adv = self.client.post(adv_url, {
            'staff_id': str(self.staff.id),
            'given_on': '2026-06-15',
            'amount': '1000.00',
            'payment_mode': 'BANK_TRANSFER',
            'monthly_deduction': '500.00',
            'reason': 'Bank advance'
        }, format='json')
        self.assertEqual(res_bank_adv.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Expense.objects.filter(date=date(2026, 6, 15)).count(), 0)
        ledger_15 = CashLedger.objects.get(date=date(2026, 6, 15))
        self.assertEqual(ledger_15.salary_total, Decimal('1000.00'))
        self.assertEqual(ledger_15.closing_balance, Decimal('-1000.00'))

        # 2. Cash Advance -> creates Expense AND updates CashLedger once (no double count)
        res_cash_adv = self.client.post(adv_url, {
            'staff_id': str(self.staff.id),
            'given_on': '2026-06-16',
            'amount': '500.00',
            'payment_mode': 'CASH',
            'monthly_deduction': '500.00',
            'reason': 'Cash advance'
        }, format='json')
        self.assertEqual(res_cash_adv.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Expense.objects.filter(date=date(2026, 6, 16)).count(), 1)
        ledger_16 = CashLedger.objects.get(date=date(2026, 6, 16))
        self.assertEqual(ledger_16.salary_total, Decimal('500.00'))
        self.assertEqual(ledger_16.expense_total, Decimal('0.00'))
        self.assertEqual(ledger_16.closing_balance, Decimal('-1500.00'))

        # 3. Bank Payout Salary Slip -> updates CashLedger, does NOT create Expense
        slip_bank = SalarySlip.objects.create(
            staff=self.staff, month='2026-06', working_days=30, present_days=Decimal('10.0'),
            hourly_rate_snapshot=Decimal('100.00'), total_hours=Decimal('120.00'),
            gross=Decimal('12000.00'), advance_deduction=Decimal('0.00'),
            other_deduction=Decimal('0.00'), net=Decimal('12000.00'), is_paid=False
        )
        res_disb_bank = self.client.post(
            reverse('salary-disburse', args=[slip_bank.id]),
            {'payment_mode': 'BANK_TRANSFER', 'notes': 'Bank salary'},
            format='json'
        )
        self.assertEqual(res_disb_bank.status_code, status.HTTP_200_OK)
        slip_bank.refresh_from_db()
        pay_date = timezone.localdate(slip_bank.payment_date)
        self.assertEqual(Expense.objects.filter(date=pay_date).count(), 0)
        self.assertEqual(CashLedger.objects.get(date=pay_date).salary_total, Decimal('12000.00'))

        # 4. Cash Drawer Salary Slip -> creates Expense AND updates CashLedger
        slip_cash = SalarySlip.objects.create(
            staff=self.staff, month='2026-07', working_days=31, present_days=Decimal('5.0'),
            hourly_rate_snapshot=Decimal('100.00'), total_hours=Decimal('60.00'),
            gross=Decimal('6000.00'), advance_deduction=Decimal('0.00'),
            other_deduction=Decimal('0.00'), net=Decimal('6000.00'), is_paid=False
        )
        res_disb_cash = self.client.post(
            reverse('salary-disburse', args=[slip_cash.id]),
            {'payment_mode': 'CASH', 'notes': 'Cash salary'},
            format='json'
        )
        self.assertEqual(res_disb_cash.status_code, status.HTTP_200_OK)
        slip_cash.refresh_from_db()
        cash_pay_date = timezone.localdate(slip_cash.payment_date)
        self.assertEqual(Expense.objects.filter(date=cash_pay_date).count(), 1)
        self.assertEqual(CashLedger.objects.get(date=cash_pay_date).salary_total, Decimal('18000.00'))

    def test_partial_salary_payments_mixed_modes_and_overpayment_guard(self):
        from finance.models import Expense, CashLedger

        slip = SalarySlip.objects.create(
            staff=self.staff, month='2026-08', working_days=31, present_days=Decimal('10.0'),
            hourly_rate_snapshot=Decimal('100.00'), total_hours=Decimal('120.00'),
            gross=Decimal('12000.00'), advance_deduction=Decimal('0.00'),
            other_deduction=Decimal('0.00'), net=Decimal('12000.00'), is_paid=False
        )
        disb_url = reverse('salary-disburse', args=[slip.id])

        # 1. First partial installment: ₹5,000 via CASH -> Expense created, slip PARTIAL
        res1 = self.client.post(disb_url, {
            'payment_mode': 'CASH',
            'amount': '5000.00',
            'notes': 'First half'
        }, format='json')
        self.assertEqual(res1.status_code, status.HTTP_200_OK)
        self.assertEqual(res1.data['payment_status'], 'PARTIAL')
        self.assertEqual(res1.data['amount_paid'], '5000.00')
        self.assertEqual(res1.data['remaining_amount'], '7000.00')
        self.assertFalse(res1.data['is_paid'])
        self.assertEqual(len(res1.data['payments']), 1)

        slip.refresh_from_db()
        pay_date = timezone.localdate(slip.payment_date)
        self.assertEqual(Expense.objects.filter(date=pay_date, amount=Decimal('5000.00')).count(), 1)
        self.assertEqual(CashLedger.objects.get(date=pay_date).salary_total, Decimal('5000.00'))

        # 2. Overpayment attempt (> remaining ₹7,000) -> 400 Bad Request
        res_over = self.client.post(disb_url, {
            'payment_mode': 'BANK_TRANSFER',
            'amount': '8000.00'
        }, format='json')
        self.assertEqual(res_over.status_code, status.HTTP_400_BAD_REQUEST)

        # 3. Re-running generate_salaries must NOT overwrite the partially paid slip
        res_regen = self.client.post(reverse('salary-generate-salaries'), {'month': '2026-08'}, format='json')
        self.assertEqual(res_regen.status_code, status.HTTP_200_OK)
        slip.refresh_from_db()
        self.assertEqual(slip.amount_paid, Decimal('5000.00'))

        # 4. Second partial installment: ₹7,000 via BANK_TRANSFER -> NO new Expense, slip PAID (MIXED)
        res2 = self.client.post(disb_url, {
            'payment_mode': 'BANK_TRANSFER',
            'amount': '7000.00',
            'notes': 'Final balance'
        }, format='json')
        self.assertEqual(res2.status_code, status.HTTP_200_OK)
        self.assertEqual(res2.data['payment_status'], 'PAID')
        self.assertEqual(res2.data['amount_paid'], '12000.00')
        self.assertEqual(res2.data['remaining_amount'], '0.00')
        self.assertTrue(res2.data['is_paid'])
        self.assertEqual(res2.data['mode'], 'MIXED')
        self.assertEqual(len(res2.data['payments']), 2)

        # Still only 1 Expense (the ₹5,000 Cash one), while CashLedger has full ₹12,000
        self.assertEqual(Expense.objects.filter(date=pay_date).count(), 1)
        self.assertEqual(CashLedger.objects.get(date=pay_date).salary_total, Decimal('12000.00'))

