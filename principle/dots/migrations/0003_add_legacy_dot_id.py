# Generated for adding legacy_dot_id field to DotsGiven model

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dots', '0002_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='dotsgiven',
            name='legacy_dot_id',
            field=models.CharField(blank=True, max_length=255, null=True, unique=True),
        ),
    ]