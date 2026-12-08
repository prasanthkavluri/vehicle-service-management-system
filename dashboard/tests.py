from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.utils import timezone
from decimal import Decimal
import datetime

from customers.models import Customer
from vehicles.models import Vehicle
from appointment.models import Appointment
from technicians.models import Technician
from services.models import ServiceRecord, PartsUsage
from inventory.models import SparePart
from billing.models import Invoice

User = get_user_model()


class DashboardTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_superuser(
            username='admin_test',
            email='admin@test.com',
            password='password123',
            role='admin',
        )
        self.advisor_user = User.objects.create_user(
            username='advisor_test',
            email='advisor@test.com',
            password='password123',
            role='service_advisor',
            is_staff=True,
        )
        self.customer_user = User.objects.create_user(
            username='cust_test',
            email='cust@test.com',
            password='password123',
            role='customer',
            first_name='Test',
            last_name='Customer',
        )
        self.customer = Customer.objects.create(
            user=self.customer_user,
            customer_name='Test Customer',
            phone='1234567890',
            email='cust@test.com',
            address='123 Test Street',
        )
        self.other_customer_user = User.objects.create_user(
            username='other_cust',
            email='other@test.com',
            password='password123',
            role='customer',
        )
        self.other_customer = Customer.objects.create(
            user=self.other_customer_user,
            customer_name='Other Customer',
            phone='9998887777',
            email='other@test.com',
            address='456 Other St',
        )
        self.tech_user = User.objects.create_user(
            username='tech_test',
            email='tech@test.com',
            password='password123',
            role='technician',
        )
        self.technician = Technician.objects.create(
            user=self.tech_user,
            name='Tech Test',
            specialization='Brakes',
            phone='555-3333',
            experience=5,
        )

    def test_home_page_anonymous(self):
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'AUTO-')

    def test_home_page_authenticated_redirects(self):
        self.client.force_login(self.admin_user)
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 302)

    def test_admin_and_advisor_dashboard_access(self):
        for user in (self.admin_user, self.advisor_user):
            self.client.force_login(user)
            response = self.client.get(reverse('dashboard:index'))
            self.assertEqual(response.status_code, 200)
            self.assertIn('total_customers', response.context)
            self.assertIn('total_vehicles', response.context)
            self.assertIn('total_appointments', response.context)
            self.assertIn('total_revenue', response.context)

    def test_admin_dashboard_permission_denied_for_customer_and_technician(self):
        for user in (self.customer_user, self.tech_user):
            self.client.force_login(user)
            response = self.client.get(reverse('dashboard:index'))
            self.assertEqual(response.status_code, 403)

    def test_full_end_to_end_modules_crud_and_permissions(self):
        # 1. Customer CRUD (Admin)
        self.client.force_login(self.admin_user)
        resp = self.client.post(reverse('customers:customer_create'), {
            'customer_name': 'Alice Driver',
            'phone': '555-4444',
            'email': 'alice@example.com',
            'address': '789 Pine Ave',
        })
        self.assertRedirects(resp, reverse('customers:customer_list'))
        alice = Customer.objects.get(customer_name='Alice Driver')
        self.assertEqual(self.client.get(reverse('customers:customer_detail', kwargs={'pk': alice.pk})).status_code, 200)
        self.client.post(reverse('customers:customer_update', kwargs={'pk': alice.pk}), {
            'customer_name': 'Alice Driver Updated',
            'phone': '555-4445',
            'email': 'alice@example.com',
            'address': '789 Pine Ave',
        })
        alice.refresh_from_db()
        self.assertEqual(alice.customer_name, 'Alice Driver Updated')

        # 2. Vehicle CRUD (Admin & Customer isolation)
        resp = self.client.post(reverse('vehicles:vehicle_create'), {
            'customer': self.customer.pk,
            'vehicle_number': 'ka01ab1234',
            'brand': 'Honda',
            'model': 'City',
            'year': 2022,
            'fuel_type': 'petrol',
        })
        self.assertRedirects(resp, reverse('vehicles:vehicle_list'))
        vehicle = Vehicle.objects.get(vehicle_number='KA01AB1234')
        self.assertEqual(vehicle.customer, self.customer)

        # Other customer cannot view/edit/delete this vehicle
        self.client.force_login(self.other_customer_user)
        self.assertEqual(self.client.get(reverse('vehicles:customer_vehicle_detail', kwargs={'pk': vehicle.pk})).status_code, 404)
        self.assertEqual(self.client.get(reverse('vehicles:customer_vehicle_update', kwargs={'pk': vehicle.pk})).status_code, 404)

        # Owner customer can view their dashboard and book an appointment
        self.client.force_login(self.customer_user)
        self.assertEqual(self.client.get(reverse('customers:customer_dashboard')).status_code, 200)
        appt_time = (timezone.now() + datetime.timedelta(days=1)).strftime('%Y-%m-%dT%H:%M')
        resp = self.client.post(reverse('appointment:customer_appointment_book'), {
            'vehicle': vehicle.pk,
            'appointment_date': appt_time,
            'service_type': 'oil_change',
            'notes': 'Annual oil change',
        })
        self.assertRedirects(resp, reverse('customers:customer_dashboard'))
        appt = Appointment.objects.get(vehicle=vehicle)
        self.assertEqual(appt.status, 'pending')

        # 3. Admin approves appointment and creates service record
        self.client.force_login(self.admin_user)
        approve_resp = self.client.get(reverse('appointment:appointment_approve', kwargs={'pk': appt.pk}))
        self.assertEqual(approve_resp.status_code, 302)
        appt.refresh_from_db()
        self.assertEqual(appt.status, 'approved')

        # 4. Technician & Inventory CRUD
        resp = self.client.post(reverse('technicians:technician_create'), {
            'name': 'Extra Tech',
            'specialization': 'AC',
            'phone': '555-7777',
            'experience': 3,
            'username': 'extra_tech',
            'email': 'extratech@example.com',
            'password': 'TechPassword123!',
            'confirm_password': 'TechPassword123!',
        })
        self.assertRedirects(resp, reverse('technicians:technician_list'))
        extra_tech = Technician.objects.get(name='Extra Tech')
        self.assertIsNotNone(extra_tech.user)
        self.assertEqual(extra_tech.user.username, 'extra_tech')
        self.assertEqual(extra_tech.user.role, 'technician')
        self.assertFalse(extra_tech.user.is_staff)
        self.assertFalse(extra_tech.user.is_superuser)

        # Verify newly created technician can log in and open Technician Dashboard only
        tech_client = Client()
        login_resp = tech_client.post(reverse('accounts:login'), {
            'username': 'extra_tech',
            'password': 'TechPassword123!',
        }, follow=True)
        self.assertRedirects(login_resp, reverse('technicians:technician_dashboard'))
        self.assertEqual(tech_client.get(reverse('dashboard:index')).status_code, 403)
        self.assertEqual(tech_client.get(reverse('technicians:technician_create')).status_code, 403)

        # Admin updates technician password and new password works
        self.client.post(reverse('technicians:technician_update', kwargs={'pk': extra_tech.pk}), {
            'name': 'Extra Tech',
            'specialization': 'AC & Cooling',
            'phone': '555-7778',
            'experience': 4,
            'username': 'extra_tech',
            'email': 'extratech@example.com',
            'password': 'NewTechPassword456!',
            'confirm_password': 'NewTechPassword456!',
        })
        tech_client2 = Client()
        login_resp2 = tech_client2.post(reverse('accounts:login'), {
            'username': 'extra_tech',
            'password': 'NewTechPassword456!',
        }, follow=True)
        self.assertRedirects(login_resp2, reverse('technicians:technician_dashboard'))

        self.client.post(reverse('inventory:part_create'), {
            'part_name': 'Synthetic Oil',
            'quantity': 10,
            'price': '35.00',
            'supplier': 'Castrol',
        })
        part = SparePart.objects.get(part_name='Synthetic Oil')

        # Create ServiceRecord linked to appointment
        create_url = f"{reverse('services:service_create')}?vehicle={vehicle.pk}&appointment={appt.pk}"
        resp = self.client.post(create_url, {
            'vehicle': vehicle.pk,
            'technician': self.technician.pk,
            'service_date': datetime.date.today().isoformat(),
            'description': 'Oil change and inspection',
            'status': 'ongoing',
        })
        service_record = ServiceRecord.objects.get(vehicle=vehicle)
        self.assertRedirects(resp, reverse('services:service_detail', kwargs={'pk': service_record.pk}))
        appt.refresh_from_db()
        self.assertEqual(appt.status, 'in_progress')

        # 5. Technician dashboard, parts usage, and completing service
        self.client.force_login(self.tech_user)
        self.assertEqual(self.client.get(reverse('technicians:technician_dashboard')).status_code, 200)
        # Technician blocked from billing
        self.assertEqual(self.client.get(reverse('billing:invoice_list')).status_code, 403)

        self.client.post(reverse('services:add_parts_usage', kwargs={'pk': service_record.pk}), {
            'spare_part': part.pk,
            'quantity_used': 2,
        })
        part.refresh_from_db()
        self.assertEqual(part.quantity, 8)
        self.assertTrue(PartsUsage.objects.filter(service_record=service_record, spare_part=part).exists())

        # Complete service -> appointment also completes
        self.client.post(reverse('services:service_update', kwargs={'pk': service_record.pk}), {
            'vehicle': vehicle.pk,
            'technician': self.technician.pk,
            'service_date': datetime.date.today().isoformat(),
            'description': 'Completed oil change',
            'status': 'completed',
        })
        appt.refresh_from_db()
        self.assertEqual(appt.status, 'completed')

        # 6. Billing & Invoice CRUD + customer isolation
        self.client.force_login(self.admin_user)
        resp = self.client.post(reverse('billing:invoice_create'), {
            'service_record': service_record.pk,
            'service_charges': '40.00',
            'invoice_date': datetime.date.today().isoformat(),
            'payment_status': 'pending',
        })
        invoice = Invoice.objects.get(service_record=service_record)
        self.assertRedirects(resp, reverse('billing:invoice_detail', kwargs={'pk': invoice.pk}))
        self.assertEqual(invoice.parts_charges, Decimal('70.00'))
        self.assertEqual(invoice.total_amount, Decimal('110.00'))

        # Pay invoice
        self.client.get(reverse('billing:invoice_pay', kwargs={'pk': invoice.pk}))
        invoice.refresh_from_db()
        self.assertEqual(invoice.payment_status, 'paid')

        # Customer can view own invoice, other customer cannot
        self.client.force_login(self.customer_user)
        self.assertEqual(self.client.get(reverse('billing:invoice_detail', kwargs={'pk': invoice.pk})).status_code, 200)

        self.client.force_login(self.other_customer_user)
        resp = self.client.get(reverse('billing:invoice_detail', kwargs={'pk': invoice.pk}))
        self.assertRedirects(resp, reverse('customers:customer_dashboard'))

        # Admin delete customer cleans up cleanly
        self.client.force_login(self.admin_user)
        self.client.post(reverse('customers:customer_delete', kwargs={'pk': alice.pk}))
        self.assertFalse(Customer.objects.filter(pk=alice.pk).exists())
