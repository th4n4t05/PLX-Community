import hashlib
import secrets
import uuid
from datetime import timedelta
from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from portal.accounts import generation, security
from portal.mobile_models import MobileState, MobileDevice, MobileChange

class Command(BaseCommand):
    help = 'Pilot mobile catalogue en lecture seule. Aucun jeton administrateur.'
    def add_arguments(self,p):
        p.add_argument('action',choices=['enable','disable','issue','list','revoke','rotate'])
        p.add_argument('--user'); p.add_argument('--label',default='Android pilote'); p.add_argument('--id',type=int)
    @transaction.atomic
    def handle(self,*args,**o):
        state,_ = MobileState.objects.get_or_create(pk=1)
        action=o['action']
        if action in ('enable','disable','rotate'):
            state.enabled = action=='enable' or (action=='rotate' and state.enabled)
            state.generation=uuid.uuid4(); state.revision=state.floor=0; state.save()
            MobileChange.objects.all().delete(); MobileDevice.objects.all().delete()
            self.stdout.write(f'Pilote actif : {state.enabled} ; anciens jetons révoqués.');return
        if action=='list':
            for d in MobileDevice.objects.select_related('user'):
                self.stdout.write(f'{d.pk} | {d.user.username} | {d.label} | {d.expires_at.isoformat()}')
            return
        if action=='revoke':
            if not o['id']: raise CommandError('--id requis')
            MobileDevice.objects.filter(pk=o['id']).delete();return
        if not state.enabled: raise CommandError('Pilote désactivé')
        u=get_user_model().objects.filter(username=o['user'],is_active=True,is_superuser=False).first()
        if not u or not u.has_usable_password(): raise CommandError('Compte standard actif requis')
        s=security(u)
        if s and (s.must_change_password or s.security_blocked): raise CommandError('Compte non éligible')
        MobileDevice.objects.filter(expires_at__lte=timezone.now()).delete()
        if MobileDevice.objects.count()>=10: raise CommandError('Limite pilote : 10 appareils')
        token=secrets.token_urlsafe(32)
        d=MobileDevice.objects.create(user=u,label=o['label'][:80],digest=hashlib.sha256(token.encode()).hexdigest(),account_generation=generation(u),expires_at=timezone.now()+timedelta(hours=24))
        self.stdout.write(f'Appareil {d.pk} ; jeton valable 24h, à ne pas partager :\n{token}')
