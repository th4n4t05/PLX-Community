from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('portal', '0001_initial'), ('auth', '0012_alter_user_first_name_max_length')]
    operations = [
        migrations.CreateModel(name='AccountSecurity', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('generation', models.PositiveBigIntegerField(default=0)),
            ('must_change_password', models.BooleanField(default=False)),
            ('user', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, to='auth.user')),
        ]),
        migrations.CreateModel(name='AdminEvent', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('actor_name', models.CharField(max_length=150)),
            ('target_name', models.CharField(max_length=150)),
            ('action', models.CharField(max_length=40)),
            ('created_at', models.DateTimeField(auto_now_add=True)),
            ('actor', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to='auth.user')),
            ('target', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to='auth.user')),
        ], options={'ordering': ['-created_at', '-pk']}),
    ]
