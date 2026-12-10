from .models import AuditLog
from .notification_services import notify_owners


def record_audit_log(user, action, model_name, object_id='', notify=True, details=None):
    """
    Persist an operational audit event in PostgreSQL and fan out
    owner-only notifications (with rich field/diff details).
    """
    if user is not None and getattr(user, 'is_authenticated', False):
        user_obj = user
        user_name = getattr(user, 'name', '') or getattr(user, 'username', '') or 'User'
        user_role = getattr(user, 'role', '') or ''
    else:
        user_obj = None
        user_name = 'System'
        user_role = 'SYSTEM'

    audit = AuditLog.objects.create(
        user=user_obj,
        user_name=user_name,
        user_role=user_role,
        action=action,
        model_name=model_name,
        object_id=str(object_id or ''),
    )

    if notify:
        notify_owners(
            user=user_obj,
            action_text=action,
            model_name=model_name,
            object_id=object_id,
            details=details,
        )

    return audit
