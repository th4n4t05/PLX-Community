from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase, SimpleTestCase, override_settings, Client
from django.urls import reverse
from .community_config import selected_libraries, public_host, plex_url
from .plex_sync import section_map, snapshot, SyncError
from .test_catalog import FakePlex
from .tests import verified_client

class ConfigTests(SimpleTestCase):
    def test_validate(self):
        self.assertEqual(public_host('PLX.example.org'), 'plx.example.org')
        self.assertEqual(plex_url('https://plex.example.org:32400'), 'https://plex.example.org:32400')
        for value in ('*', 'https://example.org', 'example.org/path', 'example.org\n'):
            with self.assertRaises(ValueError): public_host(value)
        for env in ({}, {'PLX_LIBRARY_FILMS':'x'}, {'PLX_LIBRARY_FILMS':'1','PLX_LIBRARY_SERIES':'1'}):
            with self.assertRaises(ValueError): selected_libraries(env)
    @override_settings(PLX_TEST_LIBRARY_FIXTURES=False)
    def test_select_one_arbitrary_title(self):
        fake = FakePlex(); fake.dirs[0]['title']='Movies of any name'
        with patch.dict('os.environ', {'PLX_LIBRARY_FILMS':'1'}, clear=True):
            self.assertEqual(section_map(fake), {'films':'1'})
        with patch.dict('os.environ', {'PLX_LIBRARY_SERIES':'1'}, clear=True):
            with self.assertRaises(SyncError): section_map(fake)

    @override_settings(PLX_TEST_LIBRARY_FIXTURES=False)
    def test_multiple_libraries_same_category(self):
        fake = FakePlex()
        fake.data[('5',1)] = [dict(ratingKey='50',type='movie',title='Second collection')]
        with patch.dict('os.environ', {'PLX_LIBRARY_FILMS':'5,1'}, clear=True):
            self.assertEqual(section_map(fake), {'films':['1','5']})
            ident, sections, rows = snapshot(fake)
            self.assertEqual(sections, {'films':['1','5']})
            self.assertEqual(len(rows), 6)
            self.assertEqual(rows['50']['category'], 'films')
            self.assertEqual(rows['50']['section_key'], '5')

class DashboardTests(TestCase):
    def test_admin_only(self):
        User=get_user_model(); reader=User.objects.create_user('sample_reader'); admin=User.objects.create_superuser('sample_admin',password='Long!Sample-42')
        url=reverse('instance_dashboard')
        self.assertEqual(self.client.get(url).status_code,302)
        self.client.force_login(reader)
        self.assertEqual(self.client.get(url).status_code,403)
        c=Client(); verified_client(c,admin)
        r=c.get(url); self.assertContains(r,'Configuration et état de l’instance'); self.assertIn('no-store',r['Cache-Control'])
