import re, sqlite3, gzip, subprocess, shutil, tempfile, os
from pathlib import Path
MAX_SCHEMA=24*1024*1024
IDENT=r'(?:"(?:[^"]|"")+"|`[^`]+`|\[[^\]]+\]|[\w$]+)(?:\s*\.\s*(?:"[^"]+"|`[^`]+`|\[[^\]]+\]|[\w$]+))*'
def norm(s): return re.sub(r'\s*\.\s*','.',s).replace('"','').replace('`','').replace('[','').replace(']','').lower()
def statements(lines):
    # Streaming dump reader: skip COPY payload and INSERT data; respect quoted strings and dollar bodies.
    buf=''; quote=None; copy=False; block=False
    for line in lines:
        if copy:
            if line.strip()==r'\.': copy=False
            continue
        if not buf.strip() and (line.lstrip().startswith(('\\','--')) or not line.strip()): continue
        if not buf.strip() and re.match(r'\s*COPY\b.*FROM\s+stdin\s*;',line,re.I): copy=True; continue
        if not buf.strip() and re.match(r'\s*GO\s*$',line,re.I): continue
        i=0
        while i<len(line):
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
                s=buf.strip(); buf=''; i+=1
                if re.match(r'CREATE\s|ALTER\s+TABLE|COMMENT\s+ON',s,re.I): yield s
                if re.match(r'COPY\b.*FROM\s+stdin',s,re.I|re.S): copy=True; break
                continue
            buf+=c; i+=1
            if len(buf)>MAX_SCHEMA: raise ValueError('Individual SQL statement exceeds 24 MiB; export schema only.')
    if buf.strip() and re.match(r'CREATE\s|ALTER\s+TABLE',buf.strip(),re.I): yield buf.strip()
def analyze(stmts):
    objects={}; alterations=[]; warnings=[]; rules=[]; edges=[]
    for s in stmts:
        m=re.match(r'CREATE\s+(?:OR\s+REPLACE\s+)?(?:UNIQUE\s+)?(?:UNLOGGED\s+)?(MATERIALIZED VIEW|TABLE|VIEW|FUNCTION|PROCEDURE|TRIGGER|INDEX|TYPE|SEQUENCE)\s+(?:IF\s+NOT\s+EXISTS\s+)?('+IDENT+')',s,re.I)
        if m:
            kind=m[1].lower(); name=norm(m[2]); key=name
            if kind in ('function','procedure'): key=name+'('+s[m.end():].split(')',1)[0].lstrip('(').strip()+')'
            if kind=='trigger':
                on=re.search(r'\bON\s+('+IDENT+')',s,re.I); key=(norm(on[1])+'.' if on else '')+name
            if key in objects: warnings.append('Duplicate object key: '+key)
            objects[key]={'id':key,'name':name,'kind':kind,'sql':s,'columns':[]}
        elif re.match(r'ALTER\s+TABLE',s,re.I): alterations.append(s)
    for s in alterations:
        m=re.match(r'ALTER\s+TABLE\s+(?:ONLY\s+)?('+IDENT+')',s,re.I)
        if m and norm(m[1]) in objects: objects[norm(m[1])]['sql']+=';\n'+s
    def resolve(n,source):
        n=norm(n); schema=source.rsplit('.',1)[0] if '.' in source else ''
        if n in objects:return n
        if schema+'.'+n in objects:return schema+'.'+n
        matches=[k for k,o in objects.items() if o['name']==n or o['name'].split('.')[-1]==n]
        return matches[0] if len(matches)==1 else None
    for k,o in objects.items():
        s=o['sql']; kind=o['kind']
        if kind=='table':
            body=s[s.find('(')+1:]; depth=0; q=False; chunk=''; parts=[]
            for c in body:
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
                if target and target!=k and not any(e['source']==k and e['target']==target and e['type']==typ for e in edges):edges.append({'source':k,'target':target,'type':typ,'evidence':m[0]})
        for m in re.finditer(r'\b(?:CHECK\s*\([^;\n]+|NOT NULL\b|UNIQUE\b|PRIMARY KEY\b|FOREIGN KEY\b|IF\s+[^\n;]+|RAISE\s+EXCEPTION[^;\n]+)',s,re.I):
            rules.append({'object':k,'evidence':m[0][:500],'type':'constraint' if kind=='table' else 'logic candidate'})
    return {'objects':list(objects.values()),'edges':edges,'rules':rules,'warnings':warnings+['Heuristic SQL extraction; dynamic SQL, overloads, column lineage and application-side logic may be incomplete.']}
def read_file(path,name):
    n=name.lower()
    if n.endswith(('.sqlite','.sqlite3','.db')):
        with sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro&immutable=1',uri=True) as c:
            c.execute('PRAGMA trusted_schema=OFF'); return analyze(r[0] for r in c.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%'"))
    if n.endswith(('.dump','.backup','.tar')):
        exe=shutil.which('pg_restore')
        if not exe:raise ValueError('Install PostgreSQL client tools and add pg_restore to PATH, or export schema-only SQL.')
        with tempfile.TemporaryFile() as out:
            p=subprocess.run([exe,'--schema-only','--no-owner','--no-privileges',str(path)],stdout=out,stderr=subprocess.PIPE,timeout=120)
            if p.returncode:raise ValueError('pg_restore could not read this archive. Check format and client version.')
            out.seek(0); import io; return analyze(statements(io.TextIOWrapper(out,encoding='utf-8',errors='replace')))
    if n.endswith(('.sql','.sql.gz')):
        opener=gzip.open if n.endswith('.gz') else open
        with opener(path,'rt',encoding='utf-8-sig',errors='replace') as f:return analyze(statements(f))
    raise ValueError('Unsupported format. Export schema-only SQL from the original database engine. SQL Server .bak and Oracle .dmp require native tools.')
def impact(data,key):
    seen={key:0}; queue=[key]
    while queue:
        t=queue.pop(0)
        for e in data['edges']:
            if e['target']==t and e['source'] not in seen:seen[e['source']]=seen[t]+1;queue.append(e['source'])
    return [{'object':k,'distance':v} for k,v in seen.items() if v]
