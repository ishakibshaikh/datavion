"""Read bounded catalog definitions from an approved PostgreSQL destination."""

import time
from contextlib import ExitStack, closing

from .config import Configuration
from .errors import ImportRejected, LimitExceeded
from .import_jobs import checkpoint
from .models import AnalysisResult, Connection
from .postgres_canonical import map_catalog
from .scanner import deadline_check
from .security import postgres_target


def open_connection(**options):
    """Own the libpq handle even when a blocking handshake fails."""
    from psycopg import Connection as PsycopgConnection
    from psycopg.conninfo import make_conninfo
    from psycopg.pq import ConnStatus, PGconn

    handle = PGconn.connect(make_conninfo(**options).encode("utf-8"))
    try:
        if handle.status != ConnStatus.OK:
            raise ImportRejected("Connection or metadata extraction failed. Check credentials, schema and permissions.")
        handle.nonblocking = 1
        return PsycopgConnection(handle)
    except BaseException:
        handle.finish()
        raise


def read_catalog(req: Connection, config: Configuration) -> tuple[list[str] | AnalysisResult, float]:
    limits = config.limits
    address, tls = postgres_target(req.host, config.postgres_destinations)
    from psycopg import sql

    deadline = time.monotonic() + limits.parse_seconds
    statements = []
    row_count = schema_bytes = received_bytes = 0

    def add(definition):
        nonlocal schema_bytes
        schema_bytes += len(definition.encode("utf-8"))
        if schema_bytes > limits.expanded_bytes or len(statements) >= limits.statements:
            raise LimitExceeded("PostgreSQL schema exceeds the processing budget.")
        statements.append(definition)

    deadline_check(deadline)
    with open_connection(
        host=req.host, hostaddr=address, port=req.port, dbname=req.database,
        user=req.user, password=req.password.get_secret_value(), sslmode=tls, gssencmode="disable",
        connect_timeout=limits.connect_seconds,
        options=(f"-c default_transaction_read_only=on -c statement_timeout={limits.connect_statement_ms}"
                 + (" -c search_path=pg_catalog" if req.metadata_format == "canonical" else "")),
    ) as connection:
        deadline_check(deadline)
        def iter_rows(query, *params):
            nonlocal row_count, received_bytes
            deadline_check(deadline)
            with connection.cursor(name="datavion_catalog") as cursor:
                cursor.execute(query + " LIMIT %s", (*params, limits.catalog_rows - row_count + 1))
                while True:
                    deadline_check(deadline)
                    batch = cursor.fetchmany(min(64, limits.catalog_rows - row_count + 1))
                    if not batch:
                        return
                    row_count += len(batch)
                    if row_count > limits.catalog_rows:
                        raise LimitExceeded("PostgreSQL catalog row limit reached.")
                    for row in batch:
                        for value in row:
                            values = value if isinstance(value, list) else (value,)
                            received_bytes += sum(len(item.encode("utf-8")) for item in values if isinstance(item, str))
                        if received_bytes > limits.metadata_bytes:
                            raise LimitExceeded("PostgreSQL catalog metadata byte limit reached.")
                    checkpoint(catalog_rows=len(batch))
                    yield from batch

        if req.metadata_format == "canonical":
            with ExitStack() as cleanup:
                def canonical_rows(query, *params):
                    return cleanup.enter_context(closing(iter_rows(query, *params)))

                return map_catalog(req, canonical_rows, limits, deadline), deadline

        def rows(query, *params):
            return list(iter_rows(query, *params))

        def ident(value):
            return sql.Identifier(value).as_string(connection)

        relations = rows(
            "SELECT c.relname, c.relkind, CASE WHEN c.relkind IN ('v','m') "
            "THEN pg_get_viewdef(c.oid,true) ELSE NULL END FROM pg_class c "
            "JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname=%s "
            "AND c.relkind IN ('r','p','v','m')", req.schema_name,
        )
        for name, kind, definition in relations:
            full = ident(req.schema_name) + "." + ident(name)
            if kind in ("v", "m"):
                add("CREATE " + ("MATERIALIZED " if kind == "m" else "") + "VIEW " + full + " AS " + definition)
                continue
            columns = rows(
                "SELECT a.attname,format_type(a.atttypid,a.atttypmod),a.attnotnull "
                "FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid "
                "JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname=%s AND c.relname=%s AND a.attnum>0 AND NOT a.attisdropped ORDER BY a.attnum",
                req.schema_name, name,
            )
            constraints = rows(
                "SELECT pg_get_constraintdef(co.oid) FROM pg_constraint co "
                "JOIN pg_class c ON c.oid=co.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname=%s AND c.relname=%s", req.schema_name, name,
            )
            definitions = [ident(column) + " " + typ + (" NOT NULL" if required else "")
                           for column, typ, required in columns]
            definitions.extend(definition for (definition,) in constraints)
            add("CREATE TABLE " + full + " (" + ", ".join(definitions) + ")")
        for query in (
            "SELECT pg_get_functiondef(p.oid) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace "
            "WHERE n.nspname=%s AND p.prokind IN ('f','p')",
            "SELECT pg_get_triggerdef(t.oid) FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid "
            "JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname=%s AND NOT t.tgisinternal",
            "SELECT indexdef FROM pg_indexes WHERE schemaname=%s",
        ):
            for (definition,) in rows(query, req.schema_name):
                add(definition)
    return statements, deadline
