from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Q
from accounts.decorators import role_required
from .models import Technician
from .forms import TechnicianForm

# Import ServiceRecord to show active jobs
from services.models import ServiceRecord

User = get_user_model()


def _split_name(full_name: str):
    parts = full_name.strip().split(None, 1)
    first_name = parts[0] if parts else ''
    last_name = parts[1] if len(parts) > 1 else ''
    return first_name, last_name


# ----------------- ADMIN VIEWS -----------------

# List technicians with workload tracking (active jobs)
@login_required
@role_required('admin')
def technician_list(request):
    # Annotate technicians with count of jobs that are pending or ongoing
    technicians = Technician.objects.select_related('user').annotate(
        active_jobs=Count(
            'service_records',
            filter=Q(service_records__status__in=['pending', 'ongoing'])
        )
    )
    return render(request, 'technicians/technician_list.html', {'technicians': technicians})


# Create technician (Admin-only, creates linked Technician User account with password)
@login_required
@role_required('admin')
def technician_create(request):
    if request.method == 'POST':
        form = TechnicianForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                tech = form.save(commit=False)
                first_name, last_name = _split_name(tech.name)
                user = User.objects.create_user(
                    username=form.cleaned_data['username'],
                    email=form.cleaned_data.get('email') or '',
                    password=form.cleaned_data['password'],
                    role='technician',
                    first_name=first_name,
                    last_name=last_name,
                    phone=tech.phone or '',
                    is_staff=False,
                    is_superuser=False,
                )
                tech.user = user
                tech.save()
            messages.success(
                request,
                f"Technician '{tech.name}' added successfully with login username '{user.username}'."
            )
            return redirect('technicians:technician_list')
        messages.error(request, "Please correct the errors below.")
    else:
        form = TechnicianForm()
    return render(request, 'technicians/technician_form.html', {'form': form, 'title': 'Add Technician'})


# Update technician and linked login credentials
@login_required
@role_required('admin')
def technician_update(request, pk):
    tech = get_object_or_404(Technician, pk=pk)
    if request.method == 'POST':
        form = TechnicianForm(request.POST, instance=tech)
        if form.is_valid():
            with transaction.atomic():
                tech = form.save(commit=False)
                username = form.cleaned_data.get('username', '').strip()
                email = form.cleaned_data.get('email') or ''
                password = form.cleaned_data.get('password') or ''
                first_name, last_name = _split_name(tech.name)

                if tech.user is not None:
                    user = tech.user
                    user.username = username
                    user.email = email
                    user.first_name = first_name
                    user.last_name = last_name
                    user.phone = tech.phone or ''
                    user.role = 'technician'
                    if password:
                        user.set_password(password)
                    user.save()
                elif username and password:
                    user = User.objects.create_user(
                        username=username,
                        email=email,
                        password=password,
                        role='technician',
                        first_name=first_name,
                        last_name=last_name,
                        phone=tech.phone or '',
                        is_staff=False,
                        is_superuser=False,
                    )
                    tech.user = user

                tech.save()
            messages.success(request, "Technician details and credentials updated successfully.")
            return redirect('technicians:technician_list')
        messages.error(request, "Please correct the errors below.")
    else:
        form = TechnicianForm(instance=tech)
    return render(request, 'technicians/technician_form.html', {'form': form, 'title': 'Update Technician'})


# Delete technician (and linked technician user account)
@login_required
@role_required('admin')
def technician_delete(request, pk):
    tech = get_object_or_404(Technician, pk=pk)
    if request.method == 'POST':
        with transaction.atomic():
            linked_user = tech.user
            tech.delete()
            if linked_user is not None and not linked_user.is_superuser:
                linked_user.delete()
        messages.success(request, "Technician deleted successfully.")
        return redirect('technicians:technician_list')
    return render(request, 'technicians/technician_confirm_delete.html', {'technician': tech})


# ----------------- TECHNICIAN VIEWS -----------------

# Technician Dashboard
@login_required
@role_required('technician')
def technician_dashboard(request):
    try:
        tech = request.user.technician
    except Technician.DoesNotExist:
        messages.error(request, "Your account does not have a linked Technician profile.")
        return redirect('accounts:profile')

    active_services = ServiceRecord.objects.filter(technician=tech).exclude(status='completed').order_by('-service_date')
    completed_services = ServiceRecord.objects.filter(technician=tech, status='completed').order_by('-service_date')

    return render(request, 'technicians/technician_dashboard.html', {
        'technician': tech,
        'active_services': active_services,
        'completed_services': completed_services,
    })
