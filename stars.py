#!/usr/bin/env -S uv run
"""Shortest actor -> movie -> actor path between two actors, over a local SQLite copy of IMDb.

    uv run stars.py load       # download IMDb non-commercial datasets (~1.3 GB) into imdb/ and build stars.db
    uv run stars.py find "Kevin Bacon" "Tom Hanks"
    uv run stars.py find "Kevin Bacon" "Tom Hanks" --edna-mode   # no capes: skip superhero movies
    uv run stars.py find "Kevin Bacon" "Tom Hanks" --min-year 2000        # only movies from 2000 on
    uv run stars.py find "Kevin Bacon" "Tom Hanks" --include-unreleased   # also movies not yet out
    uv run stars.py find "https://connectthestars.xyz/?from=1245-Scarlett-Johansson&to=3967-Kate-Beckinsale"

Data: https://datasets.imdbws.com/ (personal, non-commercial use only). Movies only, no TV; actor/actress
credits only, so "as himself" documentary appearances do not count.
"""
import argparse
import difflib
import gzip
import re
import sqlite3
import unicodedata
import sys
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

DB = Path(__file__).with_name("stars.db")
IMDB = Path(__file__).with_name("imdb")
SCHEMA = """
CREATE TABLE IF NOT EXISTS movie (id INTEGER PRIMARY KEY, title TEXT, year TEXT);
CREATE TABLE IF NOT EXISTS person (id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE IF NOT EXISTS credit (movie_id INTEGER, person_id INTEGER, PRIMARY KEY (movie_id, person_id)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS cape (movie_id INTEGER PRIMARY KEY);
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
    capes = {i for i, (title, _) in movies.items() if CAPES.search(title)}

    def credits():
        for f in rows("title.principals"):
            if int(f[0][2:]) not in movies:
                continue
            if f[3] in (b"actor", b"actress"):
                people.add(int(f[2][2:]))
                yield int(f[0][2:]), int(f[2][2:])
            elif f[3] == b"writer" and cape_credit(int(f[2][2:]), f[4]):
                capes.add(int(f[0][2:]))

    db.executemany("INSERT OR IGNORE INTO credit VALUES (?,?)", credits())
    print(f"  {db.execute('SELECT COUNT(*) FROM credit').fetchone()[0]} credits", file=sys.stderr)
    db.executemany("INSERT INTO cape VALUES (?)", ((i,) for i in capes))
    print(f"  {len(capes)} superhero movies", file=sys.stderr)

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


# ---- edna mode: which movies are superhero movies ----
# The IMDb datasets have no superhero genre or studio, so two heuristics, unioned at load time:
# a title list (catches the big franchises and original heroes) and writer credits (catches Marvel/DC
# adaptations with unfamiliar titles). ponytail: principals only lists top-billed writers, and titles can
# snag a namesake; a curated movie-id list is the upgrade if that matters.
CAPES = re.compile(r"\b(Spider-Man|Batman|Superman|Supergirl|^(Marvel.s )?(The )?Avengers|X-Men|Wolverine|Iron Man|Captain America|"
                   r"Captain Marvel|The Marvels|Thor|Hulk|Black Panther|Black Widow|Guardians of the Galaxy|Ant-Man|"
                   r"Doctor Strange|Deadpool|Aquaman|Wonder Woman|Justice League|Suicide Squad|Shazam|Green Lantern|"
                   r"Man of Steel|Fantastic Four|Venom|Daredevil|Elektra|Hellboy|Watchmen|^The Flash|Joker|Catwoman|"
                   r"Eternals|Shang-Chi|^Blade(?=$| II|: Trinity)|Ghost Rider|Punisher|Kick-Ass|Incredibles|Morbius|Madame Web|"
                   r"Kraven|Dark Knight|Birds of Prey|Blue Beetle|Black Adam|Thunderbolts|Hancock|Megamind|"
                   r"Sky High|Mystery Men|Big Hero 6)\b", re.I)


# Stan Lee, Jack Kirby, Steve Ditko, Bob Kane, Bill Finger, Jerry Siegel, Joe Shuster, William Moulton Marston,
# Joe Simon, Gardner Fox, Chris Claremont, Len Wein, Jim Starlin, Carmine Infantino, Marv Wolfman, Denny O'Neil
CAPE_CREATORS = {498278, 456158, 228492, 4170, 277730, 796950, 795975, 551376,
                 800209, 1189346, 1079208, 918083, 4160687, 408639, 938379, 1259714}
CAPE_PUBLISHER = re.compile(rb"\b(marvel|dc)\b", re.I)


def cape_credit(person_id, job):
    """A writer credit marking a Marvel/DC adaptation: the job names the publisher, or a comics creator is
    credited for characters or source material (some also wrote plain screenplays, e.g. Bill Finger)."""
    return bool(CAPE_PUBLISHER.search(job)) or (
        person_id in CAPE_CREATORS and not job.startswith((b"screenplay", b"written by")))


def superhero_movies(db):
    capes = {m for (m,) in db.execute("SELECT movie_id FROM cape")}
    if not capes:
        sys.exit("stars.db has no superhero list; rerun `uv run stars.py load`")
    return capes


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


def names_from_link(url):
    """connectthestars.xyz ?from=1245-Scarlett-Johansson&to=... -> ('Scarlett Johansson', ...).
    ponytail: the leading number is a TMDb id we don't have, so match by name; namesakes resolve like typed names."""
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(url.replace("\\", "")).query)  # tolerate shell-escaped \? \= \&
    if "from" not in q or "to" not in q:
        sys.exit(f"{url!r} has no from=/to= actors")
    return tuple(re.sub(r"^\d+-", "", q[k][0]).replace("-", " ") for k in ("from", "to"))


def shortest(db, name_a, name_b, edna_mode=False, min_year=0, include_unreleased=False):
    """Labels along the shortest path, e.g. ['Kevin Bacon', 'Apollo 13 (1995)', 'Tom Hanks']; None if unconnected."""
    a, b = find_actor(db, name_a), find_actor(db, name_b)
    capes = superhero_movies(db) if edna_mode else set()
    max_year = 9999 if include_unreleased else date.today().year

    def in_window(year):
        # IMDb has no release status: an unknown ('????') or future year means the movie isn't out yet
        return include_unreleased if year == "????" else min_year <= int(year) <= max_year

    def neighbors(node):
        kind, id_ = node
        if kind == "p":
            return [("m", m) for m, year in db.execute(
                        "SELECT id, year FROM credit JOIN movie ON id = movie_id WHERE person_id=?", (id_,))
                    if m not in capes and in_window(year)]
        return [("p", r[0]) for r in db.execute("SELECT person_id FROM credit WHERE movie_id=?", (id_,))]

    def label(node):
        kind, id_ = node
        if kind == "p":
            return db.execute("SELECT name FROM person WHERE id=?", (id_,)).fetchone()[0]
        return "%s (%s)" % db.execute("SELECT title, year FROM movie WHERE id=?", (id_,)).fetchone()

    path = connect(("p", a[0]), ("p", b[0]), neighbors)
    return path and [label(n) for n in path]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("load", help="download the IMDb datasets and build stars.db")
    find = sub.add_parser("find", help="shortest movie path between two actors")
    find.add_argument("actor", nargs="+", help='two names, or one connectthestars.xyz link')
    find.add_argument("--edna-mode", action="store_true", help="no capes: skip superhero movies")
    find.add_argument("--min-year", type=int, default=0, metavar="YEAR", help="only movies from YEAR on")
    find.add_argument("--include-unreleased", action="store_true",
                      help="also walk through movies not yet out (future or unknown year)")
    args = ap.parse_args()
    if args.cmd == "load":
        DB.unlink(missing_ok=True)
        load(open_db())
    else:
        if len(args.actor) == 1:
            args.actor = names_from_link(args.actor[0])
        elif len(args.actor) != 2:
            ap.error("find takes two actor names or one link")
        path = shortest(open_db(), *args.actor, args.edna_mode, args.min_year, args.include_unreleased)
        if not path:
            sys.exit(f"no movie path between {args.actor[0]} and {args.actor[1]} in stars.db")
        print("\n".join(("    " if i % 2 else "") + s for i, s in enumerate(path)))
        print(f"\n{len(path) // 2} movie(s) apart")
