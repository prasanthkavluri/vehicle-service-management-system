from django import forms
from .models import ServiceRecord, PartsUsage
from inventory.models import SparePart
from technicians.models import Technician

# Form for managing service records
class ServiceRecordForm(forms.ModelForm):
    class Meta:
        model = ServiceRecord
        fields = ['vehicle', 'technician', 'service_date', 'description', 'status']
        widgets = {
            'vehicle': forms.Select(attrs={'class': 'form-control'}),
            'technician': forms.Select(attrs={'class': 'form-control'}),
            'service_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}, format='%Y-%m-%d'),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'status': forms.Select(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        technician_user = kwargs.pop('technician_user', None)
        super().__init__(*args, **kwargs)
        if technician_user is not None:
            self.fields['technician'].queryset = Technician.objects.filter(pk=technician_user.pk)


# Form for logging spare parts usage on a service
class PartsUsageForm(forms.ModelForm):
    class Meta:
        model = PartsUsage
        fields = ['spare_part', 'quantity_used']
        widgets = {
            'spare_part': forms.Select(attrs={'class': 'form-control'}),
            'quantity_used': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Filter queryset to only display spare parts that are in stock
        self.fields['spare_part'].queryset = SparePart.objects.filter(quantity__gt=0)

    def clean_quantity_used(self):
        qty = self.cleaned_data.get('quantity_used')
        if qty is not None and qty < 1:
            raise forms.ValidationError("Quantity used must be at least 1.")
        return qty
