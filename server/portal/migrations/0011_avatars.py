from pathlib import Path
import json
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def seed(apps, schema_editor):
    root = Path(__file__).resolve().parent.parent / 'avatar_seeds'
    Library = apps.get_model('portal', 'LibraryAvatar')
    Library.objects.using(schema_editor.connection.alias).bulk_create([
        Library(name=name, category=category, image=(root / filename).read_bytes())
        for name, category, filename in json.loads((root / 'index.json').read_text(encoding='utf-8'))
    ])


class Migration(migrations.Migration):
    dependencies = [('portal', '0010_conflicts_preferences')]
    operations = [
        migrations.CreateModel(name='LibraryAvatar', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('name', models.CharField(max_length=80)),
            ('category', models.CharField(blank=True, default='', max_length=60)),
            ('image', models.BinaryField(editable=False)),
            ('active', models.BooleanField(default=True)),
        ], options={'ordering': ['category', 'name', 'pk']}),
        migrations.CreateModel(name='AvatarProfile', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('personal', models.BinaryField(blank=True, default=bytes, editable=False)),
            ('library', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='profiles', to='portal.libraryavatar')),
            ('user', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='avatar_profile', to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
