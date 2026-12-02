from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion as deletion
import django.core.validators as validators


class Migration(migrations.Migration):
    dependencies = [('portal','0007_request_votes'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.AlterField(model_name='requestevent', name='actor', field=models.ForeignKey(blank=True, null=True, on_delete=deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL)),
        migrations.CreateModel(name='SyncSchedule', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('enabled', models.BooleanField(default=True)),
            ('interval_minutes', models.PositiveIntegerField(default=60, validators=[validators.MinValueValidator(15), validators.MaxValueValidator(1440)])),
        ]),
        migrations.CreateModel(name='Notification', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('text', models.CharField(max_length=300)), ('created_at', models.DateTimeField(auto_now_add=True)),
            ('read_at', models.DateTimeField(blank=True, null=True)),
            ('recipient', models.ForeignKey(on_delete=deletion.CASCADE, related_name='plx_notifications', to=settings.AUTH_USER_MODEL)),
            ('request', models.ForeignKey(on_delete=deletion.CASCADE, related_name='notifications', to='portal.contentrequest')),
        ], options={'ordering':['-created_at','-pk'], 'indexes':[models.Index(fields=['recipient','read_at'],name='plx_notice_recipient_read')]}),
    ]
