from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from customers.models import Customer
from technicians.models import Technician

User = get_user_model()


class AccountsAuthTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser(
            username='admin_acc',
            email='admin_acc@test.com',
            password='StrongPassword123!',
            role='admin',
            first_name='Admin',
            last_name='User',
        )
        self.tech_user = User.objects.create_user(
            username='tech_acc',
            email='tech_acc@test.com',
            password='StrongPassword123!',
            role='technician',
            first_name='Tech',
            last_name='One',
            phone='555-0001',
        )
        self.tech = Technician.objects.create(
            user=self.tech_user,
            name='Tech One',
            specialization='Engine Diagnostics',
            phone='555-0001',
            experience=7,
        )

    def test_public_registration_creates_customer_and_blocks_privilege_escalation(self):
        response = self.client.post(reverse('accounts:register'), {
            'username': 'newcust',
            'email': 'newcust@example.com',
            'first_name': 'Jane',
            'last_name': 'Doe',
            'phone': '555-1234',
            'address': '100 Main St',
            'role': 'admin',  # Attempted privilege escalation via POST payload
            'password1': 'ComplexPass987!',
            'password2': 'ComplexPass987!',
        })
        self.assertRedirects(response, reverse('accounts:login'))
        user = User.objects.get(username='newcust')
        self.assertEqual(user.role, 'customer')
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.check_password('ComplexPass987!'))
        self.assertTrue(Customer.objects.filter(user=user, customer_name='Jane Doe').exists())

    def test_login_and_logout_flow(self):
        user = User.objects.create_user(
            username='cust_login',
            email='cust_login@test.com',
            password='StrongPassword123!',
            role='customer',
        )
        Customer.objects.create(
            user=user,
            customer_name='Cust Login',
            phone='555-2222',
            email='cust_login@test.com',
            address='Road 2',
        )
        # Invalid login
        bad_resp = self.client.post(reverse('accounts:login'), {
            'username': 'cust_login',
            'password': 'wrongpassword',
        })
        self.assertEqual(bad_resp.status_code, 200)

        # Valid login redirects to login_redirect -> customer_dashboard
        resp = self.client.post(reverse('accounts:login'), {
            'username': 'cust_login',
            'password': 'StrongPassword123!',
        }, follow=True)
        self.assertRedirects(resp, reverse('customers:customer_dashboard'))

        # Logout
        logout_resp = self.client.get(reverse('accounts:logout'))
        self.assertRedirects(logout_resp, reverse('home'))

    def test_technician_profile_update_preserves_specialization_and_experience(self):
        self.client.force_login(self.tech_user)
        resp = self.client.post(reverse('accounts:profile'), {
            'first_name': 'Tech',
            'last_name': 'Updated',
            'email': 'tech_acc@test.com',
            'phone': '555-9999',
            'address': 'Bay 3',
        })
        self.assertRedirects(resp, reverse('accounts:profile'))
        self.tech.refresh_from_db()
        self.assertEqual(self.tech.name, 'Tech Updated')
        self.assertEqual(self.tech.phone, '555-9999')
        self.assertEqual(self.tech.specialization, 'Engine Diagnostics')
        self.assertEqual(self.tech.experience, 7)

    def test_user_list_admin_only(self):
        self.client.force_login(self.tech_user)
        self.assertEqual(self.client.get(reverse('accounts:user_list')).status_code, 403)

        self.client.force_login(self.admin)
        resp = self.client.get(reverse('accounts:user_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'tech_acc')

    def test_superadmin_only_service_advisor_create_and_dashboard_login(self):
        advisor = User.objects.create_user(
            username='existing_advisor',
            email='existing_adv@test.com',
            password='StrongPassword123!',
            role='service_advisor',
            is_staff=True,
        )
        # Non-superusers (even existing service advisors and technicians) get 403
        for non_super in (advisor, self.tech_user):
            self.client.force_login(non_super)
            self.assertEqual(self.client.get(reverse('accounts:service_advisor_create')).status_code, 403)
            self.assertEqual(self.client.post(reverse('accounts:service_advisor_create'), {
                'username': 'blocked_adv',
                'email': 'blocked@test.com',
                'first_name': 'Blocked',
                'last_name': 'Adv',
                'password1': 'AdvisorPass789!',
                'password2': 'AdvisorPass789!',
            }).status_code, 403)

        # Superadmin creates a new Service Advisor
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('accounts:service_advisor_create')).status_code, 200)
        resp = self.client.post(reverse('accounts:service_advisor_create'), {
            'username': 'new_advisor',
            'email': 'new_advisor@test.com',
            'first_name': 'Maya',
            'last_name': 'Lin',
            'phone': '555-7000',
            'address': 'Front Desk',
            'password1': 'AdvisorPass789!',
            'password2': 'AdvisorPass789!',
        })
        self.assertRedirects(resp, reverse('accounts:user_list'))
        new_adv = User.objects.get(username='new_advisor')
        self.assertEqual(new_adv.role, 'service_advisor')
        self.assertTrue(new_adv.is_staff)
        self.assertFalse(new_adv.is_superuser)

        # Newly created Service Advisor logs in and opens the Service Advisor dashboard (/dashboard/)
        adv_client = Client()
        login_resp = adv_client.post(reverse('accounts:login'), {
            'username': 'new_advisor',
            'password': 'AdvisorPass789!',
        }, follow=True)
        self.assertRedirects(login_resp, reverse('dashboard:index'))
        # Service Advisor cannot access the superadmin-only creation page
        self.assertEqual(adv_client.get(reverse('accounts:service_advisor_create')).status_code, 403)
