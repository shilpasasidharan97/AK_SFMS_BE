from datetime import date, datetime
from decimal import Decimal
from django.db import transaction
from rest_framework import viewsets, status, response, decorators
from rest_framework.permissions import IsAuthenticated
from users.permissions import IsOwner, IsManager, IsStaff
from parties.models import VendorPayment
from .models import DailyBilling, DailyBillingAuditLog, Purchase, ExpenseCategory, Expense, CashLedger, BalanceAdjustment
from .billing_services import compute_billing_day_summary
from .serializers import (
    DailyBillingSerializer, DailyBillingAuditLogSerializer, PurchaseSerializer,
    ExpenseCategorySerializer, ExpenseSerializer, CashLedgerSerializer, BalanceAdjustmentSerializer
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


def _snapshot_billing(obj):
    snap = {}
    for field in BILLING_AUDIT_FIELDS:
        val = getattr(obj, field, '')
        snap[field] = str(val) if val is not None else ''
    return snap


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
                if parsed != date.today():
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
        if billing_date != date.today() and self.request.user.role != 'OWNER':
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

    def check_object_permissions(self, request, obj):
        super().check_object_permissions(request, obj)
        if self.action in ['update', 'partial_update', 'destroy']:
            # If historical date (before today), only Owner can edit/delete
            if obj.date < date.today():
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
            target_date = date.today()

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
            serializer.save(
                created_by=self.request.user,
                amount_paid=paid_now,
                add_to_expense=should_add_expense,
            )


class ExpenseCategoryViewSet(viewsets.ModelViewSet):
    queryset = ExpenseCategory.objects.all().order_by('name')
    serializer_class = ExpenseCategorySerializer

    def get_permissions(self):
        # Categories can be listed by anyone, but created/deleted only by Owner
        if self.action in ['list', 'retrieve']:
            return [IsStaff()]
        return [IsOwner()]

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.is_system:
            return response.Response(
                {"detail": f"'{instance.name}' is a system-locked category and cannot be deleted."},
                status=status.HTTP_400_BAD_REQUEST
            )
        return super().destroy(request, *args, **kwargs)


class ExpenseViewSet(viewsets.ModelViewSet):
    queryset = Expense.objects.all().order_by('-date')
    serializer_class = ExpenseSerializer

    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'create']:
            return [IsManager()]
        # Only Owner can update/delete
        return [IsOwner()]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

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
        return super().destroy(request, *args, **kwargs)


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
        serializer.save(created_by=self.request.user)
