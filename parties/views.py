from decimal import Decimal
from django.db import transaction
from django.db.models import Sum
from django.db.models.deletion import ProtectedError
from rest_framework import viewsets, status, response
from users.permissions import IsOwner, IsManager
from finance.ledger_services import cascade_ledger_from
from .models import Vendor, VendorPayment
from .serializers import VendorSerializer, VendorPaymentSerializer


class VendorViewSet(viewsets.ModelViewSet):
    queryset = Vendor.objects.select_related('vendor_type').all().order_by('name')
    serializer_class = VendorSerializer

    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'create']:
            return [IsManager()]
        return [IsOwner()]

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        try:
            self.perform_destroy(instance)
        except ProtectedError:
            return response.Response(
                {"detail": "Cannot delete vendor with existing purchases or payments. Deactivate the vendor instead."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return response.Response(status=status.HTTP_204_NO_CONTENT)


class VendorPaymentViewSet(viewsets.ModelViewSet):
    queryset = VendorPayment.objects.select_related('vendor', 'purchase', 'created_by').all().order_by('-date', '-created_at')
    serializer_class = VendorPaymentSerializer

    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'create']:
            return [IsManager()]
        return [IsOwner()]

    def get_queryset(self):
        qs = super().get_queryset()
        vendor_id = self.request.query_params.get('vendor')
        if vendor_id:
            qs = qs.filter(vendor_id=vendor_id)
        return qs

    @transaction.atomic
    def perform_create(self, serializer):
        payment = serializer.save(created_by=self.request.user)
        if payment.purchase_id:
            total_paid = (
                VendorPayment.objects.filter(purchase_id=payment.purchase_id)
                .aggregate(total=Sum('amount'))['total']
                or Decimal('0.00')
            )
            payment.purchase.amount_paid = total_paid
            payment.purchase.save(update_fields=['amount_paid', 'updated_at'])

    @transaction.atomic
    def perform_update(self, serializer):
        old_date = serializer.instance.date
        old_purchase_id = serializer.instance.purchase_id
        payment = serializer.save()

        affected_purchase_ids = {pid for pid in [old_purchase_id, payment.purchase_id] if pid}
        from finance.models import Purchase
        for pid in affected_purchase_ids:
            total_paid = (
                VendorPayment.objects.filter(purchase_id=pid)
                .aggregate(total=Sum('amount'))['total']
                or Decimal('0.00')
            )
            Purchase.objects.filter(pk=pid).update(amount_paid=total_paid)

        if old_date != payment.date:
            cascade_ledger_from(min(old_date, payment.date))
