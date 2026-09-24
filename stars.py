#!/usr/bin/env -S uv run
"""Shortest actor -> movie -> actor path between two actors, over a local SQLite copy of IMDb.

    uv run stars.py load       # download IMDb non-commercial datasets (~1.3 GB) into imdb/ and build stars.db
    uv run stars.py find "Kevin Bacon" "Tom Hanks"

Data: https://datasets.imdbws.com/ (personal, non-commercial use only). Movies only, no TV; actor/actress
credits only, so "as himself" documentary appearances do not count.
"""
import difflib
import gzip
import sqlite3
import unicodedata
import sys
import urllib.request
from pathlib import Path

DB = Path(__file__).with_name("stars.db")
IMDB = Path(__file__).with_name("imdb")
SCHEMA = """
CREATE TABLE IF NOT EXISTS movie (id INTEGER PRIMARY KEY, title TEXT, year TEXT);
CREATE TABLE IF NOT EXISTS person (id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE IF NOT EXISTS credit (movie_id INTEGER, person_id INTEGER, PRIMARY KEY (movie_id, person_id)) WITHOUT ROWID;
"""


def open_db(path=DB):
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    return db


# ---- load: IMDb TSVs -> stars.db ----

def rows(name):
    """Yield each data row of an IMDb TSV as a list of bytes fields, downloading the file once."""
    path = IMDB / f"{name}.tsv.gz"
    if not path.exists():
        IMDB.mkdir(exist_ok=True)
        print(f"downloading {name}", file=sys.stderr)
        urllib.request.urlretrieve(f"https://datasets.imdbws.com/{name}.tsv.gz", path)
    print(f"reading {name}", file=sys.stderr)
    with gzip.open(path, "rb") as f:
        next(f)  # header
        for line in f:
            yield line.rstrip(b"\n").split(b"\t")


def load(db):
    db.execute("PRAGMA synchronous=OFF")
    movies = {int(f[0][2:]): (f[2].decode(), f[5].decode() if f[5] != b"\\N" else "????")
              for f in rows("title.basics") if f[1] == b"movie" and f[4] == b"0"}
    db.executemany("INSERT INTO movie VALUES (?,?,?)", ((i, *tv) for i, tv in movies.items()))
    print(f"  {len(movies)} movies", file=sys.stderr)

    people = set()

    def credits():
        for f in rows("title.principals"):
            if f[3] in (b"actor", b"actress") and int(f[0][2:]) in movies:
                people.add(int(f[2][2:]))
                yield int(f[0][2:]), int(f[2][2:])

    db.executemany("INSERT OR IGNORE INTO credit VALUES (?,?)", credits())
    print(f"  {db.execute('SELECT COUNT(*) FROM credit').fetchone()[0]} credits", file=sys.stderr)

    db.executemany("INSERT INTO person VALUES (?,?)",
                   ((int(f[0][2:]), f[1].decode()) for f in rows("name.basics") if int(f[0][2:]) in people))
    print(f"  {len(people)} people", file=sys.stderr)
    db.execute("CREATE INDEX IF NOT EXISTS credit_person ON credit (person_id)")
    db.commit()


# ---- find: BFS over stars.db ----

def norm(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s.casefold()) if not unicodedata.combining(c))


MOST_CREDITED = "(SELECT COUNT(*) FROM credit WHERE person_id = person.id) DESC"


def find_actor(db, name):
    # substring match; exact (case-insensitive) first, then whoever has the most movie credits
    row = db.execute(f"SELECT id, name FROM person WHERE name LIKE ? ORDER BY name LIKE ? DESC, {MOST_CREDITED} LIMIT 1",
                     (f"%{name}%", name)).fetchone()
    if row:
        return row
    # fuzzy fallback: among names sharing any word with the query, closest accent/case-insensitive spelling
    words = [w for w in name.split() if len(w) > 2] or name.split()
    rows = db.execute(f"SELECT id, name FROM person WHERE {' OR '.join(['name LIKE ?'] * len(words))} "
                      f"ORDER BY {MOST_CREDITED}", [f"%{w}%" for w in words]).fetchall()
    close = difflib.get_close_matches(norm(name), {norm(n) for _, n in rows}, n=1, cutoff=0.6)
    if not close:
        sys.exit(f"{name!r} is not in stars.db")
    return next(r for r in rows if norm(r[1]) == close[0])


def connect(a, b, neighbors):
    """Bidirectional BFS over the actor/movie bipartite graph. Returns node path a..b, or None."""
    if a == b:
        return [a]
    parent = {a: {a: None}, b: {b: None}}
    frontier = {a: [a], b: [b]}

    def walk(root, n):
        out = []
        while n is not None:
            out.append(n)
            n = parent[root][n]
        return out

    while frontier[a] and frontier[b]:
        side, other = sorted((a, b), key=lambda s: len(frontier[s]))
        nxt = []
        for node in frontier[side]:
            for n in neighbors(node):
                if n in parent[side]:
                    continue
                parent[side][n] = node
                nxt.append(n)
                if n in parent[other]:
                    return walk(a, n)[::-1] + walk(b, n)[1:]
        frontier[side] = nxt
    return None


def shortest(db, name_a, name_b):
    """Labels along the shortest path, e.g. ['Kevin Bacon', 'Apollo 13 (1995)', 'Tom Hanks']; None if unconnected."""
    a, b = find_actor(db, name_a), find_actor(db, name_b)

    def neighbors(node):
        kind, id_ = node
        q = ("SELECT movie_id FROM credit WHERE person_id=?" if kind == "p"
             else "SELECT person_id FROM credit WHERE movie_id=?")
        return [("m" if kind == "p" else "p", r[0]) for r in db.execute(q, (id_,))]

    def label(node):
        kind, id_ = node
        if kind == "p":
            return db.execute("SELECT name FROM person WHERE id=?", (id_,)).fetchone()[0]
        return "%s (%s)" % db.execute("SELECT title, year FROM movie WHERE id=?", (id_,)).fetchone()

    path = connect(("p", a[0]), ("p", b[0]), neighbors)
    return path and [label(n) for n in path]


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["load"]:
        DB.unlink(missing_ok=True)
        load(open_db())
    elif args[:1] == ["find"] and len(args) == 3:
        path = shortest(open_db(), *args[1:])
        if not path:
            sys.exit(f"no movie path between {args[1]} and {args[2]} in stars.db")
        print("\n".join(("    " if i % 2 else "") + s for i, s in enumerate(path)))
        print(f"\n{len(path) // 2} movie(s) apart")
    else:
        sys.exit(__doc__)
