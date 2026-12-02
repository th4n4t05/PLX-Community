from datetime import timedelta
import unicodedata
from django.db import migrations, models


def seed_recent(apps, schema_editor):
    # Only dates actually supplied by Plex, within the seven days ending at
    # the last valid V0.3 snapshot. No inferred historical removals or dates.
    alias = schema_editor.connection.alias
    State = apps.get_model('portal','CatalogState')
    Item = apps.get_model('portal','CatalogItem')
    Event = apps.get_model('portal','CatalogEvent')
    state = State.objects.using(alias).filter(pk=1).first()
    if not state:
        return
    now = state.last_success
    items = {i.plex_key:i for i in Item.objects.using(alias).filter(active=True).iterator()}
    events = []
    for item in items.values():
        if not item.added_at or not now-timedelta(days=7) <= item.added_at <= now:
            continue
        root = item
        if item.kind == 'episode':
            season = items.get(item.parent_key)
            if season is not None:
                root = items.get(season.parent_key, season)
        elif item.kind == 'season':
            root = items.get(item.parent_key, item)
        search = ''.join(c for c in unicodedata.normalize('NFKD',(root.title+' '+item.title).casefold()) if not unicodedata.combining(c))
        events.append(Event(item_id=item.pk,action='added',category=item.category,kind=item.kind,
            title=item.title,root_title=root.title,search_text=search,season_number=item.season_number,
            episode_number=item.episode_number,event_at=item.added_at,detected_at=now,date_source='baseline'))
    Event.objects.using(alias).bulk_create(events,batch_size=100)


class Migration(migrations.Migration):
    dependencies = [('portal','0004_catalog')]
    operations = [
        migrations.CreateModel(name='CatalogEvent', fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('item_id',models.PositiveBigIntegerField()),('job_id',models.PositiveBigIntegerField(null=True,blank=True)),
            ('action',models.CharField(max_length=12,choices=[('added','Ajout'),('removed','Retrait'),('returned','Retour')])),
            ('category',models.CharField(max_length=12,choices=[('films','Films'),('series','Séries'),('anime','Animés'),('manga','Mangas')])),
            ('kind',models.CharField(max_length=12,choices=[('movie','Film'),('show','Série'),('season','Saison'),('episode','Épisode')])),
            ('title',models.CharField(max_length=500)),('root_title',models.CharField(max_length=500)),('search_text',models.TextField()),
            ('season_number',models.PositiveIntegerField(null=True,blank=True)),('episode_number',models.PositiveIntegerField(null=True,blank=True)),
            ('event_at',models.DateTimeField(db_index=True)),('detected_at',models.DateTimeField()),
            ('date_source',models.CharField(max_length=12,choices=[('plex','Date Plex'),('detected','Détection PLX'),('baseline','Date Plex — inventaire initial')])),
        ],options={'indexes':[models.Index(fields=['action','event_at'],name='plx_event_action_date')]}),
        migrations.RunPython(seed_recent,migrations.RunPython.noop),
    ]
