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
    stars.find_actor(db, "Nobody Here"); assert False
except SystemExit:
    pass
print("ok")
