from datetime import datetime
from decimal import Decimal
from django.db import transaction
from django.db.models import Sum
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import viewsets, status, response, decorators, views
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.permissions import IsAuthenticated
from users.permissions import IsOwner, IsManager, IsStaff
from parties.models import VendorPayment, CustomerSale, CustomerPayment
from staff.models import SalarySlip
from notes.models import NoticeNote
from notes.serializers import NoticeNoteSerializer
from .models import (
    DailyBilling, DailyBillingAuditLog, Purchase, ExpenseCategory, Expense,
    CashLedger, BalanceAdjustment, AuditLog, NotificationReceipt, DevicePushToken,
)
from .billing_services import compute_billing_day_summary
from .audit_services import record_audit_log
from .notification_services import build_field_diff
from .report_services import (
    compute_daily_report,
    compute_weekly_report,
    compute_monthly_report,
    build_report_csv,
)
from .serializers import (
    DailyBillingSerializer, DailyBillingAuditLogSerializer, PurchaseSerializer,
    ExpenseCategorySerializer, ExpenseSerializer, CashLedgerSerializer, BalanceAdjustmentSerializer,
    AuditLogSerializer, NotificationReceiptSerializer,
)

BILLING_AUDIT_FIELDS = [
    'opening_balance',
    'total_bills',
    'grand_total',
    'gpay_amount',
    'credit_amount',
    'cash_amount',
    'due_collection',
    'expenses_total',
    'after_12am_cash_sale',
    'note',
]


BILLING_FIELD_LABELS = {
    'opening_balance': 'Opening Balance',
    'total_bills': 'No. of Bills',
    'grand_total': 'Total Sale',
    'gpay_amount': 'GPay Amount',
    'credit_amount': 'Credit Amount',
    'cash_amount': 'Cash Amount',
    'due_collection': 'Due Collection',
    'expenses_total': 'Expenses Total',
    'after_12am_cash_sale': 'After 12 AM Cash',
    'note': 'Note',
}


def _snapshot_billing(obj):
    snap = {}
    for field in BILLING_AUDIT_FIELDS:
        val = getattr(obj, field, '')
        snap[field] = str(val) if val is not None else ''
    return snap


def _labeled_billing(snap, billing_date):
    out = {'Date': str(billing_date)}
    for k, v in snap.items():
        if v != '':
            out[BILLING_FIELD_LABELS.get(k, k)] = v
    return out


class DailyBillingViewSet(viewsets.ModelViewSet):
    queryset = DailyBilling.objects.all().order_by('-date')
    serializer_class = DailyBillingSerializer

    def get_permissions(self):
        if self.action == 'destroy':
            return [IsOwner()]
        return [IsStaff()]

    def create(self, request, *args, **kwargs):
        raw_date = request.data.get('date')
        if raw_date and request.user.role != 'OWNER':
            try:
                parsed = datetime.strptime(str(raw_date), '%Y-%m-%d').date()
                if parsed != timezone.localdate():
                    self.permission_denied(
                        request,
                        message="Only owners can create billing entries for past or future dates.",
                    )
            except ValueError:
                pass
        return super().create(request, *args, **kwargs)

    @transaction.atomic
    def perform_create(self, serializer):
        billing_date = serializer.validated_data.get('date')
        if billing_date != timezone.localdate() and self.request.user.role != 'OWNER':
            self.permission_denied(
                self.request,
                message="Only owners can create billing entries for past dates.",
            )
        instance = serializer.save(created_by=self.request.user)
        snap = _snapshot_billing(instance)
        DailyBillingAuditLog.objects.create(
            billing_date=instance.date,
            action='CREATED',
            changed_by=self.request.user,
            changes={k: {'old': None, 'new': v} for k, v in snap.items()},
        )
        record_audit_log(
            self.request.user,
            f"Created billing entry for {instance.date} (Total: ₹{instance.grand_total})",
            'DailyBilling',
            instance.date.isoformat(),
            details={'fields': _labeled_billing(snap, instance.date)},
        )

    @transaction.atomic
    def perform_update(self, serializer):
        old_snap = _snapshot_billing(serializer.instance)
        instance = serializer.save()
        new_snap = _snapshot_billing(instance)
        diff = {
            k: {'old': old_snap[k], 'new': new_snap[k]}
            for k in BILLING_AUDIT_FIELDS
            if old_snap[k] != new_snap[k]
        }
        if diff:
            DailyBillingAuditLog.objects.create(
                billing_date=instance.date,
                action='UPDATED',
                changed_by=self.request.user,
                changes=diff,
            )
            labeled_diff = {
                BILLING_FIELD_LABELS.get(k, k): v
                for k, v in diff.items()
            }
            record_audit_log(
                self.request.user,
                f"Updated billing entry for {instance.date} (Total: ₹{instance.grand_total})",
                'DailyBilling',
                instance.date.isoformat(),
                details={'changes': labeled_diff, 'fields': _labeled_billing(new_snap, instance.date)},
            )

    @transaction.atomic
    def perform_destroy(self, instance):
        old_snap = _snapshot_billing(instance)
        billing_date = instance.date
        instance.delete()
        DailyBillingAuditLog.objects.create(
            billing_date=billing_date,
            action='DELETED',
            changed_by=self.request.user,
            changes={k: {'old': v, 'new': None} for k, v in old_snap.items()},
        )
        record_audit_log(
            self.request.user,
            f"Deleted billing entry for {billing_date}",
            'DailyBilling',
            billing_date.isoformat(),
            details={'fields': _labeled_billing(old_snap, billing_date)},
        )

    def check_object_permissions(self, request, obj):
        super().check_object_permissions(request, obj)
        if self.action in ['update', 'partial_update', 'destroy']:
            # If historical date (before today), only Owner can edit/delete
            if obj.date < timezone.localdate():
                if request.user.role != 'OWNER':
                    self.permission_denied(
                        request,
                        message="Only owners can modify historical billing entries."
                    )

    @decorators.action(detail=False, methods=['get'], url_path='day-summary')
    def day_summary(self, request):
        date_str = request.query_params.get('date')
        if date_str:
            try:
                target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            except ValueError:
                return response.Response(
                    {"detail": "Invalid date format. Use YYYY-MM-DD."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        else:
            target_date = timezone.localdate()

        summary = compute_billing_day_summary(target_date)
        return response.Response(
            {
                'date': target_date.isoformat(),
                'credit_amount': f"{summary['credit_amount']:.2f}",
                'due_collection': f"{summary['due_collection']:.2f}",
                'due_collection_cash': f"{summary['due_collection_cash']:.2f}",
                'due_collection_digital': f"{summary['due_collection_digital']:.2f}",
                'expenses_total': f"{summary['expenses_total']:.2f}",
                'expense_breakdown': summary['expense_breakdown'],
            },
            status=status.HTTP_200_OK,
        )

    @decorators.action(detail=False, methods=['get'], url_path='audit-logs')
    def audit_logs(self, request):
        qs = DailyBillingAuditLog.objects.select_related('changed_by').all()
        date_str = request.query_params.get('date')
        if date_str:
            qs = qs.filter(billing_date=date_str)
        serializer = DailyBillingAuditLogSerializer(qs[:200], many=True)
        return response.Response(serializer.data, status=status.HTTP_200_OK)


class PurchaseViewSet(viewsets.ModelViewSet):
    queryset = Purchase.objects.select_related('vendor', 'created_by').all().order_by('-date', '-created_at')
    serializer_class = PurchaseSerializer

    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'create']:
            return [IsManager()]
        # Only Owner can update/delete
        return [IsOwner()]

    def get_queryset(self):
        qs = super().get_queryset()
        vendor_id = self.request.query_params.get('vendor')
        if vendor_id:
            qs = qs.filter(vendor_id=vendor_id)
        return qs

    @transaction.atomic
    def perform_create(self, serializer):
        initial_paid = serializer.validated_data.pop('initial_paid_amount', None)
        add_to_expense = serializer.validated_data.pop('add_to_expense', None)
        vendor = serializer.validated_data.get('vendor')
        amount = Decimal(str(serializer.validated_data['amount']))
        payment_mode = serializer.validated_data.get('payment_mode', 'GPAY')
        supplier_name = serializer.validated_data.get('supplier_name', '')

        if vendor:
            if not supplier_name:
                supplier_name = vendor.name

            if initial_paid is not None:
                paid_now = Decimal(str(initial_paid))
            elif payment_mode == 'CREDIT':
                paid_now = Decimal('0.00')
            else:
                paid_now = amount

            stored_mode = 'CREDIT' if paid_now == Decimal('0.00') else payment_mode
            should_add_expense = bool(add_to_expense) if paid_now > Decimal('0.00') else False
            purchase = serializer.save(
                created_by=self.request.user,
                supplier_name=supplier_name,
                amount_paid=paid_now,
                payment_mode=stored_mode,
                add_to_expense=should_add_expense,
            )
            if paid_now > Decimal('0.00'):
                VendorPayment.objects.create(
                    vendor=vendor,
                    purchase=purchase,
                    date=purchase.date,
                    amount=paid_now,
                    payment_mode=stored_mode,
                    add_to_expense=should_add_expense,
                    notes=purchase.note or f"Upfront payment for {purchase.description}",
                    created_by=self.request.user,
                )
        else:
            paid_now = Decimal('0.00') if payment_mode == 'CREDIT' else amount
            should_add_expense = bool(add_to_expense) if payment_mode != 'CREDIT' else False
            purchase = serializer.save(
                created_by=self.request.user,
                amount_paid=paid_now,
                add_to_expense=should_add_expense,
            )
        source_label = purchase.vendor.name if purchase.vendor_id else (purchase.supplier_name or purchase.purchased_from or 'Purchase')
        record_audit_log(
            self.request.user,
            f"Logged {purchase.type} purchase from {source_label} (₹{purchase.amount})",
            'Purchase',
            purchase.id,
            details={
                'fields': {
                    'Date': str(purchase.date),
                    'Type': purchase.type,
                    'Supplier / Vendor': source_label,
                    'Description': purchase.description,
                    'Total Amount': f"₹{purchase.amount}",
                    'Paid Now': f"₹{purchase.amount_paid}",
                    'Payment Mode': purchase.payment_mode,
                    'Added to Expense': 'Yes' if purchase.add_to_expense else 'No',
                }
            },
        )

    def perform_update(self, serializer):
        old_obj = serializer.instance
        before = {
            'Date': str(old_obj.date),
            'Description': old_obj.description,
            'Total Amount': f"₹{old_obj.amount}",
            'Payment Mode': old_obj.payment_mode,
            'Added to Expense': 'Yes' if old_obj.add_to_expense else 'No',
        }
        purchase = serializer.save()
        after = {
            'Date': str(purchase.date),
            'Description': purchase.description,
            'Total Amount': f"₹{purchase.amount}",
            'Payment Mode': purchase.payment_mode,
            'Added to Expense': 'Yes' if purchase.add_to_expense else 'No',
        }
        source_label = purchase.vendor.name if purchase.vendor_id else (purchase.supplier_name or purchase.purchased_from or 'Purchase')
        record_audit_log(
            self.request.user,
            f"Updated purchase from {source_label}: {purchase.description} (₹{purchase.amount})",
            'Purchase',
            purchase.id,
            details=build_field_diff(before, after),
        )

    def perform_destroy(self, instance):
        pid = instance.id
        desc = instance.description
        amt = instance.amount
        snap = {
            'Date': str(instance.date),
            'Type': instance.type,
            'Description': desc,
            'Total Amount': f"₹{amt}",
            'Paid Amount': f"₹{instance.amount_paid}",
            'Payment Mode': instance.payment_mode,
        }
        instance.delete()
        record_audit_log(
            self.request.user,
            f"Deleted purchase entry: {desc} (₹{amt})",
            'Purchase',
            pid,
            details={'fields': snap},
        )


class ExpenseCategoryViewSet(viewsets.ModelViewSet):
    queryset = ExpenseCategory.objects.all().order_by('name')
    serializer_class = ExpenseCategorySerializer

    def get_permissions(self):
        # Categories can be listed by anyone, but created/deleted only by Owner
        if self.action in ['list', 'retrieve']:
            return [IsStaff()]
        return [IsOwner()]

    def perform_create(self, serializer):
        cat = serializer.save()
        record_audit_log(self.request.user, f"Added expense category: {cat.name}", 'ExpenseCategory', cat.id)

    def perform_update(self, serializer):
        cat = serializer.save()
        record_audit_log(self.request.user, f"Updated expense category: {cat.name}", 'ExpenseCategory', cat.id)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.is_system:
            return response.Response(
                {"detail": f"'{instance.name}' is a system-locked category and cannot be deleted."},
                status=status.HTTP_400_BAD_REQUEST
            )
        cid, cname = instance.id, instance.name
        res = super().destroy(request, *args, **kwargs)
        record_audit_log(request.user, f"Deleted expense category: {cname}", 'ExpenseCategory', cid)
        return res


class ExpenseViewSet(viewsets.ModelViewSet):
    queryset = Expense.objects.select_related('category', 'created_by').all().order_by('-date')
    serializer_class = ExpenseSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'create']:
            return [IsManager()]
        # Only Owner can update/delete
        return [IsOwner()]

    def perform_create(self, serializer):
        exp = serializer.save(created_by=self.request.user)
        record_audit_log(
            self.request.user,
            f"Added expense in {exp.category.name} for {exp.paid_to} (₹{exp.amount})",
            'Expense',
            exp.id,
            details={
                'fields': {
                    'Date': str(exp.date),
                    'Category': exp.category.name,
                    'Paid To': exp.paid_to,
                    'Amount': f"₹{exp.amount}",
                    'Description': exp.description or '—',
                }
            },
        )

    def perform_update(self, serializer):
        old_obj = serializer.instance
        before = {
            'Date': str(old_obj.date),
            'Category': old_obj.category.name,
            'Paid To': old_obj.paid_to,
            'Amount': f"₹{old_obj.amount}",
            'Description': old_obj.description or '—',
        }
        exp = serializer.save()
        after = {
            'Date': str(exp.date),
            'Category': exp.category.name,
            'Paid To': exp.paid_to,
            'Amount': f"₹{exp.amount}",
            'Description': exp.description or '—',
        }
        record_audit_log(
            self.request.user,
            f"Updated expense in {exp.category.name} for {exp.paid_to} (₹{exp.amount})",
            'Expense',
            exp.id,
            details=build_field_diff(before, after),
        )

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.vendor_payment_id:
            return response.Response(
                {"detail": "This expense is linked to a Vendor Payment. Delete the payment from the Vendor's ledger instead."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if instance.purchase_id:
            return response.Response(
                {"detail": "This expense is linked to a Purchase. Delete the purchase from the Purchases page instead."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        eid, cat_name, amt = instance.id, instance.category.name, instance.amount
        snap = {
            'Date': str(instance.date),
            'Category': cat_name,
            'Paid To': instance.paid_to,
            'Amount': f"₹{amt}",
            'Description': instance.description or '—',
        }
        res = super().destroy(request, *args, **kwargs)
        record_audit_log(
            request.user,
            f"Deleted expense in {cat_name} (₹{amt})",
            'Expense',
            eid,
            details={'fields': snap},
        )
        return res


class CashLedgerViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = CashLedger.objects.all().order_by('-date')
    serializer_class = CashLedgerSerializer
    permission_classes = [IsOwner]


class BalanceAdjustmentViewSet(viewsets.ModelViewSet):
    queryset = BalanceAdjustment.objects.all().order_by('-date')
    serializer_class = BalanceAdjustmentSerializer

    def get_permissions(self):
        return [IsOwner()]

    def perform_create(self, serializer):
        adj = serializer.save(created_by=self.request.user)
        record_audit_log(
            self.request.user,
            f"Recorded cash adjustment on {adj.date}: ₹{adj.amount} ({adj.reason})",
            'BalanceAdjustment',
            adj.id,
        )

    def perform_update(self, serializer):
        adj = serializer.save()
        record_audit_log(
            self.request.user,
            f"Updated cash adjustment on {adj.date}: ₹{adj.amount} ({adj.reason})",
            'BalanceAdjustment',
            adj.id,
        )

    def perform_destroy(self, instance):
        aid, dt, amt, reason = instance.id, instance.date, instance.amount, instance.reason
        instance.delete()
        record_audit_log(
            self.request.user,
            f"Deleted cash adjustment on {dt}: ₹{amt} ({reason})",
            'BalanceAdjustment',
            aid,
        )


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Owner-only notifications endpoint with independent per-owner read/seen tracking.
    Non-owner roles receive 403 Forbidden.
    """
    serializer_class = NotificationReceiptSerializer
    permission_classes = [IsOwner]

    def get_queryset(self):
        return (
            NotificationReceipt.objects
            .select_related('notification', 'notification__actor')
            .filter(recipient=self.request.user)
            .order_by('-notification__created_at')
        )

    def list(self, request, *args, **kwargs):
        base_qs = self.get_queryset()
        unread_count = base_qs.filter(is_read=False).count()

        qs = base_qs
        if request.query_params.get('unread_only') in ('1', 'true', 'True'):
            qs = qs.filter(is_read=False)
        module_filter = request.query_params.get('module')
        if module_filter:
            qs = qs.filter(notification__module=module_filter)

        try:
            limit = int(request.query_params.get('limit', 100))
        except ValueError:
            limit = 100
        limit = max(1, min(limit, 300))

        serializer = self.get_serializer(qs[:limit], many=True)
        return response.Response(
            {
                'unread_count': unread_count,
                'results': serializer.data,
            },
            status=status.HTTP_200_OK,
        )

    @decorators.action(detail=False, methods=['get'], url_path='unread-count')
    def unread_count(self, request):
        unread_qs = self.get_queryset().filter(is_read=False)
        count = unread_qs.count()
        latest_receipt = unread_qs.first()
        latest_data = self.get_serializer(latest_receipt).data if latest_receipt else None
        return response.Response(
            {'unread_count': count, 'latest': latest_data},
            status=status.HTTP_200_OK,
        )

    @decorators.action(detail=True, methods=['post'], url_path='mark-read')
    def mark_read(self, request, pk=None):
        receipt = self.get_object()
        if not receipt.is_read:
            receipt.is_read = True
            receipt.read_at = timezone.now()
            receipt.save(update_fields=['is_read', 'read_at'])
        remaining = self.get_queryset().filter(is_read=False).count()
        return response.Response(
            {
                'id': str(receipt.id),
                'is_read': receipt.is_read,
                'read_at': receipt.read_at,
                'unread_count': remaining,
            },
            status=status.HTTP_200_OK,
        )

    @decorators.action(detail=False, methods=['post'], url_path='mark-all-read')
    def mark_all_read(self, request):
        now = timezone.now()
        updated = self.get_queryset().filter(is_read=False).update(is_read=True, read_at=now)
        return response.Response(
            {'marked_count': updated, 'unread_count': 0},
            status=status.HTTP_200_OK,
        )

    @decorators.action(detail=False, methods=['post'], url_path='register-device')
    def register_device(self, request):
        token = (request.data.get('token') or '').strip()
        platform = (request.data.get('platform') or 'android').lower()
        if platform not in ('android', 'ios', 'web'):
            platform = 'android'
        if not token:
            return response.Response(
                {'detail': 'Push token is required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        DevicePushToken.objects.update_or_create(
            token=token,
            defaults={
                'user': request.user,
                'platform': platform,
                'is_active': True,
            },
        )
        return response.Response({'registered': True}, status=status.HTTP_200_OK)

    @decorators.action(detail=False, methods=['post'], url_path='unregister-device')
    def unregister_device(self, request):
        token = (request.data.get('token') or '').strip()
        if token:
            DevicePushToken.objects.filter(token=token, user=request.user).update(is_active=False)
        return response.Response({'unregistered': True}, status=status.HTTP_200_OK)


class DashboardSummaryView(views.APIView):
    """
    Server-side PostgreSQL-aggregated dashboard summary endpoint.
    Returns role-scoped live metrics for OWNER, MANAGER, and STAFF.
    """
    permission_classes = [IsStaff]

    def get(self, request):
        date_str = request.query_params.get('date')
        if date_str:
            try:
                target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            except ValueError:
                return response.Response(
                    {"detail": "Invalid date format. Use YYYY-MM-DD."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        else:
            target_date = timezone.localdate()

        role = request.user.role

        # 1. Today's Billing (all operational roles)
        today_billing = DailyBilling.objects.filter(date=target_date).first()
        daily_revenue = today_billing.grand_total if today_billing else Decimal('0.00')
        bills_count = today_billing.total_bills if today_billing else 0

        # 2. Today's Expenses (all operational roles)
        today_exp_qs = Expense.objects.filter(date=target_date)
        daily_expense = today_exp_qs.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        daily_expense_count = today_exp_qs.count()

        payload = {
            'date': target_date.isoformat(),
            'daily_revenue': f"{daily_revenue:.2f}",
            'bills_count': bills_count,
            'has_today_billing': today_billing is not None,
            'daily_expense': f"{daily_expense:.2f}",
            'daily_expense_count': daily_expense_count,
        }

        if role in ('OWNER', 'MANAGER'):
            # 3. Customer Credit Due (2 separate aggregate queries — immune to JOIN inflation)
            sale_totals = dict(
                CustomerSale.objects.values('customer_id')
                .annotate(t=Sum('total_amount'))
                .values_list('customer_id', 't')
            )
            pay_totals = dict(
                CustomerPayment.objects.values('customer_id')
                .annotate(t=Sum('amount'))
                .values_list('customer_id', 't')
            )
            total_customer_credit = Decimal('0.00')
            due_customers_count = 0
            for cid, sold in sale_totals.items():
                rem = (sold or Decimal('0.00')) - (pay_totals.get(cid) or Decimal('0.00'))
                if rem > Decimal('0.00'):
                    total_customer_credit += rem
                    due_customers_count += 1

            # 4. Vendor & Ad-hoc Credit Purchase Payables (2 separate aggregate queries)
            vendor_pur_totals = dict(
                Purchase.objects.filter(vendor__isnull=False)
                .values('vendor_id')
                .annotate(t=Sum('amount'))
                .values_list('vendor_id', 't')
            )
            vendor_pay_totals = dict(
                VendorPayment.objects.values('vendor_id')
                .annotate(t=Sum('amount'))
                .values_list('vendor_id', 't')
            )
            vendor_payable_total = Decimal('0.00')
            due_vendors_count = 0
            for vid, purchased in vendor_pur_totals.items():
                rem = (purchased or Decimal('0.00')) - (vendor_pay_totals.get(vid) or Decimal('0.00'))
                if rem > Decimal('0.00'):
                    vendor_payable_total += rem
                    due_vendors_count += 1

            adhoc_credit_qs = Purchase.objects.filter(vendor__isnull=True, payment_mode='CREDIT')
            adhoc_credit_total = Decimal('0.00')
            pending_adhoc_count = 0
            for p in adhoc_credit_qs:
                rem = p.remaining_amount
                if rem > Decimal('0.00'):
                    adhoc_credit_total += rem
                    pending_adhoc_count += 1

            vendor_and_purchase_payable = vendor_payable_total + adhoc_credit_total
            pending_vendor_count = due_vendors_count + pending_adhoc_count

            # 5. Pending Staff Salaries (Owner only)
            pending_salaries_total = Decimal('0.00')
            if role == 'OWNER':
                for slip in SalarySlip.objects.filter(is_paid=False):
                    rem = slip.remaining_amount
                    if rem > Decimal('0.00'):
                        pending_salaries_total += rem

            total_amount_to_pay = vendor_and_purchase_payable + pending_salaries_total

            # 6. Pinned Notes & Total Notes
            pinned_qs = NoticeNote.objects.filter(is_pinned=True).order_by('-date', '-created_at')
            pinned_notes = NoticeNoteSerializer(pinned_qs, many=True).data
            total_notes_count = NoticeNote.objects.count()

            payload.update({
                'total_customer_credit': f"{total_customer_credit:.2f}",
                'due_customers_count': due_customers_count,
                'vendor_and_purchase_payable': f"{vendor_and_purchase_payable:.2f}",
                'pending_vendor_count': pending_vendor_count,
                'pending_salaries_total': f"{pending_salaries_total:.2f}",
                'total_amount_to_pay': f"{total_amount_to_pay:.2f}",
                'pinned_notes': pinned_notes,
                'total_notes_count': total_notes_count,
            })

        if role == 'OWNER':
            # 7. 7-Day Financial Performance Chart (most recent 7 ledger entries chronologically)
            recent_ledgers = list(
                CashLedger.objects.filter(date__lte=target_date).order_by('-date')[:7]
            )
            recent_ledgers.reverse()
            chart_data = [
                {
                    'date': item.date.isoformat(),
                    'name': item.date.strftime('%m/%d'),
                    'Revenue': float(
                        (item.billing_total or Decimal('0.00'))
                        + (item.customer_receipts_total or Decimal('0.00'))
                    ),
                    'Expenses': float(
                        (item.expense_total or Decimal('0.00'))
                        + (item.purchase_total or Decimal('0.00'))
                        + (item.salary_total or Decimal('0.00'))
                    ),
                }
                for item in recent_ledgers
            ]
            payload['chart_data'] = chart_data

        return response.Response(payload, status=status.HTTP_200_OK)


class AuditLogListView(views.APIView):
    """
    Persistent PostgreSQL activity audit trail for Owner inspection.
    """
    permission_classes = [IsOwner]

    def get(self, request):
        qs = AuditLog.objects.select_related('user').all()
        model_filter = request.query_params.get('model')
        if model_filter:
            qs = qs.filter(model_name=model_filter)
        try:
            limit = int(request.query_params.get('limit', 200))
        except ValueError:
            limit = 200
        limit = max(1, min(limit, 500))
        serializer = AuditLogSerializer(qs[:limit], many=True)
        return response.Response(serializer.data, status=status.HTTP_200_OK)


def _resolve_report_params(request):
    mode = (request.query_params.get('mode') or 'daily').lower()
    if mode not in ('daily', 'weekly', 'monthly'):
        return None, None, None, "Invalid mode. Use 'daily', 'weekly', or 'monthly'."

    today = timezone.localdate()
    date_str = request.query_params.get('date')
    if date_str:
        try:
            target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        except ValueError:
            return None, None, None, "Invalid date format. Use YYYY-MM-DD."
    else:
        target_date = today

    month_str = request.query_params.get('month') or f"{today.year:04d}-{today.month:02d}"
    try:
        year_part, month_part = month_str.split('-')
        year = int(year_part)
        month = int(month_part)
        if not (1 <= month <= 12):
            raise ValueError
    except ValueError:
        return None, None, None, "Invalid month format. Use YYYY-MM."

    return mode, target_date, (year, month), None


class ReportsSummaryView(views.APIView):
    """
    Server-side PostgreSQL-aggregated financial reports (daily, weekly, monthly).
    """
    permission_classes = [IsOwner]

    def get(self, request):
        mode, target_date, ym, err = _resolve_report_params(request)
        if err:
            return response.Response({"detail": err}, status=status.HTTP_400_BAD_REQUEST)

        if mode == 'daily':
            data = compute_daily_report(target_date)
        elif mode == 'weekly':
            data = compute_weekly_report(target_date)
        else:
            data = compute_monthly_report(ym[0], ym[1])

        return response.Response(data, status=status.HTTP_200_OK)


class ReportsExportView(views.APIView):
    """
    Real server-generated RFC-4180 CSV export (UTF-8 BOM for Excel compatibility).
    """
    permission_classes = [IsOwner]

    def get(self, request):
        mode, target_date, ym, err = _resolve_report_params(request)
        if err:
            return response.Response({"detail": err}, status=status.HTTP_400_BAD_REQUEST)

        if mode == 'daily':
            data = compute_daily_report(target_date)
            period_label = target_date.isoformat()
        elif mode == 'weekly':
            data = compute_weekly_report(target_date)
            period_label = f"week-ending-{target_date.isoformat()}"
        else:
            data = compute_monthly_report(ym[0], ym[1])
            period_label = f"{ym[0]:04d}-{ym[1]:02d}"

        csv_content = build_report_csv(data)
        resp = HttpResponse(csv_content, content_type='text/csv; charset=utf-8')
        resp['Content-Disposition'] = f'attachment; filename="financial-report-{mode}-{period_label}.csv"'
        return resp
