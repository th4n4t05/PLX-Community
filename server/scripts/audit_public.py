#!/usr/bin/env python3
"""Read-only anonymous checks for an explicitly supplied Community HTTPS host."""
import argparse
import re
import sys
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from portal.community_config import public_host

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

WEB_PATHS=('/', '/catalogue/', '/catalogue/1/affiche/', '/nouveautes/', '/suppressions/', '/historique/', '/demandes/', '/demandes/communaute/', '/notifications/', '/administration/', '/administration/instance/', '/compte/avatar/', '/avatars/bibliotheque/1/', '/avatars/personnel/1/', '/administration/avatars/', '/administration/android/', '/applications/', '/identite/logo.png', '/installation/manifest.webmanifest', '/installation/icone/180.png', '/installation/icone/192.png', '/installation/icone/512.png','/compte/','/catalogue/1/','/demandes/nouvelle/','/demandes/1/','/demandes/communaute/1/','/administration/comptes/creer/','/administration/comptes/1/modifier/','/administration/comptes/1/mot-de-passe/','/administration/catalogue/','/administration/catalogue/anomalies/','/administration/demandes/','/administration/demandes/1/','/administration/demandes/nettoyage/','/administration/demandes/rapprochements/','/administration/demandes/1/choisir-catalogue/','/administration/demandes/1/choisir-fusion/')
API_PATHS=('/api/v1/mobile/sync/','/api/v1/mobile/session/','/api/v1/mobile/session/sync/','/api/v1/mobile/release/','/api/v1/mobile/release/apk/','/api/v2/mobile/profile/','/api/v2/mobile/detail/1/','/api/v2/mobile/history/','/api/v2/mobile/requests/','/api/v2/mobile/notices/','/api/v2/mobile/avatars/','/api/v2/mobile/requests/1/')


def require(condition, message):
    if not condition: raise ValueError(message)


def private_headers(headers):
    cache = {token.strip().lower() for token in headers.get('Cache-Control','').split(',')}
    robots = {token.strip().lower() for token in headers.get('X-Robots-Tag','').split(',')}
    require('no-store' in cache and 'private' in cache and 'public' not in cache,'Private no-store cache policy absent or contradictory')
    require('noindex' in robots,'X-Robots-Tag noindex absent')
    require(headers.get('Age') is None,'Age header indicates possible caching')
    cf=headers.get('CF-Cache-Status')
    if cf is not None: require(cf.upper() in ('DYNAMIC','BYPASS'),'Cloudflare cache not explicitly bypassed')
    hsts = headers.get('Strict-Transport-Security','')
    ages = re.findall(r'(?:^|;)\s*max-age\s*=\s*(\d+)\s*(?=;|$)', hsts, re.IGNORECASE)
    require(len(ages)==1 and int(ages[0])>0,'Positive HSTS max-age absent or ambiguous')
    require(headers.get('X-Frame-Options')=='DENY','X-Frame-Options absent')
    require(headers.get('X-Content-Type-Options')=='nosniff','nosniff absent')


def audit(host, request):
    code,headers,_=request('/login/','http')
    require(code in (301,302,307,308),'HTTP redirect absent')
    loc=urlsplit(headers.get('Location',''))
    require(loc.scheme=='https' and loc.netloc==host and loc.path=='/login/','Unexpected HTTPS redirect')
    code,h,body=request('/login/')
    require(code==200,'HTTPS login unavailable');private_headers(h)
    require("frame-ancestors 'none'" in h.get('Content-Security-Policy',''),'CSP absent')
    cookies=SimpleCookie()
    for value in h.get_all('Set-Cookie',[]): cookies.load(value)
    require('plx_csrf' in cookies and cookies['plx_csrf']['secure'] and cookies['plx_csrf']['httponly'] and cookies['plx_csrf']['samesite'].lower()=='lax','CSRF cookie protection missing')
    require(b'<title>Connexion</title>' in body and b'PLX' not in body and b'Plex' not in body,'Login no longer neutral')
    print('HTTPS redirect, valid TLS, login protections: OK')
    for path in WEB_PATHS:
        code,h,_=request(path);private_headers(h)
        loc=urlsplit(h.get('Location',''))
        require(code in (301,302,303,307,308) and loc.path=='/login/' and loc.netloc in ('',host) and loc.scheme in ('','https'),path+' unexpectedly accessible or incorrect redirect')
    print(f'{len(WEB_PATHS)} private web routes: anonymous access refused')
    for path in API_PATHS:
        code,h,_=request(path);private_headers(h)
        require(code==401,path+' unexpectedly accessible')
    print(f'{len(API_PATHS)} private API routes: anonymous access refused')
    print('Read-only checks passed; this is not a penetration test or authenticated acceptance test.')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('host');args=p.parse_args()
    try:
        host=public_host(args.host); opener=build_opener(NoRedirect())
        def request(path,scheme='https'):
            req=Request(f'{scheme}://{host}{path}',headers={'User-Agent':'PLX-Community-Preflight'})
            try:r=opener.open(req,timeout=10)
            except HTTPError as exc:r=exc
            with r:return r.status,r.headers,r.read(256*1024)
        audit(host,request)
    except (ValueError,URLError,OSError) as exc:
        p.exit(1,'Public audit failed: '+str(exc)+'\n')

if __name__=='__main__':main()
