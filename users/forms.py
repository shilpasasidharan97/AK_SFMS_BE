from django import forms
from unfold.forms import (
    UserCreationForm as UnfoldUserCreationForm,
    UserChangeForm as UnfoldUserChangeForm,
)
from .models import CustomUser
from .utils import generate_default_password


class CustomUserCreationForm(UnfoldUserCreationForm):
    class Meta(UnfoldUserCreationForm.Meta):
        model = CustomUser
        fields = ('username', 'email', 'name', 'role', 'designation', 'is_first_login')

    def clean_email(self):
        return (self.cleaned_data.get('email') or '').strip() or None


class OwnerUserCreationForm(forms.ModelForm):
    """
    Streamlined Super Admin form for registering Shop Owners:
    - No email field required (stored as NULL)
    - Password auto-generated as <first_name>12345 and stored only as a one-way PBKDF2 hash
    """
    class Meta:
        model = CustomUser
        fields = ('username', 'name')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['name'].required = True
        self.fields['name'].label = 'Full Name'
        self.fields['name'].help_text = 'Initial password will be auto-generated as <first name in lowercase>12345.'

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = 'OWNER'
        user.designation = None
        user.email = None
        user.is_first_login = True
        user.is_active = True
        user.set_password(generate_default_password(user.name or user.username))
        if commit:
            user.save()
        return user


class StaffUserCreationForm(UnfoldUserCreationForm):
    class Meta(UnfoldUserCreationForm.Meta):
        model = CustomUser
        fields = ('username', 'email', 'name', 'designation', 'is_first_login')

    def clean_email(self):
        return (self.cleaned_data.get('email') or '').strip() or None

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = user.designation.default_role if user.designation else 'STAFF'
        if commit:
            user.save()
        return user


class CustomUserChangeForm(UnfoldUserChangeForm):
    class Meta(UnfoldUserChangeForm.Meta):
        model = CustomUser
        fields = '__all__'

    def clean_email(self):
        return (self.cleaned_data.get('email') or '').strip() or None
