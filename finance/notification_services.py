import json
import sys
import threading
import urllib.request
from users.models import CustomUser
from .models import Notification, NotificationReceipt, DevicePushToken

MODULE_LABELS = {
    'DailyBilling': 'Daily Billing',
    'Purchase': 'Purchase',
    'Expense': 'Expense',
    'ExpenseCategory': 'Expense Category',
    'BalanceAdjustment': 'Cash Adjustment',
    'Vendor': 'Vendor',
    'VendorPayment': 'Vendor Payment',
    'Customer': 'Customer',
    'CustomerSale': 'Customer Sale',
    'CustomerPayment': 'Customer Payment',
    'StaffProfile': 'Staff Profile',
    'AttendanceRecord': 'Attendance',
    'AdvanceLoan': 'Salary Advance',
    'SalarySlip': 'Salary Payroll',
    'NoticeNote': 'Notice Note',
    'User': 'User Account',
}

IGNORED_NOTIFICATION_ACTIONS = {
    'Signed in successfully',
}

EXPO_PUSH_ENDPOINT = 'https://exp.host/--/api/v2/push/send'


def _clean_val(val):
    if val is None or val == '':
        return '—'
    return str(val)


def build_field_diff(before_map, after_map):
    """
    Compare two labeled snapshots and return structured changes + current fields
    for in-place notification expansion.
    """
    changes = {}
    all_keys = list(dict.fromkeys(list(before_map.keys()) + list(after_map.keys())))
    for k in all_keys:
        old_v = _clean_val(before_map.get(k))
        new_v = _clean_val(after_map.get(k))
        if old_v != new_v:
            changes[k] = {'old': old_v, 'new': new_v}
    return {
        'changes': changes,
        'fields': {k: _clean_val(v) for k, v in after_map.items()},
    }


def _infer_action_type_and_title(action_text, model_name):
    text = (action_text or '').strip()
    lower = text.lower()
    module_label = MODULE_LABELS.get(model_name, model_name or 'Shop Activity')

    if any(lower.startswith(p) for p in ('deleted ', 'removed ')):
        return 'DELETED', f'{module_label} Deleted'
    if any(lower.startswith(p) for p in ('approved ',)):
        return 'APPROVED', f'{module_label} Approved'
    if any(lower.startswith(p) for p in ('rejected ',)):
        return 'REJECTED', f'{module_label} Rejected'
    if any(lower.startswith(p) for p in ('updated ', 'edited ', 'activated ', 'deactivated ', 'changed ')):
        return 'UPDATED', f'{module_label} Updated'
    if any(lower.startswith(p) for p in ('recorded salary payment', 'recorded payment', 'issued salary advance')):
        return 'PAID', f'{module_label} Recorded'
    if any(lower.startswith(p) for p in ('created ', 'added ', 'logged ', 'recorded ', 'computed ', 'submitted ', 'saved ')):
        return 'CREATED', f'{module_label} Added'

    return 'OTHER', f'{module_label} Activity'


def _send_expo_push_worker(messages):
    if not messages:
        return
    try:
        req = urllib.request.Request(
            EXPO_PUSH_ENDPOINT,
            data=json.dumps(messages).encode('utf-8'),
            headers={
                'Content-Type': 'application/json',
                'Accept': 'application/json',
            },
            method='POST',
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            resp.read()
    except Exception:
        # Never break app transactions if external push relay is temporarily unreachable
        pass


def dispatch_expo_push_async(recipient_ids, notification):
    """
    Send high-priority OS push notifications (with default sound) via Expo Push API
    to all registered mobile devices belonging to recipient owners.
    """
    if 'test' in sys.argv:
        return

    tokens = list(
        DevicePushToken.objects.filter(
            user_id__in=recipient_ids,
            is_active=True,
        ).values_list('token', flat=True)
    )
    if not tokens:
        return

    payloads = [
        {
            'to': token,
            'sound': 'default',
            'priority': 'high',
            'channelId': 'ak-owner-alerts',
            'title': notification.title,
            'body': f"{notification.actor_name}: {notification.message}",
            'data': {
                'notification_id': str(notification.id),
                'module': notification.module,
                'action_type': notification.action_type,
                'object_id': notification.object_id,
            },
        }
        for token in tokens
        if token and token.startswith('ExponentPushToken[')
    ]
    if not payloads:
        return

    t = threading.Thread(target=_send_expo_push_worker, args=(payloads,), daemon=True)
    t.start()


def notify_owners(
    user,
    action_text,
    model_name,
    object_id='',
    action_type=None,
    title=None,
    details=None,
):
    """
    Create a Notification (with rich structured field/diff details) and independent
    NotificationReceipt rows for target active OWNER accounts, then dispatch mobile push.
    """
    cleaned_action = (action_text or '').strip()
    if not cleaned_action or cleaned_action in IGNORED_NOTIFICATION_ACTIONS:
        return None

    is_auth = user is not None and getattr(user, 'is_authenticated', False)
    actor_obj = user if is_auth else None
    actor_name = (getattr(user, 'name', '') or getattr(user, 'username', '') or 'System') if is_auth else 'System'
    actor_role = getattr(user, 'role', '') if is_auth else 'SYSTEM'
    actor_designation = getattr(user, 'designation_name', '') if is_auth else 'System'

    owners_qs = CustomUser.objects.filter(role='OWNER', is_active=True)
    if actor_obj is not None and actor_role == 'OWNER':
        owners_qs = owners_qs.exclude(id=actor_obj.id)

    recipient_ids = list(owners_qs.values_list('id', flat=True))
    if not recipient_ids:
        return None

    inferred_type, inferred_title = _infer_action_type_and_title(cleaned_action, model_name)
    final_type = action_type or inferred_type
    final_title = title or inferred_title

    notification = Notification.objects.create(
        actor=actor_obj,
        actor_name=actor_name,
        actor_role=actor_role,
        actor_designation=actor_designation or actor_role,
        action_type=final_type,
        module=model_name or 'System',
        title=final_title,
        message=cleaned_action,
        details=details or {},
        object_id=str(object_id or ''),
    )

    NotificationReceipt.objects.bulk_create([
        NotificationReceipt(notification=notification, recipient_id=rid, is_read=False)
        for rid in recipient_ids
    ])

    dispatch_expo_push_async(recipient_ids, notification)
    return notification
