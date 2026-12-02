from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('portal','0008_automation')]
    operations = [migrations.AddField(model_name='catalogitem',name='poster_source',field=models.CharField(blank=True,default='',max_length=150))]
