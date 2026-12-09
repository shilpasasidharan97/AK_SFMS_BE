from datetime import datetime, date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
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
    queryset = StaffProfile.objects.select_related('designation', 'user').all().order_by('name')
    serializer_class = StaffProfileSerializer
    
    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [IsStaff()]
        return [IsOwner()]

    def get_queryset(self):
        user = self.request.user
        qs = StaffProfile.objects.select_related('designation', 'user')
        if user.role == 'STAFF':
            staff_profile = getattr(user, 'staff_profile', None)
            if staff_profile:
                return qs.filter(id=staff_profile.id).order_by('name')
            return StaffProfile.objects.none()
        return qs.all().order_by('name')

    def perform_create(self, serializer):
        import uuid
        from users.models import CustomUser
        
        name = serializer.validated_data.get('name')
        phone = serializer.validated_data.get('phone', '')
        designation = serializer.validated_data.get('designation')
        
        # Determine user role from Super Admin-configured Designation.default_role
        role = designation.default_role if designation else 'STAFF'
            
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
                # Keep user role synced with Designation.default_role unless user is OWNER
                if user.role != 'OWNER' and profile.designation:
                    user.role = profile.designation.default_role
                user.save()

    def perform_destroy(self, instance):
        with transaction.atomic():
            user = instance.user
            instance.delete()
            if user:
                user.delete()


class AttendanceRecordViewSet(viewsets.ModelViewSet):
    queryset = AttendanceRecord.objects.select_related('staff', 'submitted_by', 'reviewed_by').all().order_by('-date')
    serializer_class = AttendanceRecordSerializer

    def get_permissions(self):
        if self.action in ['approve_date', 'reject_date']:
            return [IsOwner()]
        if self.request.method in permissions.SAFE_METHODS:
            return [IsStaff()]
        return [IsManager()]

    def get_queryset(self):
        user = self.request.user
        qs = AttendanceRecord.objects.select_related('staff', 'submitted_by', 'reviewed_by')
        if user.role == 'STAFF':
            staff_profile = getattr(user, 'staff_profile', None)
            if staff_profile:
                return qs.filter(staff=staff_profile).order_by('-date')
            return AttendanceRecord.objects.none()
        return qs.all().order_by('-date')

    @decorators.action(detail=False, methods=['post'], url_path='bulk-save')
    def bulk_save(self, request):
        date_str = request.data.get('dateStr')
        grid_records = request.data.get('gridRecords', [])

        if not date_str or not grid_records:
            return response.Response(
                {"detail": "Missing dateStr or gridRecords."},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            date_obj = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            return response.Response(
                {"detail": "Invalid dateStr format. Use YYYY-MM-DD."},
                status=status.HTTP_400_BAD_REQUEST
            )

        valid_statuses = {choice[0] for choice in AttendanceRecord.STATUS_CHOICES}
        staff_ids = [rec.get('staff_id') for rec in grid_records if rec.get('staff_id')]
        staff_map = {str(s.id): s for s in StaffProfile.objects.filter(id__in=staff_ids)}

        is_admin = request.user.role == 'OWNER'
        now = timezone.now()

        with transaction.atomic():
            for rec in grid_records:
                staff_id = str(rec.get('staff_id', ''))
                staff_obj = staff_map.get(staff_id)
                if not staff_obj:
                    return response.Response(
                        {"detail": f"Invalid staff_id: {staff_id}"},
                        status=status.HTTP_400_BAD_REQUEST
                    )

                status_val = rec.get('status', 'PRESENT')
                if status_val == 'HALFDAY':
                    status_val = 'HALF'
                if status_val not in valid_statuses:
                    return response.Response(
                        {"detail": f"Invalid attendance status: {status_val}"},
                        status=status.HTTP_400_BAD_REQUEST
                    )

                # No paid leave: ABSENT and LEAVE always log 0.00 hours
                if status_val in ('ABSENT', 'LEAVE'):
                    hours_dec = Decimal('0.00')
                else:
                    raw_hours = rec.get('hours_worked', None)
                    if raw_hours is None or raw_hours == '':
                        if status_val == 'PRESENT':
                            hours_dec = staff_obj.full_day_hours
                        elif status_val == 'HALF':
                            hours_dec = staff_obj.half_day_hours
                        else:
                            hours_dec = Decimal('0.00')
                    else:
                        try:
                            hours_dec = Decimal(str(raw_hours)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                        except (InvalidOperation, ValueError):
                            return response.Response(
                                {"detail": f"Invalid hours_worked value for {staff_obj.name}."},
                                status=status.HTTP_400_BAD_REQUEST
                            )

                    if hours_dec < Decimal('0.00') or hours_dec > Decimal('24.00'):
                        return response.Response(
                            {"detail": f"Hours worked for {staff_obj.name} must be between 0 and 24."},
                            status=status.HTTP_400_BAD_REQUEST
                        )

                if is_admin:
                    # Admin (OWNER) saves immediately as APPROVED without any date blocking
                    AttendanceRecord.objects.update_or_create(
                        date=date_obj,
                        staff=staff_obj,
                        defaults={
                            'status': status_val,
                            'hours_worked': hours_dec,
                            'leave_type': '',
                            'is_locked': False,
                            'approval_status': 'APPROVED',
                            'pending_status': '',
                            'pending_hours_worked': None,
                            'submitted_by': request.user,
                            'reviewed_by': request.user,
                            'reviewed_at': now,
                        }
                    )
                else:
                    # Non-admin role (e.g., MANAGER): requires Admin approval for both new entries and edits
                    existing = AttendanceRecord.objects.filter(date=date_obj, staff=staff_obj).first()
                    if existing and existing.approval_status in ('APPROVED', 'PENDING_EDIT'):
                        # Preserve currently approved status/hours until Admin approves the edit
                        if existing.status != status_val or existing.hours_worked != hours_dec:
                            existing.pending_status = status_val
                            existing.pending_hours_worked = hours_dec
                            existing.approval_status = 'PENDING_EDIT'
                            existing.submitted_by = request.user
                            existing.save(update_fields=[
                                'pending_status', 'pending_hours_worked',
                                'approval_status', 'submitted_by'
                            ])
                        elif existing.approval_status == 'PENDING_EDIT':
                            # Manager reverted proposed edit back to existing approved values
                            existing.pending_status = ''
                            existing.pending_hours_worked = None
                            existing.approval_status = 'APPROVED'
                            existing.save(update_fields=[
                                'pending_status', 'pending_hours_worked', 'approval_status'
                            ])
                    else:
                        AttendanceRecord.objects.update_or_create(
                            date=date_obj,
                            staff=staff_obj,
                            defaults={
                                'status': status_val,
                                'hours_worked': hours_dec,
                                'leave_type': '',
                                'is_locked': False,
                                'approval_status': 'PENDING',
                                'pending_status': '',
                                'pending_hours_worked': None,
                                'submitted_by': request.user,
                                'reviewed_by': None,
                                'reviewed_at': None,
                            }
                        )

        if is_admin:
            return response.Response(
                {"detail": "Attendance saved and approved.", "approval_status": "APPROVED"},
                status=status.HTTP_200_OK
            )
        return response.Response(
            {"detail": "Attendance submitted for Admin approval.", "approval_status": "PENDING"},
            status=status.HTTP_200_OK
        )

    @decorators.action(detail=False, methods=['post'], url_path='approve')
    def approve_date(self, request):
        date_str = request.data.get('dateStr')
        staff_id = request.data.get('staff_id')
        if not date_str:
            return response.Response({"detail": "dateStr is required."}, status=status.HTTP_400_BAD_REQUEST)

        qs = AttendanceRecord.objects.filter(
            date=date_str,
            approval_status__in=['PENDING', 'PENDING_EDIT']
        )
        if staff_id:
            qs = qs.filter(staff_id=staff_id)

        now = timezone.now()
        approved_count = 0
        with transaction.atomic():
            for rec in qs:
                if rec.approval_status == 'PENDING_EDIT' and rec.pending_status:
                    rec.status = rec.pending_status
                    rec.hours_worked = rec.pending_hours_worked if rec.pending_hours_worked is not None else Decimal('0.00')
                rec.pending_status = ''
                rec.pending_hours_worked = None
                rec.approval_status = 'APPROVED'
                rec.reviewed_by = request.user
                rec.reviewed_at = now
                rec.save()
                approved_count += 1

        return response.Response(
            {"detail": f"Approved {approved_count} attendance record(s) for {date_str}.", "count": approved_count},
            status=status.HTTP_200_OK
        )

    @decorators.action(detail=False, methods=['post'], url_path='reject')
    def reject_date(self, request):
        date_str = request.data.get('dateStr')
        staff_id = request.data.get('staff_id')
        if not date_str:
            return response.Response({"detail": "dateStr is required."}, status=status.HTTP_400_BAD_REQUEST)

        qs = AttendanceRecord.objects.filter(
            date=date_str,
            approval_status__in=['PENDING', 'PENDING_EDIT']
        )
        if staff_id:
            qs = qs.filter(staff_id=staff_id)

        now = timezone.now()
        rejected_count = 0
        with transaction.atomic():
            for rec in qs:
                if rec.approval_status == 'PENDING_EDIT':
                    # Discard proposed edit and keep original approved attendance
                    rec.pending_status = ''
                    rec.pending_hours_worked = None
                    rec.approval_status = 'APPROVED'
                else:
                    rec.approval_status = 'REJECTED'
                rec.reviewed_by = request.user
                rec.reviewed_at = now
                rec.save()
                rejected_count += 1

        return response.Response(
            {"detail": f"Rejected {rejected_count} pending attendance request(s) for {date_str}.", "count": rejected_count},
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
        
        # Calendar days in month for reference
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
                
                # Fetch ONLY admin-approved attendance records for this month.
                # Note: PENDING_EDIT still holds the previously approved hours_worked until admin approves the edit.
                att_records = AttendanceRecord.objects.filter(
                    staff=staff,
                    date__year=year,
                    date__month=month,
                    approval_status__in=['APPROVED', 'PENDING_EDIT']
                )
                
                total_hours = Decimal('0.00')
                for a in att_records:
                    if a.status not in ('ABSENT', 'LEAVE'):
                        total_hours += Decimal(str(a.hours_worked or 0))
                total_hours = total_hours.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

                # Equivalent full days for reference display
                full_day_hrs = staff.full_day_hours if staff.full_day_hours > 0 else Decimal('12.00')
                days_present = (total_hours / full_day_hrs).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)

                # Flat hourly salary calculation: hourly_rate * total_hours (no paid leave, no overtime multiplier)
                gross = (staff.hourly_rate * total_hours).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                
                # Find active advance
                active_advance = AdvanceLoan.objects.filter(
                    staff=staff,
                    is_deducted=False
                ).order_by('date').first()
                
                advance_deduction = Decimal('0.00')
                if active_advance:
                    advance_deduction = min(
                        active_advance.monthly_deduction,
                        active_advance.remaining_balance,
                        gross
                    )
                
                # Preserve existing other_deduction if regenerating an unpaid slip
                existing_unpaid = SalarySlip.objects.filter(staff=staff, month=month_str, is_paid=False).first()
                other_deduction = existing_unpaid.other_deduction if existing_unpaid else Decimal('0.00')
                net = max(Decimal('0.00'), gross - advance_deduction - other_deduction)
                
                # Create or update unpaid slip
                slip, _ = SalarySlip.objects.update_or_create(
                    staff=staff,
                    month=month_str,
                    defaults={
                        'working_days': working_days,
                        'present_days': days_present,
                        'hourly_rate_snapshot': staff.hourly_rate,
                        'total_hours': total_hours,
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
            if manual_override_net is not None and manual_override_net != '':
                try:
                    salary_slip.net = Decimal(str(manual_override_net)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                except (InvalidOperation, ValueError):
                    return response.Response(
                        {"detail": "Invalid net payout amount."},
                        status=status.HTTP_400_BAD_REQUEST
                    )
                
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
                ).order_by('date').first()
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
