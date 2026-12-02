"""Exercise the exact SQL shape of CatalogCache with a synthetic catalogue."""
import sqlite3
import json
from pathlib import Path
import re
src=(Path(__file__).parent.parent/'app/src/main/java/org/plx/community/CatalogCache.kt').read_text()
con=sqlite3.connect(':memory:')
for sql in re.findall(r'db.execSQL\("(CREATE [^"]+)"\)',src):con.execute(sql)
for i in range(1,9735):
    root=i<=1544; title=f'Titre {i:05d}'
    con.execute('INSERT INTO item VALUES(?,?,?,?,?,?,?,?)',(i,title,'movie' if root else 'episode','films' if i%2 else 'series','2020',json.dumps({'poster':'','plex_key':str(i)}),title.lower(),''))
where="kind IN ('movie','show')";n=con.execute('SELECT count(*) FROM item WHERE '+where).fetchone()[0]
assert n==1544
for size in (20,40,60,100,150):
    pages=(n+size-1)//size
    allids=[]
    for p in range(pages):
        rows=con.execute('SELECT id,title,year,category,kind,body FROM item WHERE '+where+' ORDER BY title COLLATE NOCASE,id LIMIT ? OFFSET ?',(size,p*size)).fetchall()
        assert len(rows)<=size
        allids.extend(r[0] for r in rows)
    assert allids==list(range(1,1545))
assert con.execute('SELECT count(*) FROM item WHERE '+where+' AND category=? AND instr(search,?)>0',('films','titre 00001')).fetchone()[0]==1
assert con.execute('SELECT count(*) FROM item WHERE '+where+' AND category=? AND instr(search,?)>0',('films',"%' OR 1=1 --")).fetchone()[0]==0
print('Pagination SQL : 1544 titres, 5 tailles, filtre et saisie littérale OK.')
