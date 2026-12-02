from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('portal','0003_security')]
    operations = [
        migrations.CreateModel(name='CatalogItem', fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('plex_key',models.CharField(max_length=40,unique=True)),
            ('section_key',models.CharField(max_length=40)),
            ('category',models.CharField(max_length=12,choices=[('films','Films'),('series','Séries'),('anime','Animés'),('manga','Mangas')])),
            ('kind',models.CharField(max_length=12,choices=[('movie','Film'),('show','Série'),('season','Saison'),('episode','Épisode')])),
            ('parent_key',models.CharField(max_length=40,blank=True,default='')),
            ('title',models.CharField(max_length=500)),('sort_title',models.CharField(max_length=500)),
            ('year',models.PositiveSmallIntegerField(null=True,blank=True)),
            ('summary',models.TextField(blank=True,default='')),
            ('genres',models.JSONField(default=list)),('actors',models.JSONField(default=list)),('external_ids',models.JSONField(default=list)),
            ('guid',models.CharField(max_length=500,blank=True,default='')),
            ('actor_search',models.TextField(blank=True,default='')),('genre_search',models.TextField(blank=True,default='')),
            ('season_number',models.PositiveIntegerField(null=True,blank=True)),('episode_number',models.PositiveIntegerField(null=True,blank=True)),
            ('added_at',models.DateTimeField(null=True,blank=True)),('first_seen',models.DateTimeField()),('last_seen',models.DateTimeField()),
            ('removed_at',models.DateTimeField(null=True,blank=True)),('active',models.BooleanField(default=True)),
        ], options={'indexes':[models.Index(fields=['active','category','kind'],name='plx_cat_active_kind'),models.Index(fields=['parent_key','active'],name='plx_cat_parent')]}),
        migrations.CreateModel(name='CatalogState',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('server_id',models.CharField(max_length=100)),('sections',models.JSONField(default=dict)),
            ('last_success',models.DateTimeField()),('counts',models.JSONField(default=dict)),
        ]),
        migrations.CreateModel(name='SyncJob',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('status',models.CharField(max_length=12,default='queued',db_index=True)),('requested_by',models.CharField(max_length=150)),
            ('requested_at',models.DateTimeField(auto_now_add=True)),('started_at',models.DateTimeField(null=True,blank=True)),
            ('finished_at',models.DateTimeField(null=True,blank=True)),('message',models.CharField(max_length=300,blank=True,default='')),
            ('counts',models.JSONField(default=dict)),('added',models.PositiveIntegerField(default=0)),('removed',models.PositiveIntegerField(default=0)),
        ]),
    ]
