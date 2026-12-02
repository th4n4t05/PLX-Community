"""Private bounded local poster cache. Only the sync worker talks to Plex."""
import hashlib
import io
import logging
import os
import re
import shutil
import tempfile
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request
from urllib.error import HTTPError
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET
from PIL import Image, ImageOps
from .catalog_models import CatalogItem, CatalogState

ROOT = Path('/data/posters')
MAX_BYTES = 2 * 1024 * 1024
MAX_FILE = 256 * 1024
MAX_CACHE = 512 * 1024 * 1024
MIN_FREE = 2 * 1024 * 1024 * 1024
PLACEHOLDER = b'<svg xmlns="http://www.w3.org/2000/svg" width="320" height="480" viewBox="0 0 320 480"><rect width="320" height="480" fill="#172330"/><rect x="72" y="157" width="176" height="126" rx="14" fill="none" stroke="#52706f" stroke-width="4"/><path d="M72 195H248M105 157l25 38m45-38 25 38" stroke="#52706f" stroke-width="4"/><path d="M145 215l39 24-39 24z" fill="#80c5b6"/><text x="160" y="330" text-anchor="middle" fill="#a5b9c2" font-family="sans-serif" font-size="16">Affiche indisponible</text></svg>'


def safe_source(key, value):
    if not isinstance(value,str) or not re.fullmatch(r'[0-9]{1,40}',str(key)):
        return ''
    return value if re.fullmatch(r'/library/metadata/'+str(key)+r'/thumb(?:/[0-9]{1,20})?',value) else ''


def filename(item):
    source = safe_source(item.plex_key,item.poster_source)
    if not source:
        return None
    digest=hashlib.sha256((str(item.plex_key)+'\0'+item.guid+'\0'+source).encode()).hexdigest()[:24]
    return f'{item.pk}-{digest}.jpg'


def encode_image(data):
    if not data or len(data)>MAX_BYTES:
        raise ValueError('Image hors limite')
    with Image.open(io.BytesIO(data),formats=['JPEG','PNG','WEBP']) as image:
        if image.width*image.height>4_000_000 or min(image.size)<1:
            raise ValueError('Dimensions hors limite')
        image=ImageOps.exif_transpose(image).convert('RGB')
        image.thumbnail((320,480),Image.Resampling.LANCZOS)
        out=io.BytesIO(); image.save(out,format='JPEG',quality=82,optimize=True)
        result=out.getvalue()
        if len(result)>MAX_FILE:
            raise ValueError('Image encodée hors limite')
        return result


def download(client,item):
    source=safe_source(item.plex_key,item.poster_source)
    if not source:
        raise ValueError('Source invalide')
    url=client.base+'/photo/:/transcode?'+urlencode({'url':source,'width':320,'height':480,'minSize':1,'format':'jpg'})
    req=Request(url,headers={'Accept':'image/jpeg,image/png,image/webp','X-Plex-Token':client.token,'X-Plex-Client-Identifier':'plx-private-catalogue'})
    with client.opener.open(req,timeout=5) as response:
        if response.headers.get_content_type() not in ('image/jpeg','image/png','image/webp'):
            raise ValueError('Type image inattendu')
        data=response.read(MAX_BYTES+1)
    return encode_image(data)


def store(root,name,data):
    # Same-directory atomic publication; browsers never see a partial JPEG.
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=root,prefix='.poster-',delete=False) as stream:
            tmp=Path(stream.name);stream.write(data);stream.flush()
        os.replace(tmp,root/name)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


@require_GET
def poster_view(request,pk):
    # LoginRequiredMiddleware and AccountSecurityMiddleware also apply to this route.
    item=get_object_or_404(CatalogItem,pk=pk,active=True,kind__in=['movie','show'])
    name=filename(item)
    if name:
        try:
            return FileResponse((ROOT/name).open('rb'),content_type='image/jpeg')
        except OSError:
            pass
    return HttpResponse(PLACEHOLDER,content_type='image/svg+xml')


def cache_stats():
    items=CatalogItem.objects.filter(active=True,kind__in=['movie','show']).only('pk','plex_key','guid','poster_source')
    total=eligible=ready=0
    for item in items:
        total+=1
        name=filename(item)
        if name:
            eligible+=1
            if (ROOT/name).is_file():
                ready+=1
    return dict(total=total,eligible=eligible,ready=ready,pending=eligible-ready,unavailable=total-eligible)


class PosterCollector:
    """Best effort batches, outside catalogue transactions, never block sync for long.

    Missing/error posters retry after one hour. A network or auth failure pauses all
    fetching for 5 minutes; valid local files remain usable. A source revision
    change gets a new filename; the old cache entry is removed on the next batch.
    """
    def __init__(self):
        self.next_tick=0
        self.retry={}

    def tick(self):
        now=time.monotonic()
        if now<self.next_tick:
            return
        self.next_tick=now+10
        try:
            self.batch(now)
        except Exception:
            # Fixed message only: no token, URL or remote response in logs.
            logging.getLogger(__name__).warning('Collecte affiches différée ; catalogue inchangé.')
            self.next_tick=time.monotonic()+300

    def batch(self,now):
        from .plex_sync import PlexClient, machine
        state=CatalogState.objects.filter(pk=1).first()
        if not state:
            return
        items=CatalogItem.objects.filter(active=True,kind__in=['movie','show']).exclude(poster_source='').only('pk','plex_key','guid','poster_source').order_by('pk')
        wanted={name:item for item in items if (name:=filename(item))}
        ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
        # Only the sync worker writes this private directory.
        existing=set(); total=0
        for file in ROOT.iterdir():
            if not file.is_file() or file.is_symlink():
                continue
            if re.fullmatch(r'[0-9]+-[0-9a-f]{24}\.jpg',file.name):
                if file.name not in wanted:
                    file.unlink(missing_ok=True)
                else:
                    existing.add(file.name);total+=file.stat().st_size
            elif file.name.startswith('.poster-'):
                file.unlink(missing_ok=True)
        self.retry={k:v for k,v in self.retry.items() if k in wanted and v>now}
        from .conflict_models import SyncConflict
        from .conflicts import LIVE
        blocked = set(SyncConflict.objects.filter(status__in=LIVE).values_list('plex_key',flat=True))
        missing=[(name,item) for name,item in wanted.items() if name not in existing and name not in self.retry and item.plex_key not in blocked]
        if not missing:
            self.next_tick=now+60
            return
        if total+MAX_FILE>MAX_CACHE or shutil.disk_usage(ROOT).free<MIN_FREE+MAX_FILE:
            self.next_tick=now+300
            return
        client=PlexClient()
        if machine(client)!=state.server_id:
            self.next_tick=now+300
            return
        for name,item in missing[:40]:
            if time.monotonic()-now>15 or total+MAX_FILE>MAX_CACHE or shutil.disk_usage(ROOT).free<MIN_FREE+MAX_FILE:
                break
            try:
                data=download(client,item);store(ROOT,name,data);total+=len(data)
            except HTTPError as exc:
                if exc.code in (401,403) or exc.code>=500:
                    self.next_tick=time.monotonic()+300;break
                self.retry[name]=now+3600
            except (ValueError,Image.DecompressionBombError):
                self.retry[name]=now+3600
            except OSError:
                # Network error, local disk error or malformed image; retry later.
                self.retry[name]=now+3600
                self.next_tick=time.monotonic()+300;break
