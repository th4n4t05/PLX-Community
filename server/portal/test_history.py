from datetime import timedelta, datetime, timezone as utc
from unittest.mock import patch
from importlib import import_module
from django.apps import apps
from django.db import connection
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.contrib.auth import get_user_model
from .catalog_models import CatalogEvent, CatalogItem, CatalogState, SyncJob
from .plex_sync import run_job, SyncError
from .test_catalog import FakePlex
from .history_views import period_query


class HistoryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.reader=get_user_model().objects.create_user('history_reader',password='Strong!History-321')

    def sync(self, plex):
        job=SyncJob.objects.create(status='running',requested_by='test')
        run_job(job.pk,lambda:plex)
        job.refresh_from_db()
        return job

    def baseline(self):
        p=FakePlex()
        self.assertEqual(self.sync(p).status,'success')
        return p

    def test_initial_snapshot_only_reliable_recent_dates(self):
        p=FakePlex(); now=timezone.now()
        p.data[('1',1)][0]['addedAt']=int((now-timedelta(days=1)).timestamp())
        p.data[('1',1)][1]['addedAt']=int((now+timedelta(hours=1)).timestamp())
        self.assertEqual(self.sync(p).status,'success')
        e=CatalogEvent.objects.get();self.assertEqual(e.title,'Été 10');self.assertEqual(e.date_source,'baseline')
        self.assertEqual(self.sync(p).added,0);self.assertEqual(CatalogEvent.objects.count(),1)

    def test_v03_migration_seeds_only_recent_metadata(self):
        self.baseline();now=CatalogState.objects.get().last_success
        CatalogItem.objects.filter(plex_key='10').update(added_at=now-timedelta(days=2))
        CatalogItem.objects.filter(plex_key='11').update(added_at=now-timedelta(days=8))
        CatalogItem.objects.filter(plex_key='12').update(added_at=now-timedelta(days=1),active=False)
        class Editor: pass
        editor=Editor();editor.connection=connection
        import_module('portal.migrations.0005_catalog_history').seed_recent(apps,editor)
        self.assertEqual(list(CatalogEvent.objects.values_list('title','date_source')),[('Été 10','baseline')])

    def test_new_episode_is_not_new_series(self):
        p=self.baseline();p.data[('2',2)][0]['leafCount']=2
        p.data[('2',4)].append(dict(ratingKey='23',type='episode',title='Suite',parentRatingKey='21',parentIndex=1,index=2))
        self.assertEqual(self.sync(p).status,'success')
        e=CatalogEvent.objects.get();self.assertEqual((e.action,e.kind,e.root_title,e.episode_number,e.date_source),('added','episode','Série démo',2,'detected'))
        self.assertEqual(e.event_at,e.detected_at)

    def test_known_added_date_separate_from_detection(self):
        p=self.baseline();stamp=int((timezone.now()-timedelta(days=2)).timestamp())
        p.data[('1',1)].append(dict(ratingKey='99',type='movie',title='Nouveau',addedAt=stamp))
        self.assertEqual(self.sync(p).status,'success')
        e=CatalogEvent.objects.get();self.assertEqual(e.date_source,'plex');self.assertEqual(e.event_at.timestamp(),stamp);self.assertGreater(e.detected_at,e.event_at)

    def test_removal_return_and_rename_keep_history(self):
        p=self.baseline();row=p.data[('1',1)].pop(0)
        self.assertEqual(self.sync(p).status,'success')
        row['title']='Titre corrigé';p.data[('1',1)].append(row)
        self.assertEqual(self.sync(p).status,'success')
        self.assertEqual(self.sync(p).status,'success')
        events=list(CatalogEvent.objects.order_by('pk'))
        self.assertEqual([(e.action,e.title) for e in events],[('removed','Été 10'),('returned','Titre corrigé')])
        self.assertEqual(events[0].item_id,events[1].item_id)
        self.assertEqual(events[1].event_at,events[1].detected_at)

    def test_failures_do_not_emit_events(self):
        p=self.baseline();p.data[('1',1)]=p.data[('1',1)][2:]
        self.assertEqual(self.sync(p).status,'failed')
        job=SyncJob.objects.create(status='running',requested_by='test')
        def fail(): raise SyncError('Plex inaccessible.')
        run_job(job.pk,fail)
        self.assertFalse(CatalogEvent.objects.exists())
        self.assertEqual(CatalogItem.objects.filter(active=True).count(),12)

    def test_event_failure_rolls_back_catalogue(self):
        p=self.baseline();p.data[('1',1)].pop(0)
        before=CatalogState.objects.get().last_success
        with patch('portal.plex_sync.CatalogEvent.objects.bulk_create',side_effect=RuntimeError('test')):
            self.assertEqual(self.sync(p).status,'failed')
        self.assertTrue(CatalogItem.objects.get(plex_key='10').active)
        self.assertEqual(CatalogState.objects.get().last_success,before)
        self.assertFalse(CatalogEvent.objects.exists())

    def make_event(self, at, action='added', **kw):
        values=dict(item_id=1,action=action,category='films',kind='movie',title='Été démo',root_title='Été démo',search_text='ete demo',event_at=at,detected_at=at,date_source='detected')
        values.update(kw);return CatalogEvent.objects.create(**values)

    def test_rolling_boundaries_and_custom_paris_dates(self):
        now=datetime(2026,10,28,12,tzinfo=utc.utc)
        for age in [timedelta(days=7),timedelta(days=7,seconds=1),timedelta(days=14),timedelta(days=14,seconds=1),timedelta(seconds=-1)]:
            self.make_event(now-age)
        qs=CatalogEvent.objects.all()
        self.assertEqual(period_query(qs,'7','','',now)[0].count(),1)
        self.assertEqual(period_query(qs,'previous','','',now)[0].count(),2)
        self.make_event(datetime(2026,10,24,22,30,tzinfo=utc.utc)) # 25 Oct 00:30 Paris
        self.make_event(datetime(2026,10,25,22,30,tzinfo=utc.utc)) # 25 Oct 23:30 Paris
        self.make_event(datetime(2026,10,25,23,0,tzinfo=utc.utc)) # 26 Oct 00:00 Paris
        self.assertEqual(period_query(qs,'custom','2026-10-25','2026-10-25',now)[0].count(),2)
        self.assertTrue(period_query(qs,'custom','2026-10-26','2026-10-25',now)[1])

    def test_private_pages_and_filtering(self):
        now=timezone.now();self.make_event(now-timedelta(hours=1));self.make_event(now-timedelta(hours=2),'removed',category='anime',title='Autre titre',search_text='autre titre')
        for name in ('new_items','removed_items','history'):
            self.assertEqual(self.client.get(reverse(name)).status_code,302)
        self.client.force_login(self.reader)
        r=self.client.get(reverse('new_items'),{'q':'ÉTÉ','category':'films','kind':'movie'})
        self.assertContains(r,'Été démo');self.assertNotContains(r,'Autre titre');self.assertIn('no-store',r['Cache-Control'])
        self.assertContains(self.client.get(reverse('removed_items')),'Autre titre')
        r=self.client.get(reverse('history'),{'period':'all','action':'removed'});self.assertContains(r,'Autre titre');self.assertNotContains(r,'Été démo')
        self.assertContains(self.client.get(reverse('history'),{'period':'custom','start':'bad'}),'Indique deux dates valides')
        self.assertContains(self.client.get(reverse('home')),'1 ajouts / retours')

    def test_pagination_preserves_filters(self):
        now=timezone.now()
        for i in range(41): self.make_event(now-timedelta(seconds=i))
        self.client.force_login(self.reader)
        r=self.client.get(reverse('new_items'),{'q':'ete','page':2})
        self.assertEqual(r.context['page'].number,2);self.assertEqual(len(r.context['page'].object_list),1)
        self.assertContains(r,'q=ete&amp;page=1')
