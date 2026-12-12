from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from .models import User, Workspace, WorkspaceMember, Document


class CollabDocsAuthenticationTests(TestCase):
    def test_registration_creates_linked_auth_account_and_profile(self):
        client = APIClient()
        response = client.post('/api/auth/register/', {
            'first_name': 'Asha', 'last_name': 'Test',
            'email': 'asha.test@example.com', 'phone': '+919876543210',
            'password': 'StrongPass123!'
        }, format='json')
        self.assertEqual(response.status_code, 201)
        profile = User.objects.get(email='asha.test@example.com')
        self.assertIsNotNone(profile.auth_user)
        self.assertTrue(profile.auth_user.check_password('StrongPass123!'))

    def test_login_rejects_wrong_password(self):
        client = APIClient()
        response = client.post('/api/auth/login/', {'email':'missing@example.com','password':'bad'}, format='json')
        self.assertEqual(response.status_code, 401)


class WorkspaceRoleTests(TestCase):
    def setUp(self):
        AuthUser = get_user_model()
        self.admin_auth = AuthUser.objects.create_user(username='admin@test.com', email='admin@test.com', password='StrongPass123!')
        self.viewer_auth = AuthUser.objects.create_user(username='viewer@test.com', email='viewer@test.com', password='StrongPass123!')
        self.admin_profile = User.objects.create(auth_user=self.admin_auth, first_name='Admin', last_name='User', email='admin@test.com', phone='9000000001')
        self.viewer_profile = User.objects.create(auth_user=self.viewer_auth, first_name='View', last_name='User', email='viewer@test.com', phone='9000000002')
        self.workspace = Workspace.objects.create(name='Private workspace', owner=self.admin_profile)
        WorkspaceMember.objects.create(workspace=self.workspace, user=self.admin_profile, role='admin')
        WorkspaceMember.objects.create(workspace=self.workspace, user=self.viewer_profile, role='viewer')
        self.document = Document.objects.create(title='Notes', content='Hello', workspace=self.workspace, created_by=self.admin_profile, status='draft')

    def test_viewer_can_read_document(self):
        client = APIClient(); client.force_authenticate(self.viewer_auth)
        response = client.get(f'/api/documents/{self.document.pk}/')
        self.assertEqual(response.status_code, 200)

    def test_viewer_cannot_update_document(self):
        client = APIClient(); client.force_authenticate(self.viewer_auth)
        response = client.patch(f'/api/documents/{self.document.pk}/', {'content':'changed'}, format='json')
        self.assertEqual(response.status_code, 403)

    def test_non_member_cannot_list_workspace_documents(self):
        AuthUser = get_user_model()
        outsider = AuthUser.objects.create_user(username='out@test.com', email='out@test.com', password='StrongPass123!')
        User.objects.create(auth_user=outsider, first_name='Out', last_name='Side', email='out@test.com', phone='9000000003')
        client = APIClient(); client.force_authenticate(outsider)
        response = client.get('/api/documents/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])
