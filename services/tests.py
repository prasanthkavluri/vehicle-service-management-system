from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from decimal import Decimal
import datetime

from customers.models import Customer
from vehicles.models import Vehicle
from technicians.models import Technician
from inventory.models import SparePart
from services.models import ServiceRecord, PartsUsage
from services.templatetags.custom_filters import multiply

User = get_user_model()

class ServicesTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser('admin_srv', 'admin_srv@test.com', 'pass123', role='admin')
        self.cust_user = User.objects.create_user('cust_srv', 'cust_srv@test.com', 'pass123', role='customer')
        self.customer = Customer.objects.create(
            user=self.cust_user,
            customer_name='Service Cust',
            phone='555-1234',
            email='cust_srv@test.com',
            address='Street 1'
        )
        self.tech_user = User.objects.create_user('tech_srv', 'tech_srv@test.com', 'pass123', role='technician')
        self.tech = Technician.objects.create(
            user=self.tech_user,
            name='Tech Srv',
            specialization='Brakes',
            phone='555-5678',
            experience=4
        )
        self.vehicle = Vehicle.objects.create(
            customer=self.customer,
            vehicle_number='SRV-1234',
            brand='Toyota',
            model='Corolla',
            year=2021,
            fuel_type='petrol'
        )
        self.part = SparePart.objects.create(
            part_name='Brake Pad Set',
            quantity=20,
            price=Decimal('50.00'),
            supplier='OEM Suppliers'
        )

    def test_custom_filter_multiply(self):
        self.assertEqual(multiply(10, 5), 50.0)
        self.assertEqual(multiply('12.5', '2'), 25.0)
        self.assertEqual(multiply('invalid', 5), 0.0)

    def test_service_record_crud(self):
        self.client.force_login(self.admin)
        # Create service record
        response = self.client.post(reverse('services:service_create'), {
            'vehicle': self.vehicle.pk,
            'technician': self.tech.pk,
            'service_date': datetime.date.today(),
            'description': 'Brake replacement and testing',
            'status': 'ongoing'
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        record = ServiceRecord.objects.filter(vehicle=self.vehicle).first()
        self.assertIsNotNone(record)

        # Add parts usage (stock should decrement from 20 to 18)
        resp_part = self.client.post(reverse('services:add_parts_usage', kwargs={'pk': record.pk}), {
            'spare_part': self.part.pk,
            'quantity_used': 2
        }, follow=True)
        self.assertEqual(resp_part.status_code, 200)
        self.part.refresh_from_db()
        self.assertEqual(self.part.quantity, 18)

        # Delete parts usage (stock should restore back to 20)
        usage = PartsUsage.objects.filter(service_record=record).first()
        self.assertIsNotNone(usage)
        resp_del = self.client.get(reverse('services:delete_parts_usage', kwargs={'pk': usage.pk}), follow=True)
        self.assertEqual(resp_del.status_code, 200)
        self.part.refresh_from_db()
        self.assertEqual(self.part.quantity, 20)

