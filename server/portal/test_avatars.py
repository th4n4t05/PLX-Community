from io import BytesIO
from PIL import Image
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from .models import LibraryAvatar, AvatarProfile, AdminEvent, AccountSecurity
from .tests import verified_client


def image(name='avatar.png'):
    data = BytesIO()
    Image.new('RGBA', (320, 160), (60, 100, 120, 150)).save(data, 'PNG')
    return SimpleUploadedFile(name, data.getvalue(), content_type='image/png')


class AvatarTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.a = User.objects.create_user('avatar_reader')
        cls.b = User.objects.create_user('avatar_other')
        cls.admin = User.objects.create_superuser('avatar_admin', password='Long!Avatar-Admin-42')

    def setUp(self):
        self.client.force_login(self.a)
        self.other = Client(); self.other.force_login(self.b)
        self.ac = Client(); verified_client(self.ac, self.admin)
        self.choose = reverse('avatars')
        self.manage = reverse('avatar_admin')
        self.item = LibraryAvatar.objects.first()
        self.action = reverse('avatar_admin_action', args=[self.item.pk])

    def select(self):
        return self.client.post(self.choose, {'action':'library','avatar':self.item.pk})

    def personal(self):
        return self.client.post(self.choose, {'action':'personal','image':image()})

    def test_seed_and_help(self):
        self.assertEqual(LibraryAvatar.objects.count(),30)
        self.assertContains(self.client.get(self.choose),'Aide — Mon avatar')
        self.assertContains(self.ac.get(self.manage),'Aide — Gestion des avatars')
        self.assertContains(self.client.get(reverse('account')),'Choisir mon avatar')
        self.assertNotContains(Client().get(reverse('login')),'avatar-badge')

    def test_choose_reset_and_menu(self):
        self.assertEqual(self.select().status_code,302)
        self.assertEqual(AvatarProfile.objects.get(user=self.a).library_id,self.item.pk)
        url = reverse('avatar_library_image',args=[self.item.pk])
        self.assertContains(self.client.get(reverse('home')),url)
        self.assertEqual(self.client.post(self.choose,{'action':'reset'}).status_code,302)
        self.assertFalse(AvatarProfile.objects.filter(user=self.a).exists())

    def test_personal_is_private_and_normalized(self):
        self.assertEqual(self.personal().status_code,302)
        url = reverse('avatar_personal_image',args=[self.a.pk])
        r=self.client.get(url)
        self.assertEqual(r.status_code,200); self.assertEqual(r['Content-Type'],'image/jpeg')
        self.assertIn('no-store',r['Cache-Control']); self.assertIn('noindex',r['X-Robots-Tag'])
        with Image.open(BytesIO(r.content)) as im:
            self.assertEqual(im.size,(256,256)); self.assertFalse(im.getexif())
        self.assertEqual(self.other.get(url).status_code,404)
        self.assertEqual(self.ac.get(url).status_code,200)
        self.assertEqual(Client().get(url).status_code,302)
        self.assertNotContains(self.other.get(reverse('community_requests')),url)
        self.assertContains(self.ac.get(reverse('administration')),url)

    def test_library_access_requires_login(self):
        url = reverse('avatar_library_image',args=[self.item.pk])
        self.assertEqual(Client().get(url).status_code,302)
        self.assertEqual(self.client.get(url).status_code,200)
        self.assertEqual(self.client.get(self.manage).status_code,403)
        self.assertEqual(self.client.post(self.manage,{'images':image()}).status_code,403)
        self.assertEqual(self.client.post(self.action,{'action':'disable'}).status_code,403)

    def test_disable_preserves_selection_and_delete_resets(self):
        self.select(); url=reverse('avatar_library_image',args=[self.item.pk])
        self.assertEqual(self.ac.post(self.action,{'action':'disable'}).status_code,302)
        self.assertEqual(self.client.get(url).status_code,200)
        self.assertEqual(self.other.get(url).status_code,404)
        self.assertEqual(self.other.post(self.choose,{'action':'library','avatar':self.item.pk}).status_code,400)
        self.assertEqual(self.ac.post(self.action,{'action':'enable'}).status_code,302)
        self.assertEqual(self.other.get(url).status_code,200)
        self.assertEqual(self.ac.post(self.action,{'action':'delete'}).status_code,400)
        self.assertEqual(self.ac.post(self.action,{'action':'delete','confirm':'yes'}).status_code,302)
        self.assertIsNone(AvatarProfile.objects.get(user=self.a).library_id)
        self.assertEqual(self.client.get(url).status_code,404)

    def test_batch_and_edit(self):
        r=self.ac.post(self.manage,{'category':'Test','images':[image('alpha.png'),image('beta.png')]})
        self.assertEqual(r.status_code,302)
        self.assertEqual(LibraryAvatar.objects.filter(category='Test').count(),2)
        obj=LibraryAvatar.objects.get(name='alpha')
        self.assertEqual(self.ac.post(reverse('avatar_admin_action',args=[obj.pk]),{'action':'edit','name':'Nouveau','category':'Autre'}).status_code,302)
        obj.refresh_from_db(); self.assertEqual((obj.name,obj.category),('Nouveau','Autre'))
        self.assertTrue(AdminEvent.objects.filter(action='Ajout avatar').exists())

    def test_invalid_batch_is_atomic(self):
        bad=SimpleUploadedFile('fake.jpg',b'<svg/onload=alert(1)>',content_type='image/jpeg')
        self.assertEqual(self.ac.post(self.manage,{'images':[image(),bad]}).status_code,400)
        self.assertEqual(LibraryAvatar.objects.count(),30)
        self.assertEqual(self.client.post(self.choose,{'action':'personal','image':SimpleUploadedFile('fake.png',b'bad')}).status_code,400)
        self.assertFalse(AvatarProfile.objects.filter(user=self.a).exists())

    def test_admin_reset_does_not_revoke_session(self):
        self.personal(); url=reverse('avatar_reset_user',args=[self.a.pk])
        self.assertEqual(self.other.post(url).status_code,403)
        self.assertEqual(self.ac.get(url).status_code,405)
        self.assertEqual(self.ac.post(url).status_code,302)
        self.assertFalse(AvatarProfile.objects.filter(user=self.a).exists())
        self.assertEqual(self.client.get(reverse('home')).status_code,200)

    def test_forced_password_change_and_admin_mfa(self):
        AccountSecurity.objects.create(user=self.a,must_change_password=True)
        self.assertRedirects(self.client.get(self.choose),reverse('account'),fetch_redirect_response=False)
        unverified=Client();unverified.force_login(self.admin)
        self.assertRedirects(unverified.get(self.manage),reverse('login'),fetch_redirect_response=False)

    def test_csrf_and_limit(self):
        c=Client(enforce_csrf_checks=True); c.force_login(self.a)
        self.assertEqual(c.post(self.choose,{'action':'reset'}).status_code,403)
        large=SimpleUploadedFile('large.png',b'x'*(2*1024*1024+70000))
        self.assertEqual(self.client.post(self.choose,{'action':'personal','image':large}).status_code,413)

    def test_switch_from_personal_to_library(self):
        self.personal();self.select()
        p=AvatarProfile.objects.get(user=self.a)
        self.assertEqual(bytes(p.personal),b'');self.assertEqual(p.library_id,self.item.pk)
