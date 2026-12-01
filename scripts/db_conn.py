"""
Conexion compartida a la BD bigdata_valle. Lee credenciales desde el archivo .env
en la raiz del proyecto (nunca hardcodeadas en los scripts individuales).

Uso en cualquier script:
    from db_conn import get_engine
    engine = get_engine()
"""
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv
import os

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(ENV_PATH)


def get_engine():
    from sqlalchemy import create_engine

    host = os.environ["PGHOST"]
    port = os.environ["PGPORT"]
    db = os.environ["PGDATABASE"]
    user = os.environ["PGUSER"]
    password = quote_plus(os.environ["PGPASSWORD"])

    return create_engine(f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{db}")
