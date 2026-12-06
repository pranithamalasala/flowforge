import os
from sqlalchemy import create_engine

engine = create_engine(os.getenv("DATABASE_URL", "postgresql+psycopg://flowforge:flowforge@localhost:5432/flowforge"), pool_pre_ping=True, connect_args={"connect_timeout": 3})
