"""uv run test_stars.py -- end to end on an in-memory db, no network."""
import stars

#  A -m1- X -m2- B           (2 movies)
#  A -m3- Y -m4- Z -m5- B    (3 movies)
#  C -m6- D                  (disconnected)
CAST = {"m1": "AX", "m2": "XB", "m3": "AY", "m4": "YZ", "m5": "ZB", "m6": "CD"}

db = stars.open_db(":memory:")
db.executemany("INSERT INTO movie VALUES (?,?,?)", [(int(m[1]), m, "2000") for m in CAST])
db.executemany("INSERT OR IGNORE INTO person VALUES (?,?)", [(ord(p), p) for ps in CAST.values() for p in ps])
db.executemany("INSERT INTO person VALUES (?,?)", [(1, "B"), (2, "Ab")])  # creditless namesake; substring near-miss
db.executemany("INSERT INTO credit VALUES (?,?)", [(int(m[1]), ord(p)) for m, ps in CAST.items() for p in ps])

go = lambda a, b: stars.shortest(db, a, b)
assert go("A", "B") == ["A", "m1 (2000)", "X", "m2 (2000)", "B"]
assert go("b", "a") == ["B", "m2 (2000)", "X", "m1 (2000)", "A"]
assert go("A", "X") == ["A", "m1 (2000)", "X"]
assert go("A", "Z") == ["A", "m3 (2000)", "Y", "m4 (2000)", "Z"]
assert go("A", "A") == ["A"]
assert go("A", "C") is None
db.executemany("INSERT INTO person VALUES (?,?)", [(100, "Timoth\u00e9e Chalamet"), (101, "Charles Chaplin")])
assert stars.find_actor(db, "chalamet") == (100, "Timoth\u00e9e Chalamet")           # substring
assert stars.find_actor(db, "Timothy Chalamet") == (100, "Timoth\u00e9e Chalamet")   # typo
assert stars.find_actor(db, "timothee chalamet") == (100, "Timoth\u00e9e Chalamet")  # no accent
assert stars.find_actor(db, "Charlie Chaplin") == (101, "Charles Chaplin")         # alternate first name
try:
    stars.shortest(db, "A", "B", edna_mode=True); assert False  # pre-edna db: no silent unfiltered answer
except SystemExit:
    pass
db.execute("INSERT INTO movie VALUES (7, 'The Incredibles', '2004')")
db.executemany("INSERT INTO credit VALUES (7,?)", [(ord("A"),), (ord("B"),)])
db.execute("INSERT INTO cape VALUES (7)")
assert go("A", "B") == ["A", "The Incredibles (2004)", "B"]
assert stars.shortest(db, "A", "B", edna_mode=True) == ["A", "m1 (2000)", "X", "m2 (2000)", "B"]  # no capes
assert not stars.CAPES.search("Blade Runner") and not stars.CAPES.search("Author") and not stars.CAPES.search("Three Avengers")
assert stars.cape_credit(1, b"based on the Marvel comics by") and stars.cape_credit(4170, b"characters")
assert not stars.cape_credit(1, b'book "The Marvelous Land of Oz"') and not stars.cape_credit(277730, b"screenplay")
try:
    stars.find_actor(db, "Nobody Here"); assert False
except SystemExit:
    pass
db.executemany("INSERT INTO movie VALUES (?,?,?)", [(8, "m8", "2099"), (9, "m9", "????")])  # announced; no date yet
db.executemany("INSERT INTO credit VALUES (?,?)", [(8, ord("A")), (8, ord("B")), (9, ord("A")), (9, ord("C"))])
assert go("A", "B") == ["A", "The Incredibles (2004)", "B"]  # unreleased movies skipped by default
assert go("A", "C") is None
assert stars.shortest(db, "A", "C", include_unreleased=True) == ["A", "m9 (????)", "C"]
assert stars.shortest(db, "A", "B", min_year=2001) == ["A", "The Incredibles (2004)", "B"]
assert stars.shortest(db, "A", "B", min_year=2005) is None
assert stars.shortest(db, "A", "B", min_year=2005, include_unreleased=True) == ["A", "m8 (2099)", "B"]
print("ok")
assert stars.names_from_link("https://connectthestars.xyz/?from=1245-Scarlett-Johansson&to=3967-Kate-Beckinsale") \
    == ("Scarlett Johansson", "Kate Beckinsale")
assert stars.names_from_link(r"https://connectthestars.xyz/\?from\=1245-Scarlett-Johansson\&to\=3967-Kate-Beckinsale") \
    == ("Scarlett Johansson", "Kate Beckinsale")  # pasted with shell escapes
