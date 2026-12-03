from django import forms
import datetime
from .models import Vehicle


class VehicleValidationMixin:
    """Shared validation for vehicle registration numbers and manufacturing years."""

    def clean_vehicle_number(self):
        vehicle_number = self.cleaned_data.get('vehicle_number', '').strip().upper()
        if not vehicle_number:
            raise forms.ValidationError("Vehicle plate number is required.")
        return vehicle_number

    def clean_year(self):
        year = self.cleaned_data.get('year')
        max_year = datetime.date.today().year + 1
        if year is not None and (year < 1900 or year > max_year):
            raise forms.ValidationError(f"Enter a valid year between 1900 and {max_year}.")
        return year


# Form for admin dashboard to manage vehicles
class VehicleForm(VehicleValidationMixin, forms.ModelForm):
    class Meta:
        model = Vehicle
        fields = ['customer', 'vehicle_number', 'brand', 'model', 'year', 'fuel_type']
        widgets = {
            'customer': forms.Select(attrs={'class': 'form-control'}),
            'vehicle_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. MH-12-AB-1234'}),
            'brand': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Toyota'}),
            'model': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Camry'}),
            'year': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'e.g. 2022'}),
            'fuel_type': forms.Select(attrs={'class': 'form-control'}),
        }


# Form for customer self-service to add their own vehicles
class CustomerVehicleForm(VehicleValidationMixin, forms.ModelForm):
    class Meta:
        model = Vehicle
        fields = ['vehicle_number', 'brand', 'model', 'year', 'fuel_type']
        widgets = {
            'vehicle_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. MH-12-AB-1234'}),
            'brand': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Toyota'}),
            'model': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Camry'}),
            'year': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'e.g. 2022'}),
            'fuel_type': forms.Select(attrs={'class': 'form-control'}),
        }
