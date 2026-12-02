import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from portal.community_config import selected_libraries, public_host, plex_url, timezone_name

class ConfigTest(unittest.TestCase):
    def test_select_one(self): self.assertEqual(selected_libraries({'PLX_LIBRARY_FILMS':'3'}),{'films':'3'})
    def test_two(self): self.assertEqual(selected_libraries({'PLX_LIBRARY_ANIME':'7','PLX_LIBRARY_SERIES':'8'}),{'anime':'7','series':'8'})
    def test_multiple_per_category(self):
        self.assertEqual(selected_libraries({'PLX_LIBRARY_FILMS':'5,2','PLX_LIBRARY_SERIES':'8'}),{'films':['2','5'],'series':'8'})
    def test_multiple_duplicates_and_limit(self):
        for env in ({'PLX_LIBRARY_FILMS':'2,2'},{'PLX_LIBRARY_FILMS':'2,5','PLX_LIBRARY_ANIME':'5'},{'PLX_LIBRARY_FILMS':'2,'},{'PLX_LIBRARY_FILMS':','.join(map(str,range(1,42)))}):
            with self.assertRaises(ValueError): selected_libraries(env)
    def test_empty(self):
        with self.assertRaises(ValueError): selected_libraries({})
    def test_duplicate(self):
        with self.assertRaises(ValueError): selected_libraries({'PLX_LIBRARY_FILMS':'3','PLX_LIBRARY_ANIME':'3'})
    def test_injection(self):
        for v in ('1;2','../2','1\n','foo'):
            with self.assertRaises(ValueError): selected_libraries({'PLX_LIBRARY_FILMS':v})
    def test_host(self): self.assertEqual(public_host('PLX.Example.org'),'plx.example.org')
    def test_bad_host(self):
        for v in ('*','https://example.org','a.example.org/path','a.example.org:443','example.org\n','a..org','127.0.0.1'):
            with self.assertRaises(ValueError): public_host(v)
    def test_plex_origin(self):
        for v in ('https://plex.example.org:32400','http://[::1]:32400','http://plex:32400'):
            self.assertEqual(plex_url(v),v)
    def test_bad_origin(self):
        for v in ('file:///etc/passwd','https://user:pass@example.org','https://example.org/path','http://plex:99999','http://plex?token=x','http://plex\n'):
            with self.assertRaises(ValueError): plex_url(v)
    def test_timezone(self): self.assertEqual(timezone_name('UTC'),'UTC')
    def test_bad_timezone(self):
        with self.assertRaises(ValueError): timezone_name('../secret')

if __name__ == '__main__': unittest.main()
