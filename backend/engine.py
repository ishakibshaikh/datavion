import gzip
import re
import sqlite3
import subprocess
import tempfile
import time
import zlib
from collections import defaultdict, deque
from contextlib import closing
from pathlib import Path
from threading import Thread

from . import security
from .security import ImportRejected, LimitExceeded

SQLITE_HEADER = b"SQLite format 3\x00"
ARCHIVE_SUFFIXES = (".dump", ".backup", ".tar")
SQLITE_SUFFIXES = (".sqlite", ".sqlite3", ".db")
SUPPORTED_SUFFIXES = (".sql", ".sql.gz", *ARCHIVE_SUFFIXES, *SQLITE_SUFFIXES)


def deadline_check(deadline):
    if deadline is not None and time.monotonic() >= deadline:
        raise LimitExceeded("Database processing time limit reached.")


def bounded_lines(source, deadline):
    limits = security.LIMITS
    consumed = 0
    while True:
        deadline_check(deadline)
        allowance = min(limits.statement_bytes, limits.expanded_bytes - consumed)
        line = source.readline(allowance + 1)
        if not line:
            return
        consumed += len(line)
        if consumed > limits.expanded_bytes:
            raise LimitExceeded("Expanded database content exceeds the byte limit.")
        if len(line) > limits.statement_bytes:
            raise LimitExceeded("SQL line exceeds the statement byte limit.")
        try:
            yield line.decode("utf-8-sig" if consumed == len(line) else "utf-8")
        except UnicodeError:
            raise ImportRejected("SQL must be UTF-8 text.") from None

IDENT=r'(?:"(?:[^"]|"")+"|`[^`]+`|\[[^\]]+\]|[\w$]+)(?:\s*\.\s*(?:"[^"]+"|`[^`]+`|\[[^\]]+\]|[\w$]+))*'
def norm(s): return re.sub(r'\s*\.\s*','.',s).replace('"','').replace('`','').replace('[','').replace(']','').lower()
def statements(lines, *, deadline=None, strict=False):
    # Streaming dump reader: skip COPY payload and INSERT data; respect quoted strings and dollar bodies.
    buf=''; quote=None; copy=False; block=False
    count = depth = 0
    max_size = security.LIMITS.statement_bytes
    for line in lines:
        deadline_check(deadline)
        if strict and '\x00' in line:
            raise ImportRejected("SQL must be plain text.")
        if copy:
            if line.strip()==r'\.': copy=False
            continue
        if not buf.strip() and (line.lstrip().startswith(('\\','--')) or not line.strip()): continue
        if not buf.strip() and re.match(r'\s*COPY\b.*FROM\s+stdin\s*;',line,re.I): copy=True; continue
        if not buf.strip() and re.match(r'\s*GO\s*$',line,re.I): continue
        i=0
        while i<len(line):
            if i % 4096 == 0:
                deadline_check(deadline)
            if len(buf) >= max_size and line[i] != ';':
                raise LimitExceeded("SQL statement exceeds the byte limit.")
            c=line[i]; pair=line[i:i+2]
            if block:
                if pair=='*/': block=False; i+=2; buf+=' '; continue
                i+=1; continue
            if quote:
                if line.startswith(quote,i):
                    if quote in ("'",'"') and line.startswith(quote*2,i): buf+=quote*2; i+=2; continue
                    buf+=quote; i+=len(quote); quote=None; continue
                buf+=c; i+=1; continue
            if pair=='--': buf+='\n'; break
            if pair=='/*': block=True; i+=2; continue
            if c in "'\"`": quote=c
            elif c=='$':
                m=re.match(r'\$[\w]*\$',line[i:]);
                if m: quote=m[0]; buf+=quote; i+=len(quote); continue
            if c==';' and not quote:
                if strict and depth:
                    raise ImportRejected("Unbalanced parentheses in SQL statement.")
                count += 1
                if count > security.LIMITS.statements:
                    raise LimitExceeded("SQL statement count limit reached.")
                s=buf.strip(); buf=''; i+=1
                if len(s.encode('utf-8')) > max_size:
                    raise LimitExceeded("SQL statement exceeds the byte limit.")
                if re.match(r'CREATE\s|ALTER\s+TABLE|COMMENT\s+ON',s,re.I): yield s
                if re.match(r'COPY\b.*FROM\s+stdin',s,re.I|re.S): copy=True; break
                continue
            if not quote and c in '()':
                depth += 1 if c == '(' else -1
            buf+=c; i+=1
    if strict and (depth or quote or block or copy):
        raise ImportRejected("Incomplete SQL statement or COPY data.")
    if buf.strip():
        if count >= security.LIMITS.statements:
            raise LimitExceeded("SQL statement count limit reached.")
        if len(buf.encode('utf-8')) > max_size:
            raise LimitExceeded("SQL statement exceeds the byte limit.")
    if buf.strip() and re.match(r'CREATE\s|ALTER\s+TABLE',buf.strip(),re.I): yield buf.strip()
def analyze(stmts, *, deadline=None):
    objects={}; alterations=[]; warnings=[]; rules=[]; edges=[]
    retained_bytes = 0
    for count, s in enumerate(stmts, 1):
        deadline_check(deadline)
        if count > security.LIMITS.statements:
            raise LimitExceeded("SQL statement count limit reached.")
        if len(s.encode("utf-8")) > security.LIMITS.statement_bytes:
            raise LimitExceeded("SQL statement exceeds the byte limit.")
        m=re.match(r'CREATE\s+(?:OR\s+REPLACE\s+)?(?:UNIQUE\s+)?(?:UNLOGGED\s+)?(MATERIALIZED VIEW|TABLE|VIEW|FUNCTION|PROCEDURE|TRIGGER|INDEX|TYPE|SEQUENCE)\s+(?:IF\s+NOT\s+EXISTS\s+)?('+IDENT+')',s,re.I)
        if m or re.match(r'ALTER\s+TABLE', s, re.I):
            retained_bytes += len(s.encode("utf-8"))
            if retained_bytes > security.LIMITS.metadata_bytes:
                raise LimitExceeded("Retained database schema exceeds the byte limit.")
        if m:
            kind=m[1].lower(); name=norm(m[2]); key=name
            if kind in ('function','procedure'): key=name+'('+s[m.end():].split(')',1)[0].lstrip('(').strip()+')'
            if kind=='trigger':
                on=re.search(r'\bON\s+('+IDENT+')',s,re.I); key=(norm(on[1])+'.' if on else '')+name
            if key not in objects and len(objects) >= security.LIMITS.objects:
                raise LimitExceeded("Database object count limit reached.")
            if key in objects: warnings.append('Duplicate object key: '+key)
            objects[key]={'id':key,'name':name,'kind':kind,'sql':s,'columns':[]}
        elif re.match(r'ALTER\s+TABLE',s,re.I): alterations.append(s)
    for s in alterations:
        deadline_check(deadline)
        m=re.match(r'ALTER\s+TABLE\s+(?:ONLY\s+)?('+IDENT+')',s,re.I)
        if m and norm(m[1]) in objects: objects[norm(m[1])]['sql']+=';\n'+s
    aliases = defaultdict(set)
    for key, obj in objects.items():
        aliases[obj['name']].add(key)
        aliases[obj['name'].split('.')[-1]].add(key)
    edge_keys = set()

    def resolve(n,source):
        n=norm(n); schema=source.rsplit('.',1)[0] if '.' in source else ''
        if n in objects:return n
        if schema+'.'+n in objects:return schema+'.'+n
        matches = aliases[n] if n in aliases else ()
        return next(iter(matches)) if len(matches)==1 else None
    for k,o in objects.items():
        deadline_check(deadline)
        s=o['sql']; kind=o['kind']
        if kind=='table':
            body=s[s.find('(')+1:]; depth=0; q=False; chunk=''; parts=[]
            for index, c in enumerate(body):
                if index % 4096 == 0:
                    deadline_check(deadline)
                if c=="'":q=not q
                if not q:
                    if c=='(':depth+=1
                    elif c==')':
                        if depth==0:parts.append(chunk);break
                        depth-=1
                    elif c==',' and depth==0:parts.append(chunk);chunk='';continue
                chunk+=c
            for p in parts:
                m=re.match(r'\s*('+IDENT+r')\s+(.+)',p,re.S)
                if m and norm(m[1]) not in ('constraint','primary','foreign','unique','check','exclude','like'):o['columns'].append({'name':norm(m[1]),'definition':m[2].strip()})
        patterns=[('foreign key',r'\bREFERENCES\s+('+IDENT+')'),('read',r'\b(?:FROM|JOIN)\s+('+IDENT+')'),('write',r'\b(?:INSERT\s+INTO|UPDATE|DELETE\s+FROM)\s+('+IDENT+')'),('call',r'\b(?:CALL|PERFORM|EXECUTE\s+FUNCTION|EXECUTE\s+PROCEDURE)\s+('+IDENT+')')]
        if kind in ('trigger','index'):patterns.append(('attached to',r'\bON\s+('+IDENT+')'))
        for typ,pat in patterns:
            for m in re.finditer(pat,s,re.I):
                target=resolve(m[1],o['name'])
                deadline_check(deadline)
                edge_key = (k, target, typ)
                if target and target != k and edge_key not in edge_keys:
                    if len(edges) >= security.LIMITS.objects * 10:
                        raise LimitExceeded("Database dependency count limit reached.")
                    edge_keys.add(edge_key)
                    edges.append({'source': k, 'target': target, 'type': typ, 'evidence': m[0]})
        for m in re.finditer(r'\b(?:CHECK\s*\([^;\n]+|NOT NULL\b|UNIQUE\b|PRIMARY KEY\b|FOREIGN KEY\b|IF\s+[^\n;]+|RAISE\s+EXCEPTION[^;\n]+)',s,re.I):
            deadline_check(deadline)
            if len(rules) >= security.LIMITS.objects * 10:
                raise LimitExceeded("Database rule count limit reached.")
            rules.append({'object':k,'evidence':m[0][:500],'type':'constraint' if kind=='table' else 'logic candidate'})
    return {'objects':list(objects.values()),'edges':edges,'rules':rules,'warnings':warnings+['Heuristic SQL extraction; dynamic SQL, overloads, column lineage and application-side logic may be incomplete.']}
def archive_schema(path, output):
    tool = security.PG_RESTORE
    if tool is None:
        raise ImportRejected("Archive imports are disabled. Configure pg_restore or export schema-only SQL.")
    limits = security.LIMITS
    try:
        process = subprocess.Popen(
            [str(tool), "--schema-only", "--no-owner", "--no-privileges", "--file=-", str(path)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            shell=False,
        )
    except OSError:
        raise ImportRejected("Could not start the configured archive tool.") from None
    failures = []

    def copy_output():
        total = 0
        try:
            while chunk := process.stdout.read1(64 * 1024):
                total += len(chunk)
                if total > limits.archive_bytes:
                    raise LimitExceeded("Archive schema output exceeds the byte limit.")
                output.write(chunk)
        except LimitExceeded as error:
            failures.append(error)
        except Exception:
            failures.append(ImportRejected("Could not read archive schema output."))

    reader = Thread(target=copy_output, daemon=True)
    expires = time.monotonic() + limits.archive_seconds
    try:
        reader.start()
        reader.join(limits.archive_seconds)
        if reader.is_alive():
            raise LimitExceeded("Archive schema extraction exceeded the time limit.")
        if failures:
            raise failures[0]
        try:
            result = process.wait(timeout=max(0, expires - time.monotonic()))
        except subprocess.TimeoutExpired:
            raise LimitExceeded("Archive schema extraction exceeded the time limit.") from None
        if result:
            raise ImportRejected("Archive could not be read. Check its format and tool version.")
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        if reader.ident is not None:
            reader.join()
        process.stdout.close()


def read_sqlite(path, deadline):
    uri = Path(path).resolve().as_uri() + "?mode=ro&immutable=1"
    try:
        with closing(sqlite3.connect(uri, uri=True)) as database:
            database.execute("PRAGMA trusted_schema=OFF")
            database.execute("PRAGMA query_only=ON")
            database.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, max(4096, security.LIMITS.statement_bytes))
            database.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
            if hasattr(database, "enable_load_extension"):
                database.enable_load_extension(False)
            rows = database.execute(
                "SELECT sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT GLOB 'sqlite_*'"
            )
            consumed = 0

            def definitions():
                nonlocal consumed
                for (definition,) in rows:
                    consumed += len(definition.encode("utf-8"))
                    if consumed > security.LIMITS.expanded_bytes:
                        raise LimitExceeded("SQLite schema exceeds the byte limit.")
                    yield definition

            return analyze(definitions(), deadline=deadline)
    except sqlite3.Error:
        deadline_check(deadline)
        raise ImportRejected("Invalid or unsupported SQLite database.") from None


def read_file(path, name):
    path = Path(path)
    name = name.lower()
    if not name.endswith(SUPPORTED_SUFFIXES):
        raise ImportRejected("Unsupported format. Export schema-only SQL from the original database engine.")
    with path.open("rb") as source:
        header = source.read(512)
        signature = header[:16]
    if not signature:
        raise ImportRejected("No supported schema objects found. The file is empty.")
    if name.endswith(SQLITE_SUFFIXES):
        if signature != SQLITE_HEADER:
            raise ImportRejected("Invalid or unsupported SQLite database.")
        return read_sqlite(path, time.monotonic() + security.LIMITS.parse_seconds)
    if name.endswith(ARCHIVE_SUFFIXES):
        if not signature.startswith(b"PGDMP") and header[257:262] != b"ustar":
            raise ImportRejected("Invalid PostgreSQL archive.")
        with tempfile.TemporaryFile() as output:
            archive_schema(path, output)
            output.seek(0)
            deadline = time.monotonic() + security.LIMITS.parse_seconds
            return analyze(statements(bounded_lines(output, deadline), deadline=deadline, strict=True), deadline=deadline)
    if name.endswith(".gz") and not signature.startswith(b"\x1f\x8b"):
        raise ImportRejected("Invalid gzip file.")
    if name.endswith(".sql") and (signature.startswith((b"\x1f\x8b", b"PGDMP", SQLITE_HEADER)) or b"\x00" in signature):
        raise ImportRejected("File content does not match the SQL format.")
    opener = gzip.open if name.endswith(".gz") else open
    deadline = time.monotonic() + security.LIMITS.parse_seconds
    try:
        with opener(path, "rb") as source:
            return analyze(statements(bounded_lines(source, deadline), deadline=deadline, strict=True), deadline=deadline)
    except (OSError, EOFError, zlib.error):
        raise ImportRejected("Invalid gzip file." if name.endswith(".gz") else "SQL file could not be read.") from None


def impact(data, key):
    incoming = defaultdict(list)
    for edge in data['edges']:
        incoming[edge['target']].append(edge['source'])
    seen = {key: 0}
    queue = deque([key])
    while queue:
        target = queue.popleft()
        for source in incoming[target]:
            if source not in seen:
                seen[source] = seen[target] + 1
                queue.append(source)
    return [{'object': object_id, 'distance': distance} for object_id, distance in seen.items() if distance]
