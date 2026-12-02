from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from .tests import verified_client
from .catalog_models import CatalogItem
from .request_models import ContentRequest, RequestEvent

class RequestTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        U=get_user_model()
        cls.a=U.objects.create_user('demandeur_prive')
        cls.b=U.objects.create_user('autre_lecteur')
        cls.admin=U.objects.create_superuser('admin_demandes',password='Long!Admin-Test-56')

    def setUp(self):
        self.client.force_login(self.a)
        self.url=reverse('create_request')
        self.data=dict(category='films',kind='movie',title='Été inédit',year='2025',private_comment='SECRET_PRIVE_123',reference_url='https://example.org/private-123')

    def check(self, data=None, client=None):
        return (client or self.client).post(self.url,dict(self.data if data is None else data,action='check'))

    def submit(self,data=None,client=None):
        data=self.data if data is None else data
        c=client or self.client
        r=self.check(data,c)
        return c.post(self.url,dict(data,action='create',review=r.context['review']))

    def item(self, **kw):
        values=dict(plex_key='100',section_key='1',category='films',kind='movie',title='Été inédit',sort_title='ete inedit',year=2025,first_seen=timezone.now(),last_seen=timezone.now())
        values.update(kw);return CatalogItem.objects.create(**values)

    def test_login_required(self):
        c=Client()
        for name in ['my_requests','community_requests','create_request','request_admin']:
            self.assertEqual(c.get(reverse(name)).status_code,302)

    def test_creation_requires_review_and_preserves_owner(self):
        data=dict(self.data,creator=self.b.pk,status='cancelled')
        self.client.post(self.url,dict(data,action='create'))
        self.assertFalse(ContentRequest.objects.exists())
        self.assertRedirects(self.submit(data),reverse('my_requests'))
        obj=ContentRequest.objects.get()
        self.assertEqual((obj.creator_id,obj.status,obj.normalized_title),(self.a.pk,'pending','ete inedit'))
        self.assertEqual(RequestEvent.objects.get().actor_id,self.a.pk)

    def test_exact_catalogue_match_blocks_even_on_confirmation(self):
        self.item()
        r=self.check();self.assertTrue(r.context['definite'])
        self.assertContains(r,reverse('catalog_detail',args=[CatalogItem.objects.get().pk]))
        self.submit();self.assertFalse(ContentRequest.objects.exists())

    def test_homonyms_with_different_year_or_unknown_can_be_confirmed(self):
        self.item(year=1980)
        r=self.check();self.assertFalse(r.context['definite']);self.assertTrue(r.context['hits'])
        self.assertRedirects(self.submit(),reverse('my_requests'))

    def test_show_presence_not_proof_of_completeness_and_episode_matching(self):
        self.item(category='series',kind='show',year=2025)
        self.item(plex_key='101',category='series',kind='season',parent_key='100',season_number=0)
        self.item(plex_key='102',category='series',kind='episode',parent_key='101',season_number=0,episode_number=1)
        for kind,extra in [('show',{}),('season',{'season_number':0}),('episode',{'season_number':0,'episode_number':2})]:
            data=dict(self.data,category='series',kind=kind,**extra)
            self.assertFalse(self.check(data).context['definite'])
        data=dict(self.data,category='series',kind='episode',season_number=0,episode_number=1)
        self.assertTrue(self.check(data).context['definite'])

    def test_validation_of_category_and_numbers(self):
        for data in [dict(self.data,kind='episode'),dict(self.data,category='series',kind='episode',season_number=1),dict(self.data,season_number=1),dict(self.data,reference_url='ftp://example.org/x')]:
            r=self.check(data);self.assertTrue(r.context['form'].errors)
        self.assertFalse(ContentRequest.objects.exists())

    def test_review_is_bound_to_values_and_user(self):
        review=self.check().context['review']
        self.client.post(self.url,dict(self.data,title='Changed',action='create',review=review))
        c=Client();c.force_login(self.b)
        c.post(self.url,dict(self.data,action='create',review=review))
        self.assertFalse(ContentRequest.objects.exists())
        self.item(year=1980)
        r=self.client.post(self.url,dict(self.data,action='create',review=review))
        self.assertTrue(r.context['review_changed'])
        self.assertFalse(ContentRequest.objects.exists())

    def test_duplicate_alias_case_accents_and_concurrent_preview(self):
        c=Client();c.force_login(self.b)
        other=dict(self.data,title='ete INEDIT',private_comment='Other')
        review=self.check(other,c).context['review']
        self.submit(dict(self.data,title='Titre original',original_title='Été inédit'))
        r=c.post(self.url,dict(other,action='create',review=review))
        self.assertTrue(r.context['duplicate_block']);self.assertEqual(ContentRequest.objects.count(),1)
        self.assertNotContains(r,'SECRET_PRIVE_123')

    def test_personal_community_and_admin_privacy(self):
        self.submit();obj=ContentRequest.objects.get()
        c=Client();c.force_login(self.b)
        r=c.get(reverse('community_requests'))
        self.assertContains(r,obj.title)
        for private in ('SECRET_PRIVE_123','private-123','demandeur_prive'):
            self.assertNotContains(r,private)
        self.assertNotContains(c.get(reverse('my_requests')),obj.title)
        self.assertEqual(c.get(reverse('my_request_detail',args=[obj.pk])).status_code,404)
        self.assertEqual(c.get(reverse('request_admin_detail',args=[obj.pk])).status_code,403)
        self.assertEqual(c.get(reverse('request_admin')).status_code,403)
        self.assertContains(self.client.get(reverse('my_request_detail',args=[obj.pk])),'SECRET_PRIVE_123')
        admin=Client();verified_client(admin,self.admin)
        self.assertContains(admin.get(reverse('request_admin')),'demandeur_prive')
        self.assertContains(admin.get(reverse('request_admin_detail',args=[obj.pk])),'SECRET_PRIVE_123')

    def test_cancel_is_owner_only_confirmed_post_and_idempotent(self):
        self.submit();obj=ContentRequest.objects.get();url=reverse('cancel_request',args=[obj.pk])
        c=Client();c.force_login(self.b)
        self.assertEqual(c.post(url,{'confirm':'1'}).status_code,404)
        self.assertEqual(self.client.get(url).status_code,405)
        self.client.post(url);obj.refresh_from_db();self.assertEqual(obj.status,'pending')
        for _ in range(2): self.client.post(url,{'confirm':'1'})
        obj.refresh_from_db();self.assertEqual(obj.status,'cancelled');self.assertEqual(obj.events.count(),2)
        self.assertNotContains(c.get(reverse('community_requests')),obj.title)
        self.assertContains(self.client.get(reverse('my_requests')),obj.title)
        self.assertRedirects(self.submit(),reverse('my_requests'))
        self.assertEqual(ContentRequest.objects.count(),2)

    def test_csrf_enforced(self):
        c=Client(enforce_csrf_checks=True);c.force_login(self.a)
        self.assertEqual(c.post(self.url,self.data).status_code,403)
        self.assertFalse(ContentRequest.objects.exists())

    def test_filters_and_escaping(self):
        self.submit(dict(self.data,title='<script>evil</script>'))
        r=self.client.get(reverse('community_requests'),{'q':'evil','category':'films'})
        self.assertContains(r,'&lt;script&gt;evil&lt;/script&gt;');self.assertNotContains(r,'<script>evil</script>')
        self.assertNotContains(self.client.get(reverse('community_requests'),{'category':'series'}),'evil')
