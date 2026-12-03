from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied
from django.db import transaction
from django.db.models import F, Q
from accounts.decorators import role_required
from .models import ServiceRecord, PartsUsage
from .forms import ServiceRecordForm, PartsUsageForm
from appointment.models import Appointment
from inventory.models import SparePart


def _authorize_service_access(request, service_record):
    """Ensure customers and technicians only access their own or assigned service records."""
    if request.user.is_superuser or request.user.role in ('admin', 'service_advisor'):
        return None
    if request.user.role == 'customer':
        try:
            customer = request.user.customer
        except ObjectDoesNotExist:
            messages.error(request, "Customer profile not found.")
            return redirect('accounts:profile')
        if service_record.vehicle.customer != customer:
            messages.error(request, "Permission denied.")
            return redirect('customers:customer_dashboard')
        return None
    if request.user.role == 'technician':
        try:
            tech = request.user.technician
        except ObjectDoesNotExist:
            messages.error(request, "Technician profile not found.")
            return redirect('accounts:profile')
        if service_record.technician != tech:
            messages.error(request, "You can only access service records assigned to you.")
            return redirect('technicians:technician_dashboard')
        return None
    raise PermissionDenied


# List service records
@login_required
@role_required('admin', 'technician')
def service_list(request):
    status_filter = request.GET.get('status', '')
    query = request.GET.get('q', '').strip()

    # If the user is a technician, show only their assigned services, or all if admin
    if request.user.role == 'technician' and not request.user.is_superuser:
        try:
            tech = request.user.technician
            services = ServiceRecord.objects.filter(technician=tech).select_related('vehicle', 'vehicle__customer', 'technician').order_by('-service_date')
        except ObjectDoesNotExist:
            services = ServiceRecord.objects.none()
    else:
        services = ServiceRecord.objects.select_related('vehicle', 'vehicle__customer', 'technician').all().order_by('-service_date')

    if status_filter:
        services = services.filter(status=status_filter)

    if query:
        services = services.filter(
            Q(vehicle__vehicle_number__icontains=query) |
            Q(technician__name__icontains=query) |
            Q(vehicle__customer__customer_name__icontains=query)
        )

    return render(request, 'services/service_list.html', {
        'services': services,
        'status_filter': status_filter,
        'query': query
    })


# Create service record
@login_required
@role_required('admin', 'technician')
def service_create(request):
    vehicle_id = request.GET.get('vehicle')
    appointment_id = request.POST.get('appointment') or request.GET.get('appointment')

    tech_profile = None
    if request.user.role == 'technician' and not request.user.is_superuser:
        try:
            tech_profile = request.user.technician
        except ObjectDoesNotExist:
            messages.error(request, "Your account does not have a linked Technician profile.")
            return redirect('accounts:profile')

    initial_data = {}
    if vehicle_id and vehicle_id.isdigit():
        initial_data['vehicle'] = int(vehicle_id)
    if tech_profile is not None:
        initial_data['technician'] = tech_profile

    if request.method == 'POST':
        form = ServiceRecordForm(request.POST, technician_user=tech_profile)
        if form.is_valid():
            service_record = form.save(commit=False)
            if tech_profile is not None:
                service_record.technician = tech_profile
            service_record.save()

            # If created from an appointment, update appointment status to in_progress
            if appointment_id:
                try:
                    appt = Appointment.objects.get(id=int(appointment_id))
                    appt.status = 'in_progress'
                    appt.save()
                except (Appointment.DoesNotExist, ValueError, TypeError):
                    pass

            messages.success(request, "Service record created successfully.")
            return redirect('services:service_detail', pk=service_record.pk)
        messages.error(request, "Please correct the errors below.")
    else:
        form = ServiceRecordForm(initial=initial_data, technician_user=tech_profile)

    return render(request, 'services/service_form.html', {
        'form': form,
        'title': 'Create Service Record',
        'appointment_id': appointment_id or '',
    })


# View service record detail (job card)
@login_required
@role_required('admin', 'technician', 'customer')
def service_detail(request, pk):
    service_record = get_object_or_404(ServiceRecord, pk=pk)
    denied_response = _authorize_service_access(request, service_record)
    if denied_response is not None:
        return denied_response

    parts_usages = PartsUsage.objects.filter(service_record=service_record).select_related('spare_part')
    parts_form = PartsUsageForm()

    return render(request, 'services/service_detail.html', {
        'service_record': service_record,
        'parts_usages': parts_usages,
        'parts_form': parts_form
    })


# Printable Job Card view
@login_required
@role_required('admin', 'technician', 'customer')
def job_card(request, pk):
    service_record = get_object_or_404(ServiceRecord, pk=pk)
    denied_response = _authorize_service_access(request, service_record)
    if denied_response is not None:
        return denied_response

    parts_usages = PartsUsage.objects.filter(service_record=service_record).select_related('spare_part')
    return render(request, 'services/job_card.html', {
        'service_record': service_record,
        'parts_usages': parts_usages
    })


# Update service record
@login_required
@role_required('admin', 'technician')
def service_update(request, pk):
    service_record = get_object_or_404(ServiceRecord, pk=pk)

    tech_profile = None
    if request.user.role == 'technician' and not request.user.is_superuser:
        try:
            tech_profile = request.user.technician
            if service_record.technician != tech_profile:
                messages.error(request, "You can only edit service records assigned to you.")
                return redirect('technicians:technician_dashboard')
        except ObjectDoesNotExist:
            messages.error(request, "Technician profile not found.")
            return redirect('accounts:profile')

    if request.method == 'POST':
        form = ServiceRecordForm(request.POST, instance=service_record, technician_user=tech_profile)
        if form.is_valid():
            service_record = form.save(commit=False)
            if tech_profile is not None:
                service_record.technician = tech_profile
            service_record.save()
            messages.success(request, "Service record updated successfully.")

            # If marked completed and there's a corresponding appointment, update its status
            if service_record.status == 'completed':
                Appointment.objects.filter(
                    vehicle=service_record.vehicle,
                    status='in_progress'
                ).update(status='completed')

            if request.user.role == 'technician' and not request.user.is_superuser:
                return redirect('technicians:technician_dashboard')
            return redirect('services:service_detail', pk=service_record.pk)
        messages.error(request, "Please correct the errors below.")
    else:
        form = ServiceRecordForm(instance=service_record, technician_user=tech_profile)
    return render(request, 'services/service_form.html', {'form': form, 'title': 'Update Service Record'})


# Delete service record
@login_required
@role_required('admin')
def service_delete(request, pk):
    service_record = get_object_or_404(ServiceRecord, pk=pk)
    if request.method == 'POST':
        service_record.delete()
        messages.success(request, "Service record deleted successfully.")
        return redirect('services:service_list')
    return render(request, 'services/service_confirm_delete.html', {'service_record': service_record})


# Add spare parts usage to service record
@login_required
@role_required('admin', 'technician')
def add_parts_usage(request, pk):
    service_record = get_object_or_404(ServiceRecord, pk=pk)
    denied_response = _authorize_service_access(request, service_record)
    if denied_response is not None:
        return denied_response

    if service_record.status == 'completed':
        messages.error(request, "Cannot add parts to a completed service record.")
        return redirect('services:service_detail', pk=service_record.pk)

    if request.method == 'POST':
        form = PartsUsageForm(request.POST)
        if form.is_valid():
            usage = form.save(commit=False)
            usage.service_record = service_record
            with transaction.atomic():
                part = SparePart.objects.select_for_update().get(pk=usage.spare_part.pk)
                if part.quantity >= usage.quantity_used:
                    part.quantity -= usage.quantity_used
                    part.save()
                    usage.save()
                    messages.success(request, f"Added {usage.quantity_used} x {part.part_name} to service record.")
                else:
                    messages.error(request, f"Insufficient stock for {part.part_name}. Only {part.quantity} left in stock.")
        else:
            messages.error(request, "Please enter a valid spare part and quantity.")

    return redirect('services:service_detail', pk=service_record.pk)


# Delete parts usage from service record
@login_required
@role_required('admin', 'technician')
def delete_parts_usage(request, pk):
    usage = get_object_or_404(PartsUsage, pk=pk)
    service_record = usage.service_record
    denied_response = _authorize_service_access(request, service_record)
    if denied_response is not None:
        return denied_response

    if service_record.status == 'completed':
        messages.error(request, "Cannot remove parts from a completed service record.")
        return redirect('services:service_detail', pk=service_record.pk)

    with transaction.atomic():
        SparePart.objects.filter(pk=usage.spare_part_id).update(
            quantity=F('quantity') + usage.quantity_used
        )
        usage.delete()

    messages.success(request, "Spare part usage removed. Stock has been returned to inventory.")
    return redirect('services:service_detail', pk=service_record.pk)
