from datetime import date
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from users.models import CustomUser
from staff.models import StaffProfile, AttendanceRecord, SalarySlip, AdvanceLoan

User = get_user_model()

class SalaryGenerationTests(APITestCase):
    def setUp(self):
        # Create owner to authenticate and execute POST request
        self.owner = User.objects.create_user(
            email="owner@sfms.com",
            username="owner",
            name="Owner User",
            role="OWNER"
        )
        self.owner.set_password("owner123")
        self.owner.save()
        self.client.force_authenticate(user=self.owner)

        # Create an active staff profile
        self.staff = StaffProfile.objects.create(
            name="Shilpa",
            phone="9876543210",
            designation="Cashier",
            join_date=date(2026, 1, 1),
            base_salary=Decimal("15000.00"),
            is_active=True
        )

    def test_generate_salaries_successful(self):
        # Mark some attendance
        # 1 present day, 1 half day, 1 paid leave, 1 absent day, 1 unpaid leave
        AttendanceRecord.objects.create(staff=self.staff, date=date(2026, 6, 1), status='PRESENT')
        AttendanceRecord.objects.create(staff=self.staff, date=date(2026, 6, 2), status='HALF')
        AttendanceRecord.objects.create(staff=self.staff, date=date(2026, 6, 3), status='LEAVE', leave_type='PAID')
        AttendanceRecord.objects.create(staff=self.staff, date=date(2026, 6, 4), status='ABSENT')
        AttendanceRecord.objects.create(staff=self.staff, date=date(2026, 6, 5), status='LEAVE', leave_type='UNPAID')

        url = reverse('salary-generate-salaries')  # DRF DefaultRouter action name
        data = {'month': '2026-06'}
        response = self.client.post(url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Verify a SalarySlip has been created
        slips = SalarySlip.objects.filter(staff=self.staff, month='2026-06')
        self.assertEqual(slips.count(), 1)
        slip = slips.first()
        
        # working_days in June 2026 is 30 calendar days
        # Marked days: 5 days (1 present + 0.5 half + 1.0 paid leave = 2.5 present days)
        # PAID leaves are included, UNPAID leaves and ABSENT days are excluded.
        self.assertEqual(float(slip.present_days), 2.5)
        self.assertEqual(slip.working_days, 30)
        
        # Gross salary: (15000.00 / 30) * 2.5 = 1250.00
        expected_gross = round((Decimal("15000.00") / 30) * Decimal("2.5"), 2)
        self.assertEqual(slip.gross, expected_gross)
        self.assertEqual(slip.net, expected_gross)
