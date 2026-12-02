import json
from pathlib import Path
from datetime import datetime
from django.utils import timezone

def backup_status():
    try:
        p=Path('/backups/daily-status.json')
        with p.open() as f:
            data=json.loads(f.read(4096))
        last=datetime.fromisoformat(data['last_success']) if data.get('last_success') else None
        if last and timezone.is_naive(last):
            return {}
        return {'last':last,'failed':data.get('result')!='ok',
                'stale':not last or (timezone.now()-last).total_seconds()>36*3600}
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return {}
