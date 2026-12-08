from rest_framework import permissions

class IsOwner(permissions.BasePermission):
    """
    Allows access only to OWNER users.
    """
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == 'OWNER'


class IsManager(permissions.BasePermission):
    """
    Allows access to OWNER and MANAGER users.
    """
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role in ['OWNER', 'MANAGER']


class IsStaff(permissions.BasePermission):
    """
    Allows access to OWNER, MANAGER, and STAFF users.
    """
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role in ['OWNER', 'MANAGER', 'STAFF']


class IsReadOnly(permissions.BasePermission):
    """
    Allows read access to authenticated users.
    """
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.method in permissions.SAFE_METHODS
