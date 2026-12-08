from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import CustomUser
from .forms import CustomUserCreationForm, CustomUserChangeForm

class CustomUserAdmin(UserAdmin):
    model = CustomUser
    add_form = CustomUserCreationForm
    form = CustomUserChangeForm
    list_display = ('email', 'username', 'name', 'role', 'is_active', 'is_staff', 'is_superuser')
    list_filter = ('role', 'is_active', 'is_staff', 'is_superuser')
    
    # Configure custom fieldsets to display custom user details in admin detail form
    fieldsets = UserAdmin.fieldsets + (
        ('Custom SFMS Fields', {'fields': ('name', 'role', 'is_first_login')}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Custom SFMS Fields', {'fields': ('email', 'name', 'role', 'is_first_login')}),
    )
    search_fields = ('email', 'username', 'name')
    ordering = ('username',)

admin.site.register(CustomUser, CustomUserAdmin)
