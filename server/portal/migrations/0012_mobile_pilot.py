import uuid
from django.db import migrations, models
import django.db.models.deletion
from django.conf import settings

class Migration(migrations.Migration):
    dependencies = [('portal', '0011_avatars')]
    operations = [
        migrations.CreateModel(name='MobileState', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('enabled', models.BooleanField(default=False)), ('generation', models.UUIDField(default=uuid.uuid4)),
            ('revision', models.PositiveBigIntegerField(default=0)), ('floor', models.PositiveBigIntegerField(default=0)),
        ]),
        migrations.CreateModel(name='MobileChange', fields=[
            ('revision', models.PositiveBigIntegerField(primary_key=True, serialize=False)),
            ('item_id', models.PositiveBigIntegerField()), ('payload', models.JSONField(null=True)),
            ('created_at', models.DateTimeField(db_index=True)), ('job_id', models.PositiveBigIntegerField()),
        ]),
        migrations.CreateModel(name='MobileDevice', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('label', models.CharField(max_length=80)), ('digest', models.CharField(max_length=64, unique=True)),
            ('account_generation', models.PositiveBigIntegerField()), ('expires_at', models.DateTimeField()),
            ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
        ]),
    ]
