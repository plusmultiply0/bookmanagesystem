import os
import secrets

from libraryms import app

SQLALCHEMY_DATABASE_URI=os.getenv('DATABASE_URL')

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY") or secrets.token_urlsafe(48)
