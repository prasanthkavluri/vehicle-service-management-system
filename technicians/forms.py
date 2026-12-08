from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from .models import Technician

User = get_user_model()


# Form for admin to register/update technician profiles and login credentials
class TechnicianForm(forms.ModelForm):
    username = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Technician Login Username'}),
        help_text="Username used by this technician to log in to the Technician Dashboard."
    )
    email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'technician@example.com'})
    )
    password = forms.CharField(
        required=False,
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Enter login password', 'autocomplete': 'new-password'}),
    )
    confirm_password = forms.CharField(
        required=False,
        label="Confirm Password",
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Re-enter login password', 'autocomplete': 'new-password'}),
    )

    class Meta:
        model = Technician
        fields = ['name', 'specialization', 'phone', 'experience']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Technician Name'}),
            'specialization': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Brakes, Engines, Electrical'}),
            'phone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Phone Number'}),
            'experience': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Years of Experience', 'min': '0'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        linked_user = getattr(self.instance, 'user', None) if self.instance and self.instance.pk else None

        if not self.instance or not self.instance.pk:
            # Creating a new technician: username and password are required
            self.fields['password'].required = True
            self.fields['confirm_password'].required = True
            self.fields['password'].help_text = "Set the password this technician will use to access the Technician Dashboard."
        elif linked_user is not None:
            # Updating an existing technician with a linked user
            self.fields['username'].initial = linked_user.username
            self.fields['email'].initial = linked_user.email
            self.fields['password'].help_text = "Leave blank to keep the current password."
        else:
            # Legacy technician without a linked user yet
            self.fields['username'].required = False
            self.fields['username'].help_text = "Enter a username and password to enable Technician Dashboard login."
            self.fields['password'].help_text = "Required if setting a login username."

    def clean_username(self):
        username = self.cleaned_data.get('username', '').strip()
        if not username:
            return username
        linked_user = getattr(self.instance, 'user', None) if self.instance and self.instance.pk else None
        qs = User.objects.filter(username=username)
        if linked_user is not None:
            qs = qs.exclude(pk=linked_user.pk)
        if qs.exists():
            raise forms.ValidationError("This username is already taken. Choose another username.")
        return username

    def clean(self):
        cleaned_data = super().clean()
        username = cleaned_data.get('username', '').strip()
        password = cleaned_data.get('password') or ''
        confirm_password = cleaned_data.get('confirm_password') or ''
        linked_user = getattr(self.instance, 'user', None) if self.instance and self.instance.pk else None

        if (not self.instance or not self.instance.pk or linked_user is None) and username and not password:
            self.add_error('password', "Password is required to create a technician login account.")

        if password and not username:
            self.add_error('username', "Username is required when setting a password.")

        if password or confirm_password:
            if password != confirm_password:
                self.add_error('confirm_password', "Passwords do not match.")
            else:
                try:
                    validate_password(password, user=linked_user)
                except ValidationError as exc:
                    self.add_error('password', exc)

        return cleaned_data
