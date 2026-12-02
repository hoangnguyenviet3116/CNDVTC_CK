import logging
import os
import urllib.parse
from pathlib import Path
from typing import Dict, Optional, Tuple

import pyodbc
from dotenv import dotenv_values, load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

logger = logging.getLogger("medisave.db")

BACKEND_DIR = Path(__file__).resolve().parent
ENV_PATH = BACKEND_DIR / ".env"
SQLITE_DB_PATH = BACKEND_DIR / "medisave.db"
SQLITE_URL = f"sqlite:///{SQLITE_DB_PATH.as_posix()}"

ODBC_DRIVER = "ODBC Driver 17 for SQL Server"
TARGET_DATABASE = "MediSave_Silver"
CANDIDATE_SERVERS = [
    r"localhost\SQLEXPRESS",
    "localhost",
    r".\SQLEXPRESS",
    "(local)",
    r"(local)\SQLEXPRESS",
]

_ENGINE: Optional[Engine] = None
_SESSION_LOCAL: Optional[sessionmaker] = None
_ACTIVE_DB_INFO: Dict[str, str] = {
    "dialect": "unknown",
    "server": "",
    "database": "",
    "status": "uninitialized",
}


def build_sqlserver_odbc_str(server: str, database: str = TARGET_DATABASE) -> str:
    return (
        f"DRIVER={{{ODBC_DRIVER}}};"
        f"SERVER={server};"
        f"DATABASE={database};"
        "Trusted_Connection=yes;"
        "TrustServerCertificate=yes;"
    )


def build_sqlalchemy_mssql_url(server: str, database: str = TARGET_DATABASE) -> str:
    odbc_str = build_sqlserver_odbc_str(server, database)
    return f"mssql+pyodbc:///?odbc_connect={urllib.parse.quote_plus(odbc_str)}"


def detect_and_init_sqlserver(database: str = TARGET_DATABASE) -> Tuple[Optional[str], Optional[str]]:
    """
    Probe local SQL Server instances with ODBC Driver 17 and Trusted_Connection=yes.
    Connect to 'master' with autocommit=True and create MediSave_Silver if missing.
    Returns (server_name, sqlalchemy_url) or (None, None) if unavailable.
    """
    available_drivers = set(pyodbc.drivers())
    if ODBC_DRIVER not in available_drivers:
        logger.warning("ODBC driver '%s' not found. Available: %s", ODBC_DRIVER, available_drivers)
        return None, None

    for server in CANDIDATE_SERVERS:
        master_conn_str = build_sqlserver_odbc_str(server, "master")
        try:
            conn = pyodbc.connect(master_conn_str, autocommit=True, timeout=3)
            cursor = conn.cursor()
            cursor.execute(
                f"IF NOT EXISTS (SELECT * FROM sys.databases WHERE name = '{database}') "
                f"CREATE DATABASE [{database}];"
            )
            cursor.close()
            conn.close()

            # Verify target database accepts connections
            target_conn = pyodbc.connect(build_sqlserver_odbc_str(server, database), timeout=3)
            target_conn.close()
            mssql_url = build_sqlalchemy_mssql_url(server, database)
            logger.info("Connected to SQL Server '%s', database '%s' ready.", server, database)
            return server, mssql_url
        except Exception as exc:
            logger.debug("SQL Server probe failed for '%s': %s", server, exc)
            continue

    return None, None


def write_env_file(
    database_url: str,
    server: str = "",
    database: str = TARGET_DATABASE,
    sqlite_fallback_url: str = SQLITE_URL,
) -> None:
    """Persist DB configuration to backend/.env while preserving existing keys like GEMINI_API_KEY."""
    existing = dotenv_values(ENV_PATH) if ENV_PATH.exists() else {}
    gemini_key = existing.get("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY", "")

    lines = [
        "# MediSave Silver Backend Environment Configuration",
        f"DATABASE_URL={database_url}",
        f"SQLITE_FALLBACK_URL={sqlite_fallback_url}",
        f"SQLSERVER_DRIVER={ODBC_DRIVER}",
        f"SQLSERVER_SERVER={server}",
        f"SQLSERVER_DATABASE={database}",
        f"GEMINI_API_KEY={gemini_key}",
        "",
    ]
    ENV_PATH.write_text("\n".join(lines), encoding="utf-8")


def configure_environment_and_db() -> Dict[str, str]:
    """Run SQL Server auto-detection, create DB if possible, and write backend/.env."""
    server, mssql_url = detect_and_init_sqlserver(TARGET_DATABASE)
    if server and mssql_url:
        write_env_file(database_url=mssql_url, server=server, database=TARGET_DATABASE)
        return {
            "dialect": "sqlserver",
            "server": server,
            "database": TARGET_DATABASE,
            "database_url": mssql_url,
        }

    write_env_file(database_url=SQLITE_URL, server="local-sqlite", database=SQLITE_DB_PATH.name)
    return {
        "dialect": "sqlite",
        "server": "local-sqlite",
        "database": SQLITE_DB_PATH.name,
        "database_url": SQLITE_URL,
    }


def _try_create_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        eng = create_engine(
            url,
            connect_args={"check_same_thread": False},
            future=True,
        )
    else:
        eng = create_engine(
            url,
            pool_pre_ping=True,
            pool_recycle=1800,
            fast_executemany=True,
            future=True,
        )
    with eng.connect() as conn:
        conn.execute(text("SELECT 1"))
    return eng


def init_engine_and_session(force_reinit: bool = False) -> Tuple[Engine, sessionmaker]:
    """Initialize SQLAlchemy engine with automatic SQLite fallback if SQL Server is unreachable."""
    global _ENGINE, _SESSION_LOCAL, _ACTIVE_DB_INFO

    if _ENGINE is not None and _SESSION_LOCAL is not None and not force_reinit:
        return _ENGINE, _SESSION_LOCAL

    if ENV_PATH.exists():
        load_dotenv(ENV_PATH, override=True)

    primary_url = os.getenv("DATABASE_URL", "").strip()
    fallback_url = os.getenv("SQLITE_FALLBACK_URL", SQLITE_URL).strip() or SQLITE_URL

    if primary_url and not primary_url.startswith("sqlite"):
        try:
            eng = _try_create_engine(primary_url)
            _ENGINE = eng
            _SESSION_LOCAL = sessionmaker(autocommit=False, autoflush=False, bind=eng)
            _ACTIVE_DB_INFO = {
                "dialect": "sqlserver",
                "server": os.getenv("SQLSERVER_SERVER", "localhost"),
                "database": os.getenv("SQLSERVER_DATABASE", TARGET_DATABASE),
                "status": "connected",
            }
            return _ENGINE, _SESSION_LOCAL
        except Exception as exc:
            logger.warning(
                "Primary SQL Server connection failed (%s). Falling back to SQLite '%s'.",
                exc,
                fallback_url,
            )

    # Try auto-detecting SQL Server once if no primary_url was configured
    if not primary_url:
        server, mssql_url = detect_and_init_sqlserver(TARGET_DATABASE)
        if server and mssql_url:
            try:
                eng = _try_create_engine(mssql_url)
                _ENGINE = eng
                _SESSION_LOCAL = sessionmaker(autocommit=False, autoflush=False, bind=eng)
                _ACTIVE_DB_INFO = {
                    "dialect": "sqlserver",
                    "server": server,
                    "database": TARGET_DATABASE,
                    "status": "connected",
                }
                return _ENGINE, _SESSION_LOCAL
            except Exception as exc:
                logger.warning("Detected SQL Server connection failed (%s). Using SQLite.", exc)

    # Automatic SQLite fallback
    eng = _try_create_engine(fallback_url)
    _ENGINE = eng
    _SESSION_LOCAL = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    _ACTIVE_DB_INFO = {
        "dialect": "sqlite",
        "server": "local-sqlite",
        "database": SQLITE_DB_PATH.name,
        "status": "fallback_connected",
    }
    return _ENGINE, _SESSION_LOCAL


def get_engine() -> Engine:
    eng, _ = init_engine_and_session()
    return eng


def get_session_local() -> sessionmaker:
    _, session_cls = init_engine_and_session()
    return session_cls


def get_db():
    SessionLocal = get_session_local()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_active_db_info() -> Dict[str, str]:
    if _ENGINE is None:
        init_engine_and_session()
    return dict(_ACTIVE_DB_INFO)
