"""Session-authenticated Android endpoints. All write operations use the existing web CSRF/MFA gates."""
import hashlib
import json
import os
import re
import tempfile
import zipfile
import fcntl
from pathlib import Path
from django.contrib.auth.decorators import login_not_required
from django.db import transaction
from django.http import FileResponse, JsonResponse, Http404
from django.shortcuts import render, redirect
from django.views.decorators.http import require_GET, require_http_methods
from django.conf import settings
from . import mobile
from .accounts import security, admin_verified, current_admin, audit
from .automation_models import Notification
from .catalog_models import CatalogEvent
from .request_models import ContentRequest
from .errors import forbidden
from .mobile_models import MobileState

MAX_APK = 30 * 1024 * 1024

def root():
    return Path(settings.DATABASES['default']['NAME']).parent / 'android-releases'

def eligible(request):
    u = request.user
    if not u.is_authenticated or not u.is_active or not u.has_usable_password():
        return False
    s = security(u)
    if s and (s.must_change_password or s.security_blocked): return False
    if request.session.get('plx_generation',0) != (s.generation if s else 0): return False
    return not u.is_superuser or admin_verified(request,s)

def ready(request):
    if not eligible(request): return mobile.error('unauthorized',401)
    if not MobileState.objects.filter(pk=1,enabled=True).exists(): return mobile.error('mobile_disabled',503)
    return None

@login_not_required
@require_GET
@transaction.atomic
def session_info(request):
    err=ready(request)
    if err is not None: return err
    u=request.user
    notices=Notification.objects.filter(recipient=u,read_at__isnull=True)
    pending=ContentRequest.objects.filter(status='pending') if u.is_superuser else ContentRequest.objects.none()
    return JsonResponse({'api':1,'user_id':u.pk,'username':u.username,'admin':u.is_superuser,
        'unread':notices.count(),'notice_latest':notices.order_by('-pk').values_list('pk',flat=True).first() or 0,
        'new_latest':CatalogEvent.objects.filter(action__in=['added','returned']).order_by('-pk').values_list('pk',flat=True).first() or 0,
        'pending':pending.count(),'pending_latest':pending.order_by('-pk').values_list('pk',flat=True).first() or 0})

@login_not_required
@require_GET
@transaction.atomic
def session_sync(request):
    err=ready(request)
    if err is not None: return err
    return mobile.sync_response(request)

def manifest():
    try:
        m=json.loads((root()/'current.json').read_text())
        if not isinstance(m, dict): return None
        if not isinstance(m.get('sha256'), str) or not re.fullmatch('[a-f0-9]{64}', m['sha256']): return None
        if type(m.get('size')) is not int or not 1 <= m['size'] <= MAX_APK: return None
        if type(m.get('version_code')) is not int or not 1 <= m['version_code'] <= 2100000000: return None
        if not isinstance(m.get('version'), str) or not re.fullmatch(r'[0-9A-Za-z.\-]{1,32}', m['version']): return None
        if not isinstance(m.get('notes'), str) or len(m['notes']) > 1000: return None
        apk = root() / (m['sha256'] + '.apk')
        if apk.is_symlink() or not apk.is_file() or apk.stat().st_size != m['size']: return None
        # Return only the documented fields, even if a damaged manifest has extras.
        return {key: m[key] for key in ('sha256', 'size', 'version_code', 'version', 'notes')}
    except (OSError,ValueError,TypeError,KeyError): return None

def available_release(request):
    """Use exactly the same eligibility and publication gate as the Android API."""
    if ready(request) is not None:
        return None
    return manifest()


@require_GET
def apps_page(request):
    if not eligible(request):
        return forbidden(request)
    return render(request, 'portal/mobile_apps.html', {'release': available_release(request)})


@require_GET
def brand_logo(request):
    if not eligible(request):
        return forbidden(request)
    return FileResponse((Path(__file__).parent / 'assets' / 'plx-logo.png').open('rb'),
                        content_type='image/png')


@login_not_required
@require_GET
def release_info(request):
    err=ready(request)
    if err is not None:return err
    return JsonResponse({'release':manifest()})

@login_not_required
@require_GET
def release_apk(request):
    err=ready(request)
    if err is not None:return err
    m=manifest()
    if not m or request.GET.get('sha256')!=m['sha256']:raise Http404
    try: f=(root()/(m['sha256']+'.apk')).open('rb')
    except OSError: raise Http404
    return FileResponse(f,as_attachment=True,filename='PLX.apk',content_type='application/vnd.android.package-archive')

def publish(upload, version, code, notes):
    if not re.fullmatch(r'[0-9A-Za-z.\-]{1,32}',version) or not re.fullmatch(r'[0-9]{1,10}',code) or not 1<=int(code)<=2100000000:raise ValueError('Version invalide.')
    if len(notes)>1000 or not 0<upload.size<=MAX_APK:raise ValueError('Taille ou notes invalides (APK 30 Mio maximum).')
    dest=root();dest.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (dest/'.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        old=manifest()
        if old and int(code)<=old['version_code']:raise ValueError('Le numéro de version doit augmenter.')
        temp=None;meta=None
        try:
            h=hashlib.sha256();size=0
            with tempfile.NamedTemporaryFile(dir=dest,delete=False) as out:
                temp=Path(out.name)
                for chunk in upload.chunks():
                    size+=len(chunk)
                    if size>MAX_APK:raise ValueError('APK trop grand.')
                    h.update(chunk);out.write(chunk)
            if size!=upload.size:raise ValueError('Taille incohérente.')
            with zipfile.ZipFile(temp) as z:
                names=set(z.namelist())
                if 'AndroidManifest.xml' not in names or 'classes.dex' not in names:raise ValueError('APK invalide.')
            sha=h.hexdigest()
            m={'version':version,'version_code':int(code),'sha256':sha,'size':size,'notes':notes}
            os.replace(temp,dest/(sha+'.apk'));temp=None
            with tempfile.NamedTemporaryFile(dir=dest,mode='w',encoding='utf-8',delete=False) as out:
                meta=Path(out.name);json.dump(m,out,ensure_ascii=False)
            os.replace(meta,dest/'current.json');meta=None
            # Only the current APK is served. Keep the signed build separately off-host.
            for path in dest.glob('*.apk'):
                if path.name!=sha+'.apk':path.unlink(missing_ok=True)
        finally:
            for path in (temp,meta):
                if path:path.unlink(missing_ok=True)

@require_http_methods(['GET','POST'])
def manage(request):
    actor=current_admin(request)
    if not actor:return forbidden(request)
    error=''
    if request.method=='POST':
        try:
            if request.POST.get('action')=='withdraw':
                dest=root();dest.mkdir(mode=0o700,parents=True,exist_ok=True)
                with (dest/'.lock').open('a') as lock:
                    fcntl.flock(lock,fcntl.LOCK_EX)
                    (dest/'current.json').unlink(missing_ok=True)
                    for p in dest.glob('*.apk'):p.unlink(missing_ok=True)
                audit(actor,actor,'Retrait distribution Android')
            else:
                upload=request.FILES.get('apk')
                if not upload:raise ValueError('Sélectionne un APK.')
                publish(upload,request.POST.get('version',''),request.POST.get('code',''),request.POST.get('notes',''))
                audit(actor,actor,'Publication Android')
            return redirect('mobile_release_admin')
        except (ValueError,zipfile.BadZipFile,OSError) as exc:
            error=str(exc) if isinstance(exc,ValueError) else 'Publication impossible.'
    return render(request,'portal/mobile_release.html',{'release':manifest(),'error':error})
