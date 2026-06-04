import sys
import os
from logging.config import fileConfig

from sqlalchemy import engine_from_config
from sqlalchemy import pool

from alembic import context

# -----------------------------------------------------------
# [1] 우리 프로젝트의 경로를 잡아줍니다. (import 에러 방지)
# -----------------------------------------------------------
sys.path.append(os.getcwd())

# [2] 우리가 만든 models와 config를 가져옵니다.
from db.database import Base
from db.config import settings  # .env 정보를 가진 설정
import db.models as models
# Alembic 설정 객체
config = context.config

# [3] .env에 있는 DB 접속 정보를 Alembic에 주입합니다. (보안)
# alembic.ini 파일에 비번을 적지 않기 위함입니다.
section = config.config_ini_section
config.set_section_option(section, "DB_USER", settings.MYSQL_USER)
config.set_section_option(section, "DB_PASSWORD", settings.MYSQL_PASSWORD)
config.set_section_option(section, "DB_HOST", settings.MYSQL_HOST)
config.set_section_option(section, "DB_PORT", str(settings.MYSQL_PORT))
config.set_section_option(section, "DB_NAME", settings.MYSQL_DB)

# 실제 연결 URL 조립
db_url = f"mysql+pymysql://{settings.MYSQL_USER}:{settings.MYSQL_PASSWORD}@{settings.MYSQL_HOST}:{settings.MYSQL_PORT}/{settings.MYSQL_DB}"
config.set_main_option("sqlalchemy.url", db_url)

# 로그 설정
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# [4] 모델의 메타데이터를 연결합니다. (가장 중요!)
# 이걸 연결해야 Alembic이 모델이 바뀐 걸 감지합니다.
target_metadata = Base.metadata

def run_migrations_offline() -> None:
    """오프라인 모드: DB 연결 없이 SQL 파일만 생성할 때"""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()

def run_migrations_online() -> None:
    """온라인 모드: 실제 DB에 연결해서 작업할 때"""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata
        )

        with context.begin_transaction():
            context.run_migrations()

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()