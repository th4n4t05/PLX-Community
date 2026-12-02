from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('portal','0005_catalog_history'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name='ContentRequest', fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('category',models.CharField(choices=[('films','Films'),('series','Séries'),('anime','Animés'),('manga','Mangas')],max_length=12)),
            ('kind',models.CharField(choices=[('movie','Film'),('show','Série'),('season','Saison'),('episode','Épisode')],max_length=12)),
            ('title',models.CharField(max_length=250)),('original_title',models.CharField(blank=True,default='',max_length=250)),
            ('normalized_title',models.CharField(max_length=500)),('normalized_original',models.CharField(blank=True,default='',max_length=500)),
            ('year',models.PositiveSmallIntegerField(blank=True,null=True)),('season_number',models.PositiveIntegerField(blank=True,null=True)),('episode_number',models.PositiveIntegerField(blank=True,null=True)),
            ('private_comment',models.TextField(blank=True,default='')),('reference_url',models.URLField(blank=True,default='',max_length=500)),
            ('status',models.CharField(choices=[('pending','En attente'),('cancelled','Annulée')],default='pending',max_length=12)),
            ('created_at',models.DateTimeField(auto_now_add=True)),('updated_at',models.DateTimeField(auto_now=True)),
            ('creator',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='content_requests',to=settings.AUTH_USER_MODEL)),
        ],options={'indexes':[models.Index(fields=['status','category','kind'],name='plx_req_status_kind')]}),
        migrations.CreateModel(name='RequestEvent',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('status',models.CharField(choices=[('pending','En attente'),('cancelled','Annulée')],max_length=12)),('created_at',models.DateTimeField(auto_now_add=True)),
            ('actor',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='+',to=settings.AUTH_USER_MODEL)),
            ('request',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='events',to='portal.contentrequest')),
        ],options={'ordering':['-created_at','-pk']}),
    ]
