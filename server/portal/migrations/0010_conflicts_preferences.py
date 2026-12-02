from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('portal', '0009_catalog_poster')]
    operations = [
        migrations.CreateModel(name='SyncConflict', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('fingerprint', models.CharField(db_index=True, max_length=64)),
            ('plex_key', models.CharField(max_length=40)),
            ('old_identity', models.JSONField()), ('new_identity', models.JSONField()),
            ('affected_count', models.PositiveIntegerField(default=1)),
            ('same_allowed', models.BooleanField(default=False)),
            ('status', models.CharField(db_index=True, default='pending', max_length=20)),
            ('first_seen', models.DateTimeField(auto_now_add=True)), ('last_seen', models.DateTimeField()),
            ('decided_at', models.DateTimeField(blank=True, null=True)),
            ('decision', models.CharField(blank=True, default='', max_length=10)),
            ('decided_by', models.CharField(blank=True, default='', max_length=150)),
            ('applied_at', models.DateTimeField(blank=True, null=True)),
            ('job_id', models.PositiveBigIntegerField()),
        ], options={'ordering': ['-last_seen', '-pk']}),
        migrations.CreateModel(name='CatalogPreference', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('page_size', models.PositiveSmallIntegerField(default=40)),
            ('display', models.CharField(default='grid', max_length=4)),
            ('user', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
        ]),
    ]
