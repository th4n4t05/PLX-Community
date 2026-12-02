from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion as deletion

STATUSES = [('pending','En attente'),('accepted','Acceptée'),('processing','En cours de traitement'),('available','Disponible'),('refused','Refusée'),('cancelled','Annulée')]


def seed_votes(apps, schema_editor):
    Request = apps.get_model('portal','ContentRequest')
    Vote = apps.get_model('portal','RequestVote')
    alias = schema_editor.connection.alias
    for item in Request.objects.using(alias).all().iterator():
        vote = Vote.objects.using(alias).create(request_id=item.pk,user_id=item.creator_id,active=item.status!='cancelled')
        Vote.objects.using(alias).filter(pk=vote.pk).update(joined_at=item.created_at,updated_at=item.updated_at)


class Migration(migrations.Migration):
    dependencies = [('portal','0006_content_requests'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.AlterField(model_name='contentrequest',name='status',field=models.CharField(max_length=12,choices=STATUSES,default='pending')),
        migrations.AlterField(model_name='requestevent',name='status',field=models.CharField(max_length=12,choices=STATUSES)),
        migrations.AddField(model_name='contentrequest',name='linked_catalog',field=models.ForeignKey(blank=True,null=True,on_delete=deletion.PROTECT,related_name='+',to='portal.catalogitem')),
        migrations.AddField(model_name='contentrequest',name='available_at',field=models.DateTimeField(blank=True,null=True)),
        migrations.AddField(model_name='contentrequest',name='merged_into',field=models.ForeignKey(blank=True,null=True,on_delete=deletion.PROTECT,related_name='merged_sources',to='portal.contentrequest')),
        migrations.CreateModel(name='RequestVote',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('active',models.BooleanField(default=True)),('joined_at',models.DateTimeField(auto_now_add=True)),('updated_at',models.DateTimeField(auto_now=True)),
            ('request',models.ForeignKey(on_delete=deletion.PROTECT,related_name='votes',to='portal.contentrequest')),
            ('user',models.ForeignKey(on_delete=deletion.PROTECT,related_name='request_votes',to=settings.AUTH_USER_MODEL)),
        ],options={'constraints':[models.UniqueConstraint(fields=('request','user'),name='plx_one_vote_per_user')]}),
        migrations.CreateModel(name='RequestNote',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('scope',models.CharField(max_length=12,choices=[('public','Public'),('private','Privé — utilisateur concerné'),('admin','Administrateurs uniquement')])),
            ('text',models.TextField()),('created_at',models.DateTimeField(auto_now_add=True)),
            ('request',models.ForeignKey(on_delete=deletion.PROTECT,related_name='notes',to='portal.contentrequest')),
            ('author',models.ForeignKey(on_delete=deletion.PROTECT,related_name='+',to=settings.AUTH_USER_MODEL)),
            ('recipient',models.ForeignKey(blank=True,null=True,on_delete=deletion.PROTECT,related_name='+',to=settings.AUTH_USER_MODEL)),
        ],options={'ordering':['-created_at','-pk']}),
        migrations.RunPython(seed_votes,migrations.RunPython.noop),
    ]
