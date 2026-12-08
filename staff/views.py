from datetime import datetime, date
from decimal import Decimal
from django.db import transaction
from django.utils import timezone
from rest_framework import viewsets, status, response, decorators, permissions
from rest_framework.permissions import IsAuthenticated
from users.permissions import IsOwner, IsManager, IsStaff
from .models import StaffProfile, AttendanceRecord, AdvanceLoan, SalarySlip
from .serializers import (
    StaffProfileSerializer, AttendanceRecordSerializer,
    AdvanceLoanSerializer, SalarySlipSerializer
)

class StaffProfileViewSet(viewsets.ModelViewSet):
    queryset = StaffProfile.objects.all().order_by('name')
    serializer_class = StaffProfileSerializer
    
    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [IsStaff()]
        return [IsOwner()]

    def get_queryset(self):
        user = self.request.user
        if user.role == 'STAFF':
            staff_profile = getattr(user, 'staff_profile', None)
            if staff_profile:
                return StaffProfile.objects.filter(id=staff_profile.id).order_by('name')
            return StaffProfile.objects.none()
        return StaffProfile.objects.all().order_by('name')

    def perform_create(self, serializer):
        import uuid
        from users.models import CustomUser
        
        name = serializer.validated_data.get('name')
        phone = serializer.validated_data.get('phone', '')
        designation = serializer.validated_data.get('designation', '')
        
        # Determine user role
        if 'MANAGER' in designation.upper():
            role = 'MANAGER'
        else:
            role = 'STAFF'
            
        # Determine unique username
        base_username = name.lower().replace(' ', '')
        base_username = ''.join(c for c in base_username if c.isalnum())
        if not base_username:
            base_username = 'staff'
            
        username = base_username
        if CustomUser.objects.filter(username=username).exists():
            clean_phone = ''.join(c for c in phone if c.isdigit())
            suffix = clean_phone[-4:] if len(clean_phone) >= 4 else str(uuid.uuid4())[:4]
            username = f"{base_username}_{suffix}"
            
        if CustomUser.objects.filter(username=username).exists():
            username = f"{base_username}_{str(uuid.uuid4())[:4]}"
            
        # Determine password (first name + 1234)
        first_name = name.lower().split()[0] if name else "user"
        first_name = ''.join(c for c in first_name if c.isalnum())
        password = f"{first_name}1234"
        
        email = f"{username}@sfms.com"
        
        with transaction.atomic():
            # Create user
            user = CustomUser.objects.create_user(
                username=username,
                email=email,
                name=name,
                role=role,
                is_active=True
            )
            user.set_password(password)
            user.save()
            
            # Save staff profile linked to this user
            serializer.save(user=user)

    def perform_update(self, serializer):
        with transaction.atomic():
            profile = serializer.save()
            if profile.user:
                user = profile.user
                user.is_active = profile.is_active
                user.name = profile.name
                user.save()

    def perform_destroy(self, instance):
        with transaction.atomic():
            user = instance.user
            instance.delete()
            if user:
                user.delete()


class AttendanceRecordViewSet(viewsets.ModelViewSet):
    queryset = AttendanceRecord.objects.all().order_by('-date')
    serializer_class = AttendanceRecordSerializer

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [IsStaff()]
        return [IsManager()]

    def get_queryset(self):
        user = self.request.user
        if user.role == 'STAFF':
            staff_profile = getattr(user, 'staff_profile', None)
            if staff_profile:
                return AttendanceRecord.objects.filter(staff=staff_profile).order_by('-date')
            return AttendanceRecord.objects.none()
        return AttendanceRecord.objects.all().order_by('-date')

    @decorators.action(detail=False, methods=['post'], url_path='bulk-save')
    def bulk_save(self, request):
        date_str = request.data.get('dateStr')
        grid_records = request.data.get('gridRecords', [])
        
        if not date_str or not grid_records:
            return response.Response(
                {"detail": "Missing dateStr or gridRecords."},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Save attendance records in bulk
        with transaction.atomic():
            for rec in grid_records:
                staff_id = rec.get('staff_id')
                status_val = rec.get('status')
                leave_type = rec.get('leave_type', '')
                
                AttendanceRecord.objects.update_or_create(
                    date=date_str,
                    staff_id=staff_id,
                    defaults={
                        'status': status_val,
                        'leave_type': leave_type
                    }
                )
        
        return response.Response(
            {"detail": "Attendance saved successfully."},
            status=status.HTTP_200_OK
        )


class AdvanceLoanViewSet(viewsets.ModelViewSet):
    queryset = AdvanceLoan.objects.all().order_by('-date')
    serializer_class = AdvanceLoanSerializer
    
    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [IsStaff()]
        return [IsOwner()]

    def get_queryset(self):
        user = self.request.user
        if user.role == 'STAFF':
            staff_profile = getattr(user, 'staff_profile', None)
            if staff_profile:
                return AdvanceLoan.objects.filter(staff=staff_profile).order_by('-date')
            return AdvanceLoan.objects.none()
        return AdvanceLoan.objects.all().order_by('-date')

    def perform_create(self, serializer):
        with transaction.atomic():
            # Save the advance loan
            advance = serializer.save()
            
            # Retrieve the staff profile to log as expense automatically
            staff = advance.staff
            
            # Import finance models here to avoid circular imports
            from finance.models import Expense, ExpenseCategory
            
            # Get or create 'Salaries' category
            category, _ = ExpenseCategory.objects.get_or_create(
                name='Salaries',
                defaults={'is_fixed': False}
            )
            
            # Create a finance Expense record to register the outflow
            Expense.objects.create(
                date=advance.date,
                category=category,
                paid_to=staff.name,
                description=f"Salary advance disbursement: {advance.reason or 'No reason provided'}",
                amount=advance.amount,
                created_by=self.request.user
            )


class SalarySlipViewSet(viewsets.ModelViewSet):
    queryset = SalarySlip.objects.all().order_by('-month')
    serializer_class = SalarySlipSerializer
    
    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [IsStaff()]
        return [IsOwner()]

    def get_queryset(self):
        user = self.request.user
        if user.role == 'STAFF':
            staff_profile = getattr(user, 'staff_profile', None)
            if staff_profile:
                return SalarySlip.objects.filter(staff=staff_profile).order_by('-month')
            return SalarySlip.objects.none()
        return SalarySlip.objects.all().order_by('-month')

    @decorators.action(detail=False, methods=['post'], url_path='generate')
    def generate_salaries(self, request):
        month_str = request.data.get('month') # Format YYYY-MM
        if not month_str:
            return response.Response(
                {"detail": "Month is required (format YYYY-MM)."},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Parse year and month
        try:
            year, month = map(int, month_str.split('-'))
        except ValueError:
            return response.Response(
                {"detail": "Invalid month format. Use YYYY-MM."},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        active_staff = StaffProfile.objects.filter(is_active=True)
        
        # Calculate working days in month (all calendar days are working)
        import calendar
        _, num_days = calendar.monthrange(year, month)
        working_days = num_days
            
        generated_slips = []
        
        with transaction.atomic():
            for staff in active_staff:
                # Check if there is already a PAID salary slip for this month
                existing_paid = SalarySlip.objects.filter(staff=staff, month=month_str, is_paid=True).exists()
                if existing_paid:
                    continue
                
                # Fetch attendance records for this month
                att_records = AttendanceRecord.objects.filter(
                    staff=staff,
                    date__year=year,
                    date__month=month
                )
                
                days_present = Decimal('0.0')
                absent_days = 0
                
                for a in att_records:
                    if a.status == 'PRESENT':
                        days_present += Decimal('1.0')
                    elif a.status in ['HALF', 'HALFDAY']:
                        days_present += Decimal('0.5')
                    elif a.status == 'LEAVE' and a.leave_type == 'PAID':
                        days_present += Decimal('1.0')
                        
                # Base salary prorated
                prorated = (staff.base_salary / working_days) * days_present
                gross = round(prorated, 2)
                
                # Find active advance
                active_advance = AdvanceLoan.objects.filter(
                    staff=staff,
                    is_deducted=False
                ).first()
                
                advance_deduction = Decimal('0.00')
                if active_advance:
                    # Deduction is the minimum of monthly deduction, remaining balance, and gross salary
                    advance_deduction = min(
                        active_advance.monthly_deduction,
                        active_advance.remaining_balance,
                        gross
                    )
                
                other_deduction = Decimal('0.00')
                net = gross - advance_deduction - other_deduction
                
                # Create or update unpaid slip
                slip, _ = SalarySlip.objects.update_or_create(
                    staff=staff,
                    month=month_str,
                    defaults={
                        'working_days': working_days,
                        'present_days': days_present,
                        'gross': gross,
                        'advance_deduction': advance_deduction,
                        'other_deduction': other_deduction,
                        'net': net,
                        'is_paid': False
                    }
                )
                generated_slips.append(slip)
                
        serializer = SalarySlipSerializer(generated_slips, many=True)
        return response.Response(serializer.data, status=status.HTTP_200_OK)

    @decorators.action(detail=True, methods=['post'], url_path='disburse')
    def disburse(self, request, pk=None):
        salary_slip = self.get_object()
        if salary_slip.is_paid:
            return response.Response(
                {"detail": "Salary is already disbursed/paid."},
                status=status.HTTP_400_BAD_REQUEST
            )
            
        payment_mode = request.data.get('payment_mode', 'CASH')
        notes = request.data.get('notes', '')
        manual_override_net = request.data.get('net')
        
        with transaction.atomic():
            if manual_override_net is not None:
                salary_slip.net = manual_override_net
                
            salary_slip.payment_mode = payment_mode
            salary_slip.notes = notes
            salary_slip.payment_date = timezone.now()
            salary_slip.is_paid = True
            salary_slip.save()
            
            # Repay advance balance if deduction was applied
            if salary_slip.advance_deduction > 0:
                active_advance = AdvanceLoan.objects.filter(
                    staff=salary_slip.staff,
                    is_deducted=False
                ).first()
                if active_advance:
                    active_advance.total_repaid += salary_slip.advance_deduction
                    active_advance.save() # save() auto-updates remaining_balance and is_deducted
            
            # Log as Expense in finance
            from finance.models import Expense, ExpenseCategory
            category, _ = ExpenseCategory.objects.get_or_create(
                name='Salaries',
                defaults={'is_fixed': False}
            )
            
            Expense.objects.create(
                date=salary_slip.payment_date.date(),
                category=category,
                paid_to=salary_slip.staff.name,
                description=f"Disbursed Salary for {salary_slip.month}. {notes}",
                amount=salary_slip.net,
                created_by=self.request.user
            )
            
        serializer = self.get_serializer(salary_slip)
        return response.Response(serializer.data, status=status.HTTP_200_OK)
