from .models import AuditLog


def record_audit_log(user, action, model_name, object_id=''):
    """
    Persist an operational audit event in PostgreSQL.
    """
    if user is not None and getattr(user, 'is_authenticated', False):
        user_obj = user
        user_name = getattr(user, 'name', '') or getattr(user, 'username', '') or 'User'
        user_role = getattr(user, 'role', '') or ''
    else:
        user_obj = None
        user_name = 'System'
        user_role = 'SYSTEM'

    return AuditLog.objects.create(
        user=user_obj,
        user_name=user_name,
        user_role=user_role,
        action=action,
        model_name=model_name,
        object_id=str(object_id or ''),
    )
