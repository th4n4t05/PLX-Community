import contextlib
import io
from email.message import Message
import unittest
from audit_public import audit, private_headers, WEB_PATHS

HOST='plx.example.org'
def headers():
    h=Message()
    for k,v in {'Cache-Control':'private, no-store','X-Robots-Tag':'noindex','Strict-Transport-Security':'max-age=86400','X-Frame-Options':'DENY','X-Content-Type-Options':'nosniff','Content-Security-Policy':"frame-ancestors 'none'",'Set-Cookie':'plx_csrf=fixture; Secure; HttpOnly; SameSite=Lax'}.items():h[k]=v
    return h

def fake(path,scheme='https'):
    h=headers()
    if scheme=='http':h['Location']='https://'+HOST+'/login/';return 301,h,b''
    if path=='/login/':return 200,h,b'<title>Connexion</title>'
    if path in WEB_PATHS:h['Location']='/login/?next=/';return 302,h,b''
    return 401,h,b''

class PublicAuditTests(unittest.TestCase):
    def test_generic_proxy(self):
        with contextlib.redirect_stdout(io.StringIO()):audit(HOST,fake)
    def test_cached_response(self):
        for k,v in [('Age','10'),('CF-Cache-Status','HIT')]:
            h=headers();h[k]=v
            with self.assertRaises(ValueError):private_headers(h)
    def test_weak_or_contradictory_security_headers(self):
        for key,value in (
            ('Cache-Control','private, no-store-other'),
            ('Cache-Control','private, no-store, public'),
            ('Cache-Control','no-store'),
            ('X-Robots-Tag','noindex-other'),
            ('Strict-Transport-Security','max-age=0'),
            ('Strict-Transport-Security','max-age=86400; max-age=0'),
        ):
            with self.subTest(key=key,value=value):
                h=headers()
                h.replace_header(key,value)
                with self.assertRaises(ValueError):private_headers(h)
    def test_redirect_to_other_host(self):
        def request(path,scheme='https'):
            code,h,b=fake(path,scheme)
            if path=='/catalogue/':h.replace_header('Location','https://other.example.org/login/')
            return code,h,b
        with contextlib.redirect_stdout(io.StringIO()),self.assertRaises(ValueError):audit(HOST,request)
    def test_api_leak(self):
        def request(path,scheme='https'):
            code,h,b=fake(path,scheme)
            if path=='/api/v2/mobile/profile/':code=200
            return code,h,b
        with contextlib.redirect_stdout(io.StringIO()),self.assertRaises(ValueError):audit(HOST,request)

if __name__=='__main__':unittest.main()
