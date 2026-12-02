from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from django.utils import timezone
from .mobile_models import MobileState
from .models import AvatarProfile, LibraryAvatar
from .catalog_models import CatalogItem
from .request_models import ContentRequest, RequestVote
from .automation_models import Notification
from .tests import verified_client

P='/api/v2/mobile/'

class MobileV2Tests(TestCase):
    def setUp(self):
        U=get_user_model()
        self.u=U.objects.create_user('nativeuser',password='Long!User-42')
        self.other=U.objects.create_user('otheruser',password='Long!Other-42')
        self.admin=U.objects.create_superuser('nativeadmin',password='Long!Admin-42')
        MobileState.objects.create(pk=1,enabled=True)
        self.client.force_login(self.u)
    def test_anonymous(self):
        c=Client()
        for path in ('profile/','detail/1/','history/','requests/','requests/1/','notices/','avatars/'):
            r=c.get(P+path);self.assertEqual(r.status_code,401);self.assertIn('no-store',r['Cache-Control'])
    def test_admin_requires_mfa(self):
        c=Client();c.force_login(self.admin);self.assertNotEqual(c.get(P+'profile/').status_code,200)
        verified_client(c,self.admin);self.assertTrue(c.get(P+'profile/').json()['admin'])
    def test_profile_and_avatar(self):
        r=self.client.get(P+'profile/').json();self.assertEqual(r['user_id'],self.u.pk);self.assertTrue(r['csrf']);self.assertEqual(r['avatar'],'')
        av=LibraryAvatar.objects.create(name='Test',image=b'fake')
        self.assertTrue(self.client.post(P+'avatars/choose/',{'action':'library','avatar':av.pk}).json()['ok'])
        self.assertEqual(self.client.get(P+'profile/').json()['avatar'],f'/avatars/bibliotheque/{av.pk}/')
        self.assertTrue(self.client.post(P+'avatars/choose/',{'action':'reset'}).json()['ok']);self.assertFalse(AvatarProfile.objects.filter(user=self.u).exists())
    def test_csrf(self):
        c=Client(enforce_csrf_checks=True);c.force_login(self.u)
        self.assertEqual(c.post(P+'avatars/choose/',{'action':'reset'}).status_code,403)
        token=c.get(P+'profile/').json()['csrf']
        self.assertEqual(c.post(P+'avatars/choose/',{'action':'reset'},HTTP_X_CSRFTOKEN=token).status_code,200)
    def test_create_review_and_privacy(self):
        data={'title':'Titre nouveau','category':'films','kind':'movie','year':'2020','private_comment':'privé'}
        first=self.client.post(P+'requests/create/',data).json();self.assertFalse(first['created'])
        r=self.client.post(P+'requests/create/',dict(data,action='create',review=first['review'])).json();self.assertTrue(r['created']);pk=r['id']
        self.assertEqual(self.client.get(P+f'requests/{pk}/').json()['private_comment'],'privé')
        c=Client();c.force_login(self.other)
        self.assertEqual(c.get(P+f'requests/{pk}/').status_code,404)
        row=c.get(P+f'requests/{pk}/',{'mode':'community'}).json();self.assertEqual(row['private_comment'],'');self.assertNotIn('creator',row)
        self.assertTrue(c.post(P+f'requests/{pk}/vote/',{'action':'join'}).json()['ok']);self.assertEqual(RequestVote.objects.filter(request_id=pk,active=True).count(),2)
        self.assertTrue(c.post(P+f'requests/{pk}/vote/',{'action':'withdraw'}).json()['ok'])
        self.assertEqual(RequestVote.objects.filter(request_id=pk,active=True).count(),1)
    def test_private_notice(self):
        x=ContentRequest.objects.create(creator=self.other,title='Test',normalized_title='test',category='films',kind='movie')
        n=Notification.objects.create(recipient=self.other,request=x,text='secret')
        self.assertEqual(self.client.get(P+'notices/').json()['items'],[])
        self.assertEqual(self.client.post(P+'notices/read/',{'id':n.pk}).status_code,404)
        n.refresh_from_db();self.assertIsNone(n.read_at)
    def test_detail_and_poster_delta(self):
        now=timezone.now()
        item=CatalogItem.objects.create(plex_key='123',section_key='1',kind='movie',category='films',title='Film',sort_title='Film',summary='Résumé',first_seen=now,last_seen=now,poster_source='/library/metadata/123/thumb/1')
        self.assertEqual(self.client.get(P+f'detail/{item.pk}/').json()['summary'],'Résumé')
        from .mobile import before_publish,after_publish
        before=before_publish();item.poster_source='/library/metadata/123/thumb/2';item.save();after_publish(before,1)
        state=MobileState.objects.get(pk=1);self.assertEqual(state.revision,1)
        r=self.client.get('/api/v1/mobile/session/sync/',{'mode':'delta','cursor':0,'generation':str(state.generation)}).json()
        self.assertRegex(r['changes'][0]['item']['poster'],r'^\d+-[a-f0-9]{24}\.jpg$');self.assertNotIn('poster_source',r['changes'][0]['item'])
    def test_native_web_chrome(self):
        self.assertContains(self.client.get('/'), 'class="mobile-menu"')
        self.assertNotContains(self.client.get('/',HTTP_USER_AGENT='PLXAndroid/2.0'), 'class="mobile-menu"')
        self.assertContains(self.client.get('/'), 'Bienvenue dans le catalogue Plex')

    def test_personal_avatar_upload(self):
        import io
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile
        out=io.BytesIO();Image.new('RGB',(64,64),'red').save(out,format='PNG')
        r=self.client.post(P+'avatars/choose/',{'action':'personal','image':SimpleUploadedFile('a.png',out.getvalue(),content_type='image/png')})
        self.assertTrue(r.json()['ok']);self.assertEqual(r.json()['avatar'],f'/avatars/personnel/{self.u.pk}/')
        c=Client();c.force_login(self.other);self.assertEqual(c.get(r.json()['avatar']).status_code,404)
    def test_duplicate_and_changed_review(self):
        data={'title':'Titre nouveau','category':'films','kind':'movie','year':'2020'}
        r=self.client.post(P+'requests/create/',data).json()
        wrong=self.client.post(P+'requests/create/',dict(data,title='Autre titre',action='create',review=r['review'])).json()
        self.assertFalse(wrong['created']);self.assertEqual(ContentRequest.objects.count(),0)
        self.assertTrue(self.client.post(P+'requests/create/',dict(data,action='create',review=r['review'])).json()['created'])
        self.assertTrue(self.client.post(P+'requests/create/',data).json()['blocked'])

    def test_community_android_chrome(self):
        from .mobile_v2 import chrome
        from django.test import RequestFactory
        request=RequestFactory().get('/',HTTP_USER_AGENT='PLXAndroid/3.0-preview2')
        self.assertTrue(chrome(request)['mobile_shell'])

    def test_all_native_mutations_require_csrf(self):
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.u)
        for path in ('requests/create/', 'requests/1/vote/', 'notices/read/', 'avatars/choose/', 'logout/'):
            with self.subTest(path=path):
                self.assertEqual(c.post(P+path, {}).status_code, 403)

    def test_review_token_is_bound_to_account(self):
        data = {'title':'Distinct test title','category':'films','kind':'movie','year':'2020'}
        first = self.client.post(P+'requests/create/', data).json()
        other = Client()
        other.force_login(self.other)
        response = other.post(P+'requests/create/', dict(data, action='create', review=first['review'])).json()
        self.assertFalse(response['created'])
        self.assertFalse(ContentRequest.objects.exists())

    def test_read_all_notices_is_account_scoped(self):
        x = ContentRequest.objects.create(creator=self.other,title='Test',normalized_title='test',category='films',kind='movie')
        own = Notification.objects.create(recipient=self.u,request=x,text='own')
        other = Notification.objects.create(recipient=self.other,request=x,text='private')
        self.assertTrue(self.client.post(P+'notices/read/', {'all':'1'}).json()['ok'])
        own.refresh_from_db()
        other.refresh_from_db()
        self.assertIsNotNone(own.read_at)
        self.assertIsNone(other.read_at)

    def test_disabled_mobile_api_cannot_mutate(self):
        MobileState.objects.filter(pk=1).update(enabled=False)
        for path in ('requests/create/', 'requests/1/vote/', 'notices/read/', 'avatars/choose/'):
            with self.subTest(path=path):
                self.assertEqual(self.client.post(P+path, {}).status_code, 503)
        self.assertFalse(ContentRequest.objects.exists())
        self.assertFalse(AvatarProfile.objects.filter(user=self.u).exists())
