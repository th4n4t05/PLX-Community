from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from .tests import verified_client
from .test_catalog import FakePlex
from .catalog_models import CatalogItem, CatalogState, SyncJob, CatalogEvent
from .request_models import ContentRequest, RequestVote, RequestEvent, RequestNote
from .automation_models import Notification, SyncSchedule
from .automation import claim_job, reconcile, schedule
from .models import AdminEvent
from .plex_sync import run_job


class AutomationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        U=get_user_model()
        cls.a=U.objects.create_user('auto_a')
        cls.b=U.objects.create_user('auto_b')
        cls.admin=U.objects.create_superuser('auto_admin',password='Long!Automation-456')

    def setUp(self):
        self.client.force_login(self.a)
        self.bclient=Client();self.bclient.force_login(self.b)
        self.aclient=Client();verified_client(self.aclient,self.admin)

    def item(self,title='Été 10',**kwargs):
        data=dict(creator=self.a,category='films',kind='movie',title=title,normalized_title=title.lower(),year=2024)
        data.update(kwargs)
        item=ContentRequest.objects.create(**data)
        RequestVote.objects.create(request=item,user=self.a)
        RequestEvent.objects.create(request=item,actor=self.a,status=item.status)
        return item

    def sync(self, factory=FakePlex):
        job=SyncJob.objects.create(status='running',requested_by='test')
        run_job(job.pk,factory);job.refresh_from_db();return job

    def test_scheduler_due_no_duplicate_and_no_retry_storm(self):
        now=timezone.now();job=claim_job(now);self.assertIsNotNone(job)
        self.assertIsNone(claim_job(now))
        job.status='failed';job.finished_at=now;job.save()
        self.assertIsNone(claim_job(now+timedelta(minutes=59)))
        self.assertIsNotNone(claim_job(now+timedelta(minutes=60)))
        self.assertEqual(SyncJob.objects.count(),2)

    def test_scheduler_disabled_manual_still_works(self):
        cfg=schedule();cfg.enabled=False;cfg.save()
        self.assertIsNone(claim_job())
        job=SyncJob.objects.create(requested_by='manual')
        self.assertEqual(claim_job().pk,job.pk)

    def test_schedule_permission_and_validation(self):
        url=reverse('configure_schedule')
        self.assertEqual(self.client.post(url,{'interval':30,'enabled':'1'}).status_code,403)
        self.assertEqual(self.aclient.post(url,{'interval':1}).status_code,400)
        self.assertEqual(self.aclient.post(url,{'interval':30}).status_code,302)
        cfg=SyncSchedule.objects.get(pk=1);self.assertFalse(cfg.enabled);self.assertEqual(cfg.interval_minutes,30)

    def test_success_auto_satisfaction_and_no_duplicates(self):
        item=self.item();RequestVote.objects.create(request=item,user=self.b)
        self.assertEqual(self.sync().status,'success')
        item.refresh_from_db();self.assertEqual(item.status,'available');self.assertEqual(item.linked_catalog.plex_key,'10')
        self.assertIsNone(item.events.first().actor_id);self.assertEqual(Notification.objects.count(),2)
        self.assertEqual(self.sync().status,'success');self.assertEqual(Notification.objects.count(),2)
        self.assertEqual(item.events.count(),2)

    def test_uncertain_year_and_complete_series_not_automated(self):
        items=[self.item(year=None),self.item(year=2023),self.item('Série démo',category='series',kind='show',year=None),self.item('Série démo',category='series',kind='season',season_number=1,year=None)]
        self.assertEqual(self.sync().status,'success')
        for item in items:
            item.refresh_from_db();self.assertEqual(item.status,'pending')
        self.assertContains(self.aclient.get(reverse('review_matches')),'Série démo')

    def test_exact_reference_id_without_year(self):
        item=self.item('Autre traduction',year=None,reference_url='https://www.themoviedb.org/movie/10-example')
        self.assertEqual(self.sync().status,'success');item.refresh_from_db();self.assertEqual(item.status,'available')

    def test_explicit_reference_conflict_no_auto(self):
        item=self.item(reference_url='https://www.themoviedb.org/movie/999999')
        self.assertEqual(self.sync().status,'success');item.refresh_from_db();self.assertEqual(item.status,'pending')

    def test_failed_sync_does_not_satisfy(self):
        item=self.item()
        def fail(): raise RuntimeError('test')
        self.assertEqual(self.sync(fail).status,'failed');item.refresh_from_db();self.assertEqual(item.status,'pending');self.assertFalse(Notification.objects.exists())

    def test_notification_privacy_and_read(self):
        item=self.item();url=reverse('request_admin_action',args=[item.pk])
        RequestVote.objects.create(request=item,user=self.b)
        self.aclient.post(url,dict(action='note',scope='private',recipient=self.a.pk,text='SECRET_PRIVATE'))
        self.aclient.post(url,dict(action='note',scope='admin',text='SECRET_ADMIN'))
        n=Notification.objects.get();self.assertEqual(n.recipient_id,self.a.pk)
        self.assertContains(self.client.get(reverse('notifications')),item.title)
        self.assertNotContains(self.bclient.get(reverse('notifications')),item.title)
        self.assertEqual(self.bclient.post(reverse('read_notification'),{'id':n.pk}).status_code,404)
        self.assertEqual(self.client.post(reverse('read_notification'),{'id':n.pk}).status_code,302)
        n.refresh_from_db();self.assertIsNotNone(n.read_at)

    def test_purge_all_terminal_only_and_dependants(self):
        keep=[self.item('Keep '+s,status=s) for s in ('pending','accepted','processing')]
        doomed=[self.item('Delete '+s,status=s) for s in ('available','refused','cancelled')]
        doomed[2].merged_into=doomed[0];doomed[2].save()
        RequestNote.objects.create(request=doomed[0],author=self.admin,scope='admin',text='note')
        Notification.objects.create(request=doomed[0],recipient=self.a,text='notice')
        self.assertEqual(self.sync().status,'success');catalog_count=CatalogItem.objects.count();history_count=CatalogEvent.objects.count()
        url=reverse('purge_requests');preview=self.aclient.get(url);self.assertEqual(preview.context['total'],3)
        self.assertEqual(self.aclient.post(url,{'token':preview.context['token'],'confirm':'1'}).status_code,200)
        self.assertEqual(set(ContentRequest.objects.values_list('pk',flat=True)),{i.pk for i in keep})
        self.assertEqual(RequestVote.objects.count(),3);self.assertEqual(RequestEvent.objects.count(),3)
        self.assertFalse(RequestNote.objects.exists());self.assertFalse(Notification.objects.exists())
        self.assertEqual(CatalogItem.objects.count(),catalog_count);self.assertEqual(CatalogEvent.objects.count(),history_count)
        self.assertTrue(AdminEvent.objects.filter(action='Nettoyage demandes : 3').exists())

    def test_purge_permissions_confirmation_and_stale_preview(self):
        item=self.item(status='available');url=reverse('purge_requests')
        self.assertEqual(self.client.get(url).status_code,403)
        self.assertEqual(self.client.post(url,{'confirm':'1'}).status_code,403)
        preview=self.aclient.get(url);token=preview.context['token']
        self.assertEqual(self.aclient.post(url,{'token':token}).status_code,400)
        self.item('New terminal',status='cancelled')
        self.assertEqual(self.aclient.post(url,{'token':token,'confirm':'1'}).status_code,400)
        self.assertEqual(ContentRequest.objects.count(),2)
        self.assertTrue(ContentRequest.objects.filter(pk=item.pk).exists())

    def test_picker_admin_only_and_search(self):
        item=self.item('Unknown')
        self.assertEqual(self.sync().status,'success')
        url=reverse('catalog_picker',args=[item.pk])
        self.assertEqual(self.client.get(url).status_code,403)
        self.assertContains(self.aclient.get(url,{'q':'été 10'}),'Été 10')
        other=self.item('Other')
        url=reverse('merge_picker',args=[item.pk])
        self.assertContains(self.aclient.get(url,{'q':'Other'}),other.title)

    def test_public_note_and_status_notify_interested_only(self):
        item=self.item();RequestVote.objects.create(request=item,user=self.b,active=False)
        url=reverse('request_admin_action',args=[item.pk])
        self.aclient.post(url,{'action':'note','scope':'public','text':'Message public'})
        self.aclient.post(url,{'action':'status','status':'accepted'})
        self.assertEqual(Notification.objects.filter(recipient=self.a).count(),2)
        self.assertFalse(Notification.objects.filter(recipient=self.b).exists())
        self.client.post(reverse('read_notification'),{'all':'1'})
        self.assertFalse(Notification.objects.filter(read_at__isnull=True).exists())

    def test_episode_matching_requires_exact_identity_and_numbers(self):
        item=self.item('Série démo',category='series',kind='episode',season_number=1,episode_number=1,year=2024)
        missing=self.item('Série démo',category='series',kind='episode',season_number=1,episode_number=2,year=2024)
        plex=FakePlex();plex.data[('2',2)][0]['year']=2024
        self.assertEqual(self.sync(lambda:plex).status,'success')
        item.refresh_from_db();missing.refresh_from_db()
        self.assertEqual(item.status,'available');self.assertEqual(missing.status,'pending')
        self.assertEqual(item.linked_catalog.plex_key,'20')

    def test_ambiguous_movies_not_automated(self):
        item=self.item()
        plex=FakePlex();plex.data[('1',1)][1]['title']='Été 10'
        self.assertEqual(self.sync(lambda:plex).status,'success');item.refresh_from_db();self.assertEqual(item.status,'pending')

    def test_purge_merged_source_preserves_active_target(self):
        target=self.item('Active target')
        source=self.item('Merged source',status='cancelled',merged_into=target)
        RequestVote.objects.create(request=target,user=self.b)
        url=reverse('purge_requests');preview=self.aclient.get(url)
        self.assertEqual(self.aclient.post(url,{'token':preview.context['token'],'confirm':'1'}).status_code,200)
        self.assertFalse(ContentRequest.objects.filter(pk=source.pk).exists())
        self.assertEqual(target.votes.count(),2)
        self.assertEqual(target.events.count(),1)

    def test_persisted_diagnostics_and_notifications_translate_on_display(self):
        message = 'Plex inaccessible ou délai réseau dépassé.'
        job = SyncJob.objects.create(status='failed', requested_by='test', message=message)
        item = self.item()
        notice = Notification.objects.create(recipient=self.a, request=item, text='Nouveau statut : Disponible')
        for language, diagnostic, notification, frequency in (
            ('fr', message, 'Nouveau statut : Disponible', 'Fréquence : de 15 à 1440 minutes.'),
            ('en', 'Plex is unreachable or the network request timed out.', 'New status: Available', 'Frequency: 15 to 1440 minutes.'),
        ):
            with self.subTest(language=language):
                self.aclient.cookies['plx_language'] = language
                self.client.cookies['plx_language'] = language
                self.assertContains(self.aclient.get(reverse('catalog_admin')), diagnostic)
                self.assertContains(self.client.get(reverse('notifications')), notification)
                self.assertContains(self.aclient.post(reverse('configure_schedule'), {'interval': 1}), frequency, status_code=400)
                job.refresh_from_db()
                notice.refresh_from_db()
                self.assertEqual(job.message, message)
                self.assertEqual(notice.text, 'Nouveau statut : Disponible')
