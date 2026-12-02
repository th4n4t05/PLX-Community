from django.db import migrations, models
import unicodedata


def check_identities(apps, schema_editor):
    seen = set()
    for value in apps.get_model('auth', 'User').objects.values_list('username', flat=True):
        key = unicodedata.normalize('NFKC', value).strip().casefold()
        if key in seen:
            raise RuntimeError('Identifiants ambigus (casse/Unicode). Corriger en V0.2 avant migration.')
        seen.add(key)


class Migration(migrations.Migration):
    dependencies = [('portal', '0002_account_security_adminevent')]
    operations = [
        migrations.RunPython(check_identities, migrations.RunPython.noop),
        migrations.AddField(model_name='accountsecurity', name='password_failures', field=models.PositiveIntegerField(default=0)),
        migrations.AddField(model_name='accountsecurity', name='password_locked_until', field=models.PositiveBigIntegerField(default=0)),
        migrations.AddField(model_name='accountsecurity', name='security_blocked', field=models.BooleanField(default=False)),
        migrations.AddField(model_name='accountsecurity', name='otp_failures', field=models.PositiveIntegerField(default=0)),
        migrations.AddField(model_name='accountsecurity', name='otp_locked_until', field=models.PositiveBigIntegerField(default=0)),
        migrations.AddField(model_name='accountsecurity', name='otp_secret', field=models.TextField(blank=True, default='')),
        migrations.AddField(model_name='accountsecurity', name='otp_enabled', field=models.BooleanField(default=False)),
        migrations.AddField(model_name='accountsecurity', name='otp_last_step', field=models.BigIntegerField(default=-1)),
        migrations.AddField(model_name='accountsecurity', name='enrollment_hash', field=models.CharField(max_length=64, blank=True, default='')),
        migrations.AddField(model_name='accountsecurity', name='enrollment_until', field=models.PositiveBigIntegerField(default=0)),
        migrations.AddField(model_name='accountsecurity', name='recovery_hashes', field=models.JSONField(default=list, blank=True)),
    ]
