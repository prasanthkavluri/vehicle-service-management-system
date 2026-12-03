from django import forms
from .models import Invoice
from services.models import ServiceRecord

# Form to create or edit Invoices
class InvoiceForm(forms.ModelForm):
    class Meta:
        model = Invoice
        fields = ['service_record', 'service_charges', 'invoice_date', 'payment_status']
        widgets = {
            'service_record': forms.Select(attrs={'class': 'form-control'}),
            'service_charges': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0', 'placeholder': 'e.g. 50.00'}),
            'invoice_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}, format='%Y-%m-%d'),
            'payment_status': forms.Select(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['service_record'].queryset = ServiceRecord.objects.select_related('vehicle', 'vehicle__customer').all()

    def clean_service_charges(self):
        charges = self.cleaned_data.get('service_charges')
        if charges is not None and charges < 0:
            raise forms.ValidationError("Service charges cannot be negative.")
        return charges
