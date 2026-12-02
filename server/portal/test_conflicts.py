from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from django.urls import reverse
from .catalog_models import CatalogItem, CatalogState, CatalogEvent, SyncJob
from .conflict_models import SyncConflict, CatalogPreference
from .models import AdminEvent
from .request_models import ContentRequest
from .plex_sync import run_job
from .test_catalog import FakePlex
from .tests import verified_client


class ConflictTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User=get_user_model()
        cls.admin=User.objects.create_superuser('conflict_admin',password='Long!Test-Conflict-123')
        cls.reader=User.objects.create_user('conflict_reader',password='Long!Test-Conflict-123')

    def sync(self,p):
        job=SyncJob.objects.create(status='running',requested_by='test')
        run_job(job.pk,lambda:p)
        job.refresh_from_db()
        return job

    def initial(self):
        p=FakePlex();p.data[('1',1)][0]['guid']='plex://movie/old'
        self.assertEqual(self.sync(p).status,'success')
        return p

    def changed(self,p, suffix='new'):
        raw=p.data[('1',1)][0]
        raw['guid']='plex://movie/'+suffix
        raw['Guid']=[{'id':'imdb://tt1211956'}]
        raw['title']='Évasion'
        return p

    def conflict(self):
        p=self.initial()
        self.move_movie(p)
        job=self.sync(p);self.assertEqual(job.status,'failed',job.message)
        return p,SyncConflict.objects.get(status='pending')

    def move_movie(self,p):
        row=p.data[('1',1)].pop(0)
        p.data[('3',1)].append(row)
        return row

    def decide(self,c,action='same',client=None,**overrides):
        if client is None:
            client=self.client;verified_client(client,self.admin)
        params={'decision':action,'confirm':'1','fingerprint':c.fingerprint};params.update(overrides)
        return client.post(reverse('sync_conflict_decide',args=[c.pk]),params)

    def multiple_ids(self):
        p=FakePlex()
        movie=p.data[('1',1)][0]
        movie.update(guid='plex://movie/stable', Guid=[{'id':'tmdb://10'}, {'id':'tvdb://334'}, {'id':'tvdb://134347'}])
        episode=p.data[('2',4)][0]
        episode.update(guid='plex://episode/stable', Guid=[{'id':'imdb://tt3108888'}, {'id':'imdb://tt3165012'}])
        self.assertEqual(self.sync(p).status,'success')
        return p

    def test_unchanged_multiple_provider_ids_repeat_without_conflict(self):
        p=self.multiple_ids()
        before={k:CatalogItem.objects.get(plex_key=k).pk for k in ('10','22')}
        for _ in range(3):
            job=self.sync(p);self.assertEqual(job.status,'success',job.message)
            self.assertEqual((job.added,job.removed),(0,0))
        self.assertFalse(SyncConflict.objects.exists())
        for k,pk in before.items(): self.assertEqual(CatalogItem.objects.get(plex_key=k).pk,pk)

    def test_reordered_multiple_ids_and_title_refresh(self):
        p=self.multiple_ids();r=p.data[('1',1)][0]
        r['Guid'].reverse()
        self.assertEqual(self.sync(p).status,'success')
        self.assertFalse(SyncConflict.objects.exists())
        r['title']='Titre actualisé'
        job=self.sync(p);self.assertEqual(job.status,'success',job.message)
        self.assertEqual(CatalogItem.objects.get(plex_key='10').title,'Titre actualisé')
        self.assertEqual(SyncConflict.objects.get().decision,'auto')

    def test_multiple_provider_ids_changed_with_stable_guid_accepted(self):
        p=self.multiple_ids();p.data[('1',1)][0]['Guid'][-1]['id']='tvdb://999'
        job=self.sync(p);self.assertEqual(job.status,'success',job.message)
        self.assertEqual(SyncConflict.objects.get().decision,'auto')
        self.assertIn('tvdb://999',CatalogItem.objects.get(plex_key='10').external_ids)

    def test_multiple_provider_ids_with_changed_guid_accepted(self):
        p=self.multiple_ids();p.data[('1',1)][0]['guid']='plex://movie/different'
        job=self.sync(p);self.assertEqual(job.status,'success',job.message)
        self.assertEqual(SyncConflict.objects.get().status,'applied')

    def test_old_false_positive_superseded_without_deleting_history(self):
        from unittest.mock import patch
        p=self.multiple_ids()
        # Reproduce the old false positive on precisely the unchanged movie.
        with patch('portal.conflicts.needs_review', side_effect=lambda a,b:a['plex_key']=='10'):
            self.assertEqual(self.sync(p).status,'failed')
            first=SyncConflict.objects.get(status='pending')
            self.decide(first)
            self.assertEqual(self.sync(p).status,'success')
            self.assertEqual(self.sync(p).status,'failed')
        pending=SyncConflict.objects.get(status='pending')
        job=self.sync(p);self.assertEqual(job.status,'success',job.message)
        self.assertEqual((job.added,job.removed),(0,0))
        first.refresh_from_db();pending.refresh_from_db()
        self.assertEqual(first.status,'applied');self.assertEqual(pending.status,'superseded')
        self.assertEqual(self.sync(p).status,'success')

    def test_multiple_provider_ids_structure_change_still_blocks(self):
        p=self.multiple_ids();p.data[('2',4)][0]['index']=2
        self.assertEqual(self.sync(p).status,'failed')
        self.assertFalse(SyncConflict.objects.get(status='pending').same_allowed)

    def test_guid_correction_with_shared_provider(self):
        p=self.initial();old=CatalogItem.objects.get(plex_key='10')
        p.data[('1',1)][0].update(guid='plex://movie/new',title='Ete 10')
        job=self.sync(p);self.assertEqual(job.status,'success',job.message)
        self.assertEqual((job.added,job.removed),(0,0))
        old.refresh_from_db();self.assertEqual(old.guid,'plex://movie/new')
        self.assertEqual(SyncConflict.objects.get().decision,'auto')

    def test_conflicting_provider_is_accepted_even_with_shared_other_id(self):
        p=self.initial();r=p.data[('1',1)][0]
        r['Guid'] += [{'id':'imdb://tt1'}]
        self.assertEqual(self.sync(p).status,'success')
        r['Guid'][-1]['id']='imdb://tt2';r['guid']='plex://movie/new'
        self.assertEqual(self.sync(p).status,'success')
        self.assertEqual(SyncConflict.objects.filter(decision='auto').count(),2)

    def test_same_guid_contradictory_external_id_accepted(self):
        p=self.initial();p.data[('1',1)][0]['Guid']=[{'id':'tmdb://999'}]
        self.assertEqual(self.sync(p).status,'success')
        self.assertEqual(SyncConflict.objects.get().decision,'auto')

    def test_structural_conflict_persists_and_catalog_unchanged(self):
        p=self.initial();state=CatalogState.objects.get(pk=1).last_success
        before=CatalogEvent.objects.count();old=CatalogItem.objects.get(plex_key='10')
        self.move_movie(p);self.assertEqual(self.sync(p).status,'failed');self.assertEqual(self.sync(p).status,'failed')
        c=SyncConflict.objects.get(status='pending');self.assertEqual(c.old_identity['guid'],old.guid)
        old.refresh_from_db();self.assertEqual(old.category,'films')
        self.assertEqual(CatalogEvent.objects.count(),before)
        self.assertEqual(CatalogState.objects.get(pk=1).last_success,state)

    def test_auto_correction_preserves_pk_and_verified_links(self):
        p=self.initial();old=CatalogItem.objects.get(plex_key='10')
        item=ContentRequest.objects.create(creator=self.reader,category='films',kind='movie',title='Été 10',normalized_title='ete 10',year=2024,status='available',linked_catalog=old)
        p.data[('1',1)][0].update(guid='plex://movie/new',title='Ete 10',Guid=[{'id':'tmdb://999'}])
        job=self.sync(p);self.assertEqual(job.status,'success',job.message);self.assertEqual((job.added,job.removed),(0,0))
        old.refresh_from_db();item.refresh_from_db()
        self.assertEqual(old.guid,'plex://movie/new');self.assertEqual(item.linked_catalog_id,old.pk)
        c=SyncConflict.objects.get();self.assertEqual(c.status,'applied');self.assertEqual(c.decision,'auto')
        self.assertEqual(self.sync(p).status,'success');self.assertEqual(SyncConflict.objects.count(),1)

    def test_auto_correction_detaches_uncertain_request_but_preserves_history(self):
        p=self.initial();old=CatalogItem.objects.get(plex_key='10')
        item=ContentRequest.objects.create(creator=self.reader,category='films',kind='movie',title='Été 10',normalized_title='ete 10',year=2024,status='available',linked_catalog=old,reference_url='https://www.themoviedb.org/movie/10')
        self.changed(p);p.data[('1',1)][0]['year']=2025
        job=self.sync(p);self.assertEqual(job.status,'success',job.message)
        item.refresh_from_db();self.assertIsNone(item.linked_catalog_id);self.assertEqual(item.status,'available')
        self.assertEqual(AdminEvent.objects.filter(action='Lien Plex à revérifier').count(),1)
        verified_client(self.client,self.admin)
        self.assertContains(self.client.get(reverse('request_admin_detail',args=[item.pk])), 'Le lien vers le catalogue a été retiré')
        self.assertEqual(self.sync(p).status,'success');self.assertEqual(AdminEvent.objects.filter(action='Lien Plex à revérifier').count(),1)

    def test_auto_correction_keeps_matching_explicit_reference(self):
        p=self.initial();old=CatalogItem.objects.get(plex_key='10')
        item=ContentRequest.objects.create(creator=self.reader,category='films',kind='movie',title='Ancien titre',normalized_title='ancien titre',status='available',linked_catalog=old,reference_url='https://www.themoviedb.org/movie/10')
        p.data[('1',1)][0].update(guid='plex://movie/new',title='Nouveau titre')
        self.assertEqual(self.sync(p).status,'success');item.refresh_from_db()
        self.assertEqual(item.linked_catalog_id,old.pk)

    def test_all_metadata_fields_change_without_review(self):
        p=self.initial();old=CatalogItem.objects.get(plex_key='10')
        r=p.data[('1',1)][0];r.update(title='Autre titre',year=1999,guid='plex://movie/new',Guid=[{'id':'imdb://tt123'},{'id':'tvdb://456'}],summary='Nouveau résumé')
        for _ in range(3):
            job=self.sync(p);self.assertEqual(job.status,'success',job.message);self.assertEqual((job.added,job.removed),(0,0))
        old.refresh_from_db();self.assertEqual(old.year,1999);self.assertEqual(old.summary,'Nouveau résumé');self.assertEqual(SyncConflict.objects.count(),1)

    def test_metadata_audit_not_published_when_structure_blocks(self):
        p=self.changed(self.initial());p.data[('2',4)][0]['index']=2
        self.assertEqual(self.sync(p).status,'failed');self.assertFalse(SyncConflict.objects.filter(decision='auto').exists())
        self.assertEqual(CatalogItem.objects.get(plex_key='10').guid,'plex://movie/old')

    def test_replacement_distinct_pk_preserves_history_and_link(self):
        p,c=self.conflict();old=CatalogItem.objects.get(plex_key='10')
        item=ContentRequest.objects.create(creator=self.reader,category='films',kind='movie',title='Test',normalized_title='test',status='available',linked_catalog=old)
        self.assertEqual(self.decide(c,'replace').status_code,302)
        job=self.sync(p);self.assertEqual(job.status,'success',job.message);self.assertEqual((job.added,job.removed),(1,1))
        new=CatalogItem.objects.get(plex_key='10');old.refresh_from_db();item.refresh_from_db()
        self.assertNotEqual(new.pk,old.pk);self.assertFalse(old.active);self.assertEqual(item.linked_catalog_id,old.pk)
        self.assertEqual(old.plex_key,f'retired:{old.pk}');self.assertEqual(old.title,'Été 10')
        self.assertTrue(CatalogEvent.objects.filter(item_id=old.pk,action='removed').exists())
        self.assertTrue(CatalogEvent.objects.filter(item_id=new.pk,action='added',date_source='detected').exists())
        self.assertEqual(self.sync(p).status,'success')

    def test_approval_stale_if_new_identity_changes(self):
        p,c=self.conflict();self.decide(c,'replace')
        p.data[('3',1)][-1]['guid']='plex://movie/newer';self.assertEqual(self.sync(p).status,'failed')
        c.refresh_from_db();self.assertEqual(c.status,'superseded')
        self.assertEqual(SyncConflict.objects.get(status='pending').new_identity['guid'],'plex://movie/newer')
        self.assertEqual(CatalogItem.objects.get(plex_key='10').guid,'plex://movie/old')

    def test_disappearing_conflict_becomes_obsolete(self):
        p,c=self.conflict();p=FakePlex();p.data[('1',1)][0]['guid']='plex://movie/old'
        self.assertEqual(self.sync(p).status,'success');c.refresh_from_db();self.assertEqual(c.status,'superseded')

    def test_mass_loss_not_bypassed_by_replacement(self):
        p,c=self.conflict();self.decide(c,'replace')
        p.data[('1',1)].pop(1)  # 1 real removal + 1 replacement / 5 => 40%
        job=self.sync(p);self.assertEqual(job.status,'failed');self.assertIn('30 %',job.message)
        self.assertEqual(CatalogItem.objects.filter(active=True).count(),12)
        c.refresh_from_db();self.assertEqual(c.status,'approved_replace')

    def test_structure_change_cannot_be_approved_as_same(self):
        p=self.initial();p.data[('2',4)][0]['index']=2
        self.assertEqual(self.sync(p).status,'failed');c=SyncConflict.objects.get(status='pending')
        self.assertFalse(c.same_allowed);self.assertEqual(self.decide(c).status_code,400)

    def test_multiple_structural_conflicts_keep_approved_decision(self):
        # Two structural changes in independent categories; both must be approved.
        p,c=self.conflict()
        p.data[('2',4)][0]['index']=2
        self.assertEqual(self.sync(p).status,'failed');a=SyncConflict.objects.get(plex_key='10');b=SyncConflict.objects.get(plex_key='22')
        self.decide(a,'replace');self.assertEqual(self.sync(p).status,'failed');a.refresh_from_db();self.assertEqual(a.status,'approved_replace')
        self.assertEqual(self.decide(b,'replace').status_code,302)
        # One episode out of one exceeds mass-loss limit even after approval.
        job=self.sync(p);self.assertEqual(job.status,'failed');self.assertIn('30 %',job.message)

    def test_show_replacement_retires_descendants(self):
        p=FakePlex()
        # 4 shows / seasons / episodes in same category; replacement of one is 25%.
        p.data[('2',2)][0]['guid']='plex://show/old'
        for i in range(3):
            key=100+i*3
            p.data[('2',2)].append(dict(ratingKey=str(key),type='show',title=f'Extra {i}',leafCount=1))
            p.data[('2',3)].append(dict(ratingKey=str(key+1),type='season',title='Saison',parentRatingKey=str(key),index=1))
            p.data[('2',4)].append(dict(ratingKey=str(key+2),type='episode',title='Episode',parentRatingKey=str(key+1),parentIndex=1,index=1))
        self.assertEqual(self.sync(p).status,'success');old={k:CatalogItem.objects.get(plex_key=k) for k in ('20','21','22')}
        for level in (2,3,4): p.data[('4',level)].append(p.data[('2',level)].pop(0))
        self.assertEqual(self.sync(p).status,'failed')
        c=SyncConflict.objects.get(status='pending');self.assertEqual(c.affected_count,3);self.decide(c,'replace')
        job=self.sync(p);self.assertEqual(job.status,'success',job.message);self.assertEqual((job.added,job.removed),(3,3))
        for k,obj in old.items():
            obj.refresh_from_db();self.assertFalse(obj.active);self.assertNotEqual(CatalogItem.objects.get(plex_key=k).pk,obj.pk)
        self.assertEqual(old['21'].parent_key,old['20'].plex_key);self.assertEqual(old['22'].parent_key,old['21'].plex_key)

    def test_pending_parent_covers_descendants_not_independent_movie(self):
        p=self.initial()
        for level in (2,3,4): p.data[('4',level)].append(p.data[('2',level)].pop(0))
        self.move_movie(p)
        # Keep the source library nonempty for snapshot validation.
        p.data[('2',2)].append(dict(ratingKey='100',type='show',title='Extra',leafCount=1))
        p.data[('2',3)].append(dict(ratingKey='101',type='season',title='Saison',parentRatingKey='100',index=1))
        p.data[('2',4)].append(dict(ratingKey='102',type='episode',title='Episode',parentRatingKey='101',parentIndex=1,index=1))
        job=self.sync(p);self.assertEqual(job.status,'failed',job.message)
        self.assertEqual(set(SyncConflict.objects.filter(status='pending').values_list('plex_key',flat=True)),{'10','20'})
        self.assertEqual(SyncConflict.objects.get(plex_key='20').affected_count,3)

    def test_parent_approval_stale_when_descendant_metadata_changes(self):
        p=self.initial()
        for level in (2,3,4): p.data[('4',level)].append(p.data[('2',level)].pop(0))
        p.data[('2',2)].append(dict(ratingKey='100',type='show',title='Extra',leafCount=1))
        p.data[('2',3)].append(dict(ratingKey='101',type='season',title='Saison',parentRatingKey='100',index=1))
        p.data[('2',4)].append(dict(ratingKey='102',type='episode',title='Episode',parentRatingKey='101',parentIndex=1,index=1))
        self.assertEqual(self.sync(p).status,'failed');c=SyncConflict.objects.get(status='pending')
        self.assertEqual(self.decide(c,'replace').status_code,302)
        p.data[('4',4)][-1]['title']='Nouvelle identité enfant'
        self.assertEqual(self.sync(p).status,'failed');c.refresh_from_db();self.assertEqual(c.status,'superseded')
        new=SyncConflict.objects.get(status='pending');self.assertEqual(new.plex_key,'20');self.assertEqual(new.affected_count,3)
        self.assertNotEqual(new.fingerprint,c.fingerprint)

    def test_admin_permissions_csrf_and_confirmation(self):
        p,c=self.conflict();url=reverse('sync_conflicts');decision=reverse('sync_conflict_decide',args=[c.pk])
        self.assertEqual(self.client.get(url).status_code,302)
        self.client.force_login(self.reader);self.assertEqual(self.client.get(url).status_code,403);self.assertEqual(self.decide(c,client=self.client).status_code,403)
        client=Client(enforce_csrf_checks=True);verified_client(client,self.admin)
        self.assertContains(client.get(url),'Été 10');self.assertEqual(client.get(decision).status_code,405)
        self.assertEqual(self.decide(c,client=client).status_code,403)
        csrf=client.cookies['plx_csrf'].value
        self.assertEqual(self.decide(c,client=client,csrfmiddlewaretoken=csrf,confirm='').status_code,400)
        self.assertEqual(self.decide(c,client=client,csrfmiddlewaretoken=csrf,fingerprint='x').status_code,400)
        self.assertEqual(self.decide(c,'replace',client=client,csrfmiddlewaretoken=csrf).status_code,302)

    def test_approval_can_be_withdrawn_and_busy_refused(self):
        p,c=self.conflict();self.decide(c,'replace');self.assertEqual(self.decide(c,'undo').status_code,302)
        c.refresh_from_db();self.assertEqual(c.status,'pending')
        SyncJob.objects.create(status='queued',requested_by='test')
        self.assertEqual(self.decide(c).status_code,400)


class PreferenceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User=get_user_model();cls.a=User.objects.create_user('pref_a');cls.b=User.objects.create_user('pref_b')
        p=FakePlex();job=SyncJob.objects.create(status='running',requested_by='test');run_job(job.pk,lambda:p)
        job.refresh_from_db();assert job.status=='success',job.message

    def test_defaults_and_allowed_sizes(self):
        self.client.force_login(self.a);url=reverse('catalogue');post=reverse('catalog_preferences')
        self.assertEqual(self.client.get(url).context['page'].paginator.per_page,40)
        for size in (10,20,40,50,100,150):
            self.assertEqual(self.client.post(post,{'page_size':size,'display':'grid'}).status_code,302)
            self.assertEqual(self.client.get(url).context['page'].paginator.per_page,size)

    def test_preferences_persist_and_isolated_per_account(self):
        self.client.force_login(self.a);self.client.post(reverse('catalog_preferences'),{'page_size':150,'display':'list'})
        self.client.logout();self.client.force_login(self.b)
        r=self.client.get(reverse('catalogue'));self.assertEqual(r.context['display'],'grid');self.assertEqual(r.context['page_size'],40)
        self.client.logout();self.client.force_login(self.a)
        r=self.client.get(reverse('catalogue'));self.assertEqual(r.context['display'],'list');self.assertEqual(r.context['page_size'],150)

    def test_filters_preserved_and_page_reset(self):
        self.client.force_login(self.a)
        r=self.client.post(reverse('catalog_preferences'),{'page_size':10,'display':'list','q':'Été','category':'films','year':'2024','sort':'year','page':99,'next':'https://invalid.example/'},follow=True)
        self.assertEqual(r.context['q'],'Été');self.assertEqual(r.context['category'],'films');self.assertEqual(r.context['sort'],'year')
        self.assertEqual(r.context['page'].number,1);self.assertEqual(r.context['page'].paginator.count,5)

    def test_invalid_values_and_csrf(self):
        c=Client(enforce_csrf_checks=True);url=reverse('catalog_preferences');c.force_login(self.a)
        self.assertEqual(c.get(url).status_code,405);self.assertEqual(c.post(url,{'page_size':10,'display':'list'}).status_code,403)
        r=c.get(reverse('catalogue'));token=c.cookies['plx_csrf'].value
        self.assertIn("script-src 'self'",r['Content-Security-Policy']);self.assertNotIn('unsafe-inline',r['Content-Security-Policy'])
        for size,display in ((999,'grid'),(0,'grid'),('bad','grid'),(20,'bad')):
            self.assertEqual(c.post(url,{'page_size':size,'display':display,'csrfmiddlewaretoken':token}).status_code,400)
        self.assertFalse(CatalogPreference.objects.exists())
        self.assertNotIn('script-src',c.get(reverse('home'))['Content-Security-Policy'])

    def test_legacy_get_view_does_not_modify_saved_preference(self):
        self.client.force_login(self.a);url=reverse('catalogue')
        self.assertEqual(self.client.get(url,{'view':'list'}).context['display'],'list')
        self.assertFalse(CatalogPreference.objects.exists())
        self.assertEqual(self.client.get(url).context['display'],'grid')

    def test_pagination_really_limits_results(self):
        from django.utils import timezone
        now=timezone.now()
        CatalogItem.objects.bulk_create([CatalogItem(plex_key=str(500+i),section_key='1',category='films',kind='movie',title=f'Extra {i}',sort_title=f'extra {i}',first_seen=now,last_seen=now) for i in range(22)])
        self.client.force_login(self.a);self.client.post(reverse('catalog_preferences'),{'page_size':10,'display':'grid'})
        a=self.client.get(reverse('catalogue')).context['page'];b=self.client.get(reverse('catalogue'),{'page':2}).context['page']
        self.assertEqual(len(a.object_list),10);self.assertEqual(len(b.object_list),10)
        self.assertFalse(set(x.pk for x in a.object_list)&set(x.pk for x in b.object_list))
        self.assertEqual(a.paginator.count,30)


class ConflictPosterTests(TestCase):
    def test_unresolved_identity_conflict_does_not_fetch_wrong_poster(self):
        import time
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from .posters import PosterCollector, cache_stats
        p=FakePlex();p.data[('1',1)][0]['thumb']='/library/metadata/10/thumb/123'
        def sync():
            job=SyncJob.objects.create(status='running',requested_by='test');run_job(job.pk,lambda:p)
            job.refresh_from_db();return job
        self.assertEqual(sync().status,'success')
        p.data[('3',1)].append(p.data[('1',1)].pop(0))
        self.assertEqual(sync().status,'failed')
        with TemporaryDirectory() as tmp, patch('portal.posters.ROOT',Path(tmp)), patch('portal.plex_sync.PlexClient',side_effect=AssertionError('No poster fetch for unresolved identity')):
            PosterCollector().batch(time.monotonic())
            self.assertEqual(cache_stats()['ready'],0)
