from .settings import *
ALLOWED_HOSTS = ['localhost', '127.0.0.1', 'testserver']
DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:', 'OPTIONS': {'timeout': 15, 'transaction_mode': 'IMMEDIATE'}}}

PLX_TEST_LIBRARY_FIXTURES = True
TIME_ZONE = 'Europe/Paris'  # deterministic DST regression fixture only
