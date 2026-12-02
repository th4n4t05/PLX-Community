from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock
from django.contrib.auth import get_user_model
from django.test import TestCase, SimpleTestCase
from django.urls import reverse
from PIL import Image
from .catalog_models import CatalogItem, SyncJob
from .plex_sync import run_job
from .posters import safe_source, encode_image, filename, store, PosterCollector, cache_stats, MAX_BYTES
from .test_catalog import FakePlex


def jpeg():
    f=BytesIO();Image.new('RGB',(600,900),'#355678').save(f,'PNG');return f.getvalue()


class PosterEncodingTests(SimpleTestCase):
    def test_source_is_local_and_bound_to_rating_key(self):
        self.assertEqual(safe_source('10','/library/metadata/10/thumb/123'),'/library/metadata/10/thumb/123')
        for val in ('https://example.org/a','/library/metadata/11/thumb/123','/library/metadata/10/thumb/../123','/library/metadata/10/thumb/123?X-Plex-Token=test','//example.org/a',None):
            self.assertEqual(safe_source('10',val),'')
    def test_reencoded_and_resized(self):
        out=encode_image(jpeg())
        with Image.open(BytesIO(out)) as img:
            self.assertEqual(img.format,'JPEG');self.assertEqual(img.size,(320,480))
    def test_nonimage_and_oversized_rejected(self):
        for data in (b'<svg xmlns="http://www.w3.org/2000/svg"/>',b'x'*(MAX_BYTES+1)):
            with self.assertRaises((ValueError,OSError)): encode_image(data)


class PosterTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.reader=get_user_model().objects.create_user('poster_reader',password='Strong!Poster-321')
        p=FakePlex();p.data[('1',1)][0]['thumb']='/library/metadata/10/thumb/123'
        p.data[('1',1)][1]['thumb']='https://example.org/invalid'
        job=SyncJob.objects.create(status='running',requested_by='test');run_job(job.pk,lambda:p)
        job.refresh_from_db();assert job.status=='success',job.message
        cls.item=CatalogItem.objects.get(plex_key='10')
    def setUp(self):
        self.directory=TemporaryDirectory();self.addCleanup(self.directory.cleanup)
        self.root=Path(self.directory.name)
        patcher=patch('portal.posters.ROOT',self.root);patcher.start();self.addCleanup(patcher.stop)
    def test_sync_keeps_valid_source_only(self):
        self.assertEqual(self.item.poster_source,'/library/metadata/10/thumb/123')
        self.assertEqual(CatalogItem.objects.get(plex_key='11').poster_source,'')
    def test_anonymous_image_is_not_served(self):
        store(self.root,filename(self.item),encode_image(jpeg()))
        self.assertEqual(self.client.get(reverse('catalog_poster',args=[self.item.pk])).status_code,302)
    def test_authenticated_image_offline_and_private_headers(self):
        out=encode_image(jpeg());store(self.root,filename(self.item),out)
        self.client.force_login(self.reader)
        with patch('portal.plex_sync.PlexClient',side_effect=AssertionError('No Plex access from web')):
            r=self.client.get(reverse('catalog_poster',args=[self.item.pk]));self.assertEqual(r.status_code,200)
            self.assertEqual(r['Content-Type'],'image/jpeg');self.assertIn('no-store',r['Cache-Control']);self.assertIn('noindex',r['X-Robots-Tag']);self.assertEqual(b''.join(r.streaming_content),out);r.close()
    def test_missing_placeholder_and_inactive_refused(self):
        self.client.force_login(self.reader);url=reverse('catalog_poster',args=[self.item.pk])
        r=self.client.get(url);self.assertEqual(r['Content-Type'],'image/svg+xml')
        CatalogItem.objects.filter(pk=self.item.pk).update(active=False)
        self.assertEqual(self.client.get(url).status_code,404)
    def test_grid_list_and_filters(self):
        self.client.force_login(self.reader);url=reverse('catalogue')
        grid=self.client.get(url,{'q':'ete'});self.assertContains(grid,'poster-grid');self.assertContains(grid,reverse('catalog_poster',args=[self.item.pk]));self.assertNotContains(grid,'Anime démo')
        rows=self.client.get(url,{'q':'ete','view':'list'});self.assertNotContains(rows,'poster-grid');self.assertContains(rows,'Été 10');self.assertNotContains(rows,'Anime démo');self.assertContains(rows,'name="view" value="list"')
    def test_worker_collects_once_and_cache_survives_offline(self):
        worker=PosterCollector();fake=FakePlex()
        with patch('portal.plex_sync.PlexClient',return_value=fake),patch('portal.posters.download',return_value=encode_image(jpeg())) as fetch,patch('portal.posters.shutil.disk_usage',return_value=Mock(free=10**11)):
            import time
            worker.batch(time.monotonic());self.assertEqual(fetch.call_count,1)
            worker.batch(time.monotonic());self.assertEqual(fetch.call_count,1)
        self.assertTrue((self.root/filename(self.item)).is_file());self.assertEqual(cache_stats()['ready'],1)
        with patch('portal.plex_sync.PlexClient',side_effect=AssertionError('Cached; no network')):
            worker.batch(time.monotonic())
        self.assertEqual(cache_stats()['ready'],1)
    def test_poster_revision_replaces_cache_key(self):
        old=filename(self.item);self.item.poster_source='/library/metadata/10/thumb/456';self.assertNotEqual(old,filename(self.item))
