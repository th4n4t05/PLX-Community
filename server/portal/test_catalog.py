from copy import deepcopy
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase, SimpleTestCase, Client
from django.urls import reverse
from .tests import verified_client
from .catalog_models import CatalogItem, CatalogState, SyncJob
from .plex_sync import PlexClient, SyncError, snapshot, run_job


def fixtures():
    dirs=[dict(title='Films',type='movie',key='1'),dict(title='Séries',type='show',key='2'),
          dict(title='Anime',type='movie',key='3'),dict(title='Manga',type='show',key='4'),dict(title='Autre',type='movie',key='5')]
    data={('1',1):[dict(ratingKey=str(i),type='movie',title='Été '+str(i),year=2024,Genre=[{'tag':'Comédie'}],Role=[{'tag':'Élodie Exemple'}],Guid=[{'id':'tmdb://'+str(i)}],addedAt=1700000000,Media=[{'Part':[{'file':'C:/SECRET'}]}],viewCount=9) for i in range(10,15)],
          ('3',1):[dict(ratingKey='30',type='movie',title='Anime démo')],
          ('2',2):[dict(ratingKey='20',type='show',title='Série démo',leafCount=1)],
          ('2',3):[dict(ratingKey='21',type='season',title='Saison 1',parentRatingKey='20',index=1)],
          ('2',4):[dict(ratingKey='22',type='episode',title='Pilot',parentRatingKey='21',parentIndex=1,index=1)],
          ('4',2):[dict(ratingKey='40',type='show',title='Manga démo',leafCount=1)],
          ('4',3):[dict(ratingKey='41',type='season',title='Spécial',parentRatingKey='40',index=0)],
          ('4',4):[dict(ratingKey='42',type='episode',title='Bonus',parentRatingKey='41',parentIndex=0,index=1)]}
    return dirs,data

class FakePlex:
    def __init__(self):
        self.dirs,self.data=fixtures();self.ident='mockserver'
    def get(self,path):
        if path=='/identity': return {'machineIdentifier':self.ident}
        if path=='/library/sections': return {'Directory':self.dirs}
        raise AssertionError(path)
    def pages(self,section,kind):
        return iter(self.data[(section,kind)])

class PaginationTests(SimpleTestCase):
    def make(self, responses):
        client=object.__new__(PlexClient); client.get=lambda *a,**k: next(responses)
        return client
    def test_complete_pages(self):
        client=self.make(iter([{'size':1,'totalSize':2,'offset':0,'Metadata':[{'ratingKey':'1'}]}, {'size':1,'totalSize':2,'offset':1,'Metadata':[{'ratingKey':'2'}]}]))
        self.assertEqual(len(list(client.pages('1',1))),2)
    def test_truncated_and_duplicate_pages_refused(self):
        for second in ({'size':0,'totalSize':2,'offset':1},{'size':1,'totalSize':2,'offset':1,'Metadata':[{'ratingKey':'1'}]}, {'size':1,'totalSize':3,'offset':1,'Metadata':[{'ratingKey':'2'}]}):
            client=self.make(iter([{'size':1,'totalSize':2,'offset':0,'Metadata':[{'ratingKey':'1'}]},second]))
            with self.assertRaises(SyncError): list(client.pages('1',1))

class CatalogTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User=get_user_model()
        cls.reader=User.objects.create_user('catalog_reader',password='Strong!Catalog-321')
        cls.admin=User.objects.create_superuser('catalog_admin',password='Strong!Catalog-321')
    def sync(self, plex):
        job=SyncJob.objects.create(status='running',requested_by='test')
        run_job(job.pk,lambda:plex)
        job.refresh_from_db();return job
    def test_first_import_and_metadata_minimization(self):
        job=self.sync(FakePlex());self.assertEqual(job.status,'success',job.message)
        self.assertEqual(CatalogItem.objects.count(),12)
        item=CatalogItem.objects.get(plex_key='10')
        self.assertEqual(item.external_ids,['tmdb://10']);self.assertNotIn('SECRET',str(item.__dict__))
        self.assertEqual(CatalogItem.objects.get(plex_key='41').season_number,0)
        self.assertIsNone(CatalogItem.objects.get(plex_key='30').added_at)
        self.assertEqual(CatalogState.objects.get(pk=1).counts['films:movie'],5)
    def test_small_removal_and_return_keep_internal_id(self):
        plex=FakePlex();self.assertEqual(self.sync(plex).status,'success')
        original=CatalogItem.objects.get(plex_key='10');plex.data[('1',1)].pop(0)
        job=self.sync(plex);self.assertEqual(job.status,'success',job.message);self.assertEqual(job.removed,1)
        original.refresh_from_db();self.assertFalse(original.active);self.assertIsNotNone(original.removed_at)
        self.assertEqual(self.sync(FakePlex()).status,'success')
        original.refresh_from_db();self.assertTrue(original.active);self.assertIsNone(original.removed_at)
    def test_mass_removal_even_with_replacements_refused(self):
        plex=FakePlex();self.assertEqual(self.sync(plex).status,'success');state=CatalogState.objects.get(pk=1).last_success
        for i,row in enumerate(plex.data[('1',1)][:2]): row['ratingKey']=str(80+i)
        job=self.sync(plex);self.assertEqual(job.status,'failed');self.assertIn('30 %',job.message)
        self.assertEqual(CatalogState.objects.get(pk=1).last_success,state)
        self.assertEqual(CatalogItem.objects.filter(active=True).count(),12)
    def test_missing_library_and_empty_and_bad_parent_refused(self):
        for mode in ['missing','empty','parent','count']:
            plex=FakePlex()
            if mode=='missing': plex.dirs.pop(1)
            if mode=='empty': plex.data[('1',1)]=[]
            if mode=='parent': plex.data[('2',4)][0]['parentRatingKey']='999'
            if mode=='count': plex.data[('2',2)][0]['leafCount']=2
            self.assertEqual(self.sync(plex).status,'failed',mode)
        self.assertFalse(CatalogState.objects.exists())
    def test_offline_preserves_catalogue(self):
        self.assertEqual(self.sync(FakePlex()).status,'success')
        job=SyncJob.objects.create(status='running',requested_by='test')
        def fail(): raise SyncError('Plex inaccessible.')
        run_job(job.pk,fail);job.refresh_from_db();self.assertEqual(job.status,'failed')
        self.client.force_login(self.reader)
        self.assertContains(self.client.get(reverse('catalogue')),'Été 10')
    def test_server_identity_change_refused(self):
        self.assertEqual(self.sync(FakePlex()).status,'success')
        p=FakePlex();p.ident='other';self.assertEqual(self.sync(p).status,'failed')
    def test_private_routes_and_admin_only(self):
        self.assertEqual(self.client.get(reverse('catalogue')).status_code,302)
        self.assertEqual(self.client.get(reverse('catalog_detail',args=[1])).status_code,302)
        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(reverse('catalog_admin')).status_code,403)
        self.assertEqual(self.client.post(reverse('request_sync')).status_code,403)
        self.assertFalse(SyncJob.objects.exists())
    def test_admin_queue_once_and_csrf(self):
        c=Client(enforce_csrf_checks=True);verified_client(c,self.admin)
        self.assertEqual(c.post(reverse('request_sync')).status_code,403)
        self.assertEqual(c.get(reverse('request_sync')).status_code,405)
        c.get(reverse('catalog_admin'));token=c.cookies['plx_csrf'].value
        for _ in range(2): self.assertEqual(c.post(reverse('request_sync'),{'csrfmiddlewaretoken':token}).status_code,302)
        self.assertEqual(SyncJob.objects.count(),1)
    def test_search_and_detail(self):
        self.assertEqual(self.sync(FakePlex()).status,'success')
        self.client.force_login(self.reader)
        for params in ({'q':'ete'},{'actor':'elodie'},{'genre':'Comédie'},{'year':'2024','category':'films'}):
            r=self.client.get(reverse('catalogue'),params);self.assertContains(r,'Été 10');self.assertNotContains(r,'Anime démo')
        item=CatalogItem.objects.get(plex_key='20');r=self.client.get(reverse('catalog_detail',args=[item.pk]));self.assertContains(r,'Pilot')
        self.assertIn('no-store',r['Cache-Control'])
        item.active=False;item.save();self.assertEqual(self.client.get(reverse('catalog_detail',args=[item.pk])).status_code,404)
