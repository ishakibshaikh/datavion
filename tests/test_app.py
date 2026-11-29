import gzip, sqlite3, io, os, tempfile
os.environ['DATAVION_DATA']=tempfile.mkdtemp()
from fastapi.testclient import TestClient
from backend.main import app
from backend.engine import analyze,statements,impact,read_file
client=TestClient(app)
def test_sample_flow():
    p=client.post('/api/sample').json(); assert len(p['objects'])==14
    k=p['id']; assert client.get('/api/projects/'+k).status_code==200
    r=client.get('/api/projects/'+k+'/impact',params={'object':'bookings.flights'}).json(); assert any(x['object']=='bookings.tickets' for x in r);assert any(x['object']=='bookings.baggage' for x in r)
    assert client.post('/api/projects/'+k+'/ask',json={'question':'flights'}).json()['evidence']
    assert client.delete('/api/projects/'+k).status_code==200
    assert client.get('/api/projects/'+k).status_code==404
def test_gzip_copy():
    s=b'CREATE TABLE a (id int PRIMARY KEY);\nCOPY a (id) FROM stdin;\n123\n\\.\nCREATE TABLE b (id int REFERENCES a(id));\n'
    r=client.post('/api/import',files={'file':('x.sql.gz',gzip.compress(s))});assert r.status_code==200;assert len(r.json()['objects'])==2;assert len(r.json()['edges'])==1
    assert '123' not in str(r.json())
def test_unsupported():assert client.post('/api/import',files={'file':('x.bak',b'abc')}).status_code==422
def test_sqlite(tmp_path):
    p=tmp_path/'x.db';c=sqlite3.connect(p);c.execute('CREATE TABLE a(id INTEGER PRIMARY KEY)');c.close();assert len(read_file(p,'x.db')['objects'])==1
def test_function():
    a=analyze(statements(io.StringIO('CREATE TABLE a(id int);\nCREATE FUNCTION f() RETURNS void AS $$ BEGIN PERFORM id FROM a; END; $$ LANGUAGE plpgsql;')));assert len(a['objects'])==2;assert a['edges']
