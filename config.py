import os

basedir = os.path.abspath(os.path.dirname(__file__))

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'cambia_esto')
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL',
                                           'sqlite:///' + os.path.join(basedir, 'data.db'))
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    USER_AGENT = 'LeadFinderBot/1.0 (+https://example.com)'
