from datetime import date
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.urls import reverse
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

