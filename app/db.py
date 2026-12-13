import os

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

pool = ConnectionPool(
    conninfo=os.environ["DATABASE_URL"],
    min_size=4,
    max_size=20,
    timeout=float(os.environ.get("DATABASE_POOL_TIMEOUT", "30")),
    check=ConnectionPool.check_connection,
    kwargs={"row_factory": dict_row},
    open=False,
)
