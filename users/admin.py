from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin, GroupAdmin as BaseGroupAdmin
from django.contrib.auth.models import Group
from unfold.admin import ModelAdmin
from unfold.forms import AdminPasswordChangeForm
from .models import CustomUser, OwnerUser, StaffUser
from .forms import (
    CustomUserCreationForm,
    OwnerUserCreationForm,
    StaffUserCreationForm,
    CustomUserChangeForm,
)


class CustomUserAdmin(BaseUserAdmin, ModelAdmin):
    model = CustomUser
    add_form = CustomUserCreationForm
    form = CustomUserChangeForm
    change_password_form = AdminPasswordChangeForm
    compressed_fields = True
    warn_unsaved_form = True
    list_display = ('username', 'name', 'role', 'designation', 'email', 'is_active', 'is_staff', 'is_superuser')
    list_filter = ('role', 'designation', 'is_active', 'is_staff', 'is_superuser')

    fieldsets = BaseUserAdmin.fieldsets + (
        ('Shop Role & Designation', {'fields': ('name', 'role', 'designation', 'is_first_login')}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ('Shop Role & Designation', {'fields': ('email', 'name', 'role', 'designation', 'is_first_login')}),
    )
    search_fields = ('email', 'username', 'name', 'designation__name')
    ordering = ('username',)


class OwnerUserAdmin(BaseUserAdmin, ModelAdmin):
    """
    Super Admin view specifically for registering and managing Shop Owners.
    """
    model = OwnerUser
    add_form = OwnerUserCreationForm
    form = CustomUserChangeForm
    change_password_form = AdminPasswordChangeForm
    compressed_fields = True
    warn_unsaved_form = True
    list_display = ('username', 'name', 'is_active', 'is_superuser', 'last_login')
    list_filter = ('is_active', 'is_superuser')
    fieldsets = (
        (None, {'fields': ('username', 'password')}),
        ('Owner Details', {'fields': ('name', 'role', 'is_first_login')}),
        ('Permissions', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Important dates', {'fields': ('last_login', 'date_joined')}),
    )
    add_fieldsets = (
        ('Register Shop Owner', {
            'classes': ('wide',),
            'fields': ('username', 'name'),
            'description': 'Email is not required. Password is auto-generated as <first name in lowercase>12345 (e.g. Shilpa Sasidharan → shilpa12345) and saved only as a secure hash.',
        }),
    )
    search_fields = ('username', 'name')
    ordering = ('name', 'username')

    def get_queryset(self, request):
        return super().get_queryset(request).filter(role='OWNER')

    def save_model(self, request, obj, form, change):
        if not change:
            obj.role = 'OWNER'
            obj.designation = None
            obj.email = None
        super().save_model(request, obj, form, change)
        if not change:
            from django.contrib import messages
            messages.info(
                request,
                f"Shop Owner '@{obj.username}' created. Initial password auto-generated as <first name>12345 (stored securely as a hash).",
            )


class StaffUserAdmin(BaseUserAdmin, ModelAdmin):
    """
    Super Admin view displaying all non-Owner staff accounts and their designations.
    """
    model = StaffUser
    add_form = StaffUserCreationForm
    form = CustomUserChangeForm
    change_password_form = AdminPasswordChangeForm
    compressed_fields = True
    warn_unsaved_form = True
    list_display = ('username', 'name', 'get_designation', 'role', 'get_phone', 'is_active', 'last_login')
    list_filter = ('designation', 'role', 'is_active')
    fieldsets = BaseUserAdmin.fieldsets + (
        ('Staff Role & Designation', {'fields': ('name', 'designation', 'role', 'is_first_login')}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ('Staff Role & Designation', {'fields': ('email', 'name', 'designation', 'is_first_login')}),
    )
    search_fields = ('username', 'name', 'email', 'designation__name', 'staff_profile__phone')
    ordering = ('name', 'username')

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .exclude(role='OWNER')
            .select_related('designation', 'staff_profile', 'staff_profile__designation')
        )

    @admin.display(description='Designation', ordering='designation__name')
    def get_designation(self, obj):
        return obj.designation_name

    @admin.display(description='Phone')
    def get_phone(self, obj):
        profile = getattr(obj, 'staff_profile', None)
        return profile.phone if profile else '—'

    def save_model(self, request, obj, form, change):
        if obj.designation_id and obj.role != 'OWNER':
            obj.role = obj.designation.default_role
        super().save_model(request, obj, form, change)


admin.site.unregister(Group)


@admin.register(Group)
class GroupAdmin(BaseGroupAdmin, ModelAdmin):
    pass


admin.site.register(CustomUser, CustomUserAdmin)
admin.site.register(OwnerUser, OwnerUserAdmin)
admin.site.register(StaffUser, StaffUserAdmin)
