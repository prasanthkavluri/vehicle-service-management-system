from django.shortcuts import render, redirect
from django.conf import settings
from django.contrib.auth import logout as auth_logout
from django.contrib.auth.views import LoginView
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from .forms import CustomUserCreationForm, UserProfileForm, ServiceAdvisorCreationForm
from .decorators import role_required, superuser_required
from .models import User
from customers.models import Customer
from technicians.models import Technician

# Custom login view utilizing standard template
class CustomLoginView(LoginView):
    template_name = 'accounts/login.html'
    redirect_authenticated_user = True

    def form_invalid(self, form):
        messages.error(self.request, "Invalid username or password.")
        return super().form_invalid(form)


# User registration view (Customer self-registration)
def register(request):
    if request.user.is_authenticated:
        return redirect('accounts:login_redirect')

    if request.method == 'POST':
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                user = form.save()
                full_name = f"{user.first_name} {user.last_name}".strip() or user.username
                Customer.objects.get_or_create(
                    user=user,
                    defaults={
                        'customer_name': full_name,
                        'phone': user.phone or '',
                        'email': user.email or '',
                        'address': user.address or '',
                    }
                )

            messages.success(request, "Registration successful! You can now log in.")
            return redirect('accounts:login')
        else:
            messages.error(request, "Registration failed. Please correct the errors below.")
    else:
        form = CustomUserCreationForm()
    return render(request, 'accounts/register.html', {'form': form})


# User logout view
def logout_view(request):
    auth_logout(request)
    messages.info(request, "You have been logged out.")
    return redirect('home')


# Role-based redirection after login
@login_required
def login_redirect(request):
    role = request.user.role
    if role == 'admin' or role == 'service_advisor' or request.user.is_superuser:
        return redirect('dashboard:index')
    elif role == 'technician':
        return redirect('technicians:technician_dashboard')
    else:
        return redirect('customers:customer_dashboard')


# Profile details and editing view
@login_required
def profile(request):
    user = request.user
    if request.method == 'POST':
        form = UserProfileForm(request.POST, instance=user)
        if form.is_valid():
            form.save()
            full_name = f"{user.first_name} {user.last_name}".strip() or user.username

            # Sync or create Customer/Technician profiles if they exist
            if user.role == 'customer':
                Customer.objects.update_or_create(
                    user=user,
                    defaults={
                        'customer_name': full_name,
                        'phone': user.phone or '',
                        'email': user.email or '',
                        'address': user.address or ''
                    }
                )
            elif user.role == 'technician':
                tech, created = Technician.objects.get_or_create(
                    user=user,
                    defaults={
                        'name': full_name,
                        'phone': user.phone or '',
                        'specialization': 'General Diagnostics',
                        'experience': 1
                    }
                )
                if not created:
                    tech.name = full_name
                    tech.phone = user.phone or ''
                    tech.save()

            messages.success(request, "Profile updated successfully.")
            return redirect('accounts:profile')
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = UserProfileForm(instance=user)
    return render(request, 'accounts/profile.html', {'form': form})


# Admin-only: List all system users and their credentials overview
@login_required
@role_required('admin')
def user_list(request):
    users = User.objects.all().order_by('role', 'username')
    return render(request, 'accounts/user_list.html', {'users': users, 'is_debug': settings.DEBUG})


# Superuser-only: Create a new Service Advisor account
@login_required
@superuser_required
def service_advisor_create(request):
    if request.method == 'POST':
        form = ServiceAdvisorCreationForm(request.POST)
        if form.is_valid():
            advisor = form.save()
            messages.success(
                request,
                f"Service Advisor '{advisor.username}' created successfully. They can now log in to the Service Advisor dashboard."
            )
            return redirect('accounts:user_list')
        messages.error(request, "Please correct the errors below.")
    else:
        form = ServiceAdvisorCreationForm()
    return render(request, 'accounts/service_advisor_form.html', {
        'form': form,
        'title': 'Add Service Advisor',
    })
