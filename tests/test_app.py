import gzip
import io
import sqlite3

from backend.engine import analyze, read_file, statements

def test_sample_flow(client):
    p=client.post('/api/sample').json(); assert len(p['objects'])==14
    k=p['id']; assert client.get('/api/projects/'+k).status_code==200
    r=client.get('/api/projects/'+k+'/impact',params={'object':'bookings.flights'}).json(); assert any(x['object']=='bookings.tickets' for x in r);assert any(x['object']=='bookings.baggage' for x in r)
    assert client.post('/api/projects/'+k+'/ask',json={'question':'flights'}).json()['evidence']
    assert client.delete('/api/projects/'+k).status_code==200
    assert client.get('/api/projects/'+k).status_code==404
def test_gzip_copy(client):
    s=b'CREATE TABLE a (id int PRIMARY KEY);\nCOPY a (id) FROM stdin;\n123\n\\.\nCREATE TABLE b (id int REFERENCES a(id));\n'
    response = client.post("/api/import", files={"file": ("x.sql.gz", gzip.compress(s))})
    assert response.status_code == 200
    project = response.json()
    assert len(project["objects"]) == 2
    assert len(project["edges"]) == 1
    # The generated project ID can contain the same digits as the COPY row.
    analysis = {key: value for key, value in project.items() if key != "id"}
    assert "123" not in str(analysis)
def test_unsupported(client):assert client.post('/api/import',files={'file':('x.bak',b'abc')}).status_code==422
def test_sqlite(tmp_path):
    p=tmp_path/'x.db';c=sqlite3.connect(p);c.execute('CREATE TABLE a(id INTEGER PRIMARY KEY)');c.close();assert len(read_file(p,'x.db')['objects'])==1
def test_function():
    a=analyze(statements(io.StringIO('CREATE TABLE a(id int);\nCREATE FUNCTION f() RETURNS void AS $$ BEGIN PERFORM id FROM a; END; $$ LANGUAGE plpgsql;')));assert len(a['objects'])==2;assert a['edges']
