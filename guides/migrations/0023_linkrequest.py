# Copyright The IETF Trust 2026, All Rights Reserved
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('guides', '0022_add_wit'),
    ]

    operations = [
        migrations.CreateModel(
            name='LinkRequest',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('time', models.DateTimeField(db_index=True)),
                ('recipient_key', models.CharField(db_index=True, max_length=64)),
                ('client_key', models.CharField(db_index=True, max_length=64)),
                ('sent', models.BooleanField()),
            ],
        ),
    ]
