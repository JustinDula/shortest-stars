# shortest-stars

Find the shortest actor → movie → actor chain between two actors, in the spirit of
[Connect the Stars](https://connectthestars.xyz/). Runs entirely offline against a local
SQLite copy of the [IMDb non-commercial datasets](https://data.imdb.com/non-commercial-datasets/).

```sh
uv run stars.py load                                # one-time: ~1.3 GB download, ~1 min build
uv run stars.py find "Kevin Bacon" "Tilda Swinton"
```

```
Kevin Bacon
    Elephant White (2011)
Sahajak Boonthanakit
    The Beach (2000)
Tilda Swinton

2 movie(s) apart
```

- Movies only (no TV), actor/actress credits only, so "as himself" appearances don't count.
- Names are matched case-insensitively by substring, with a fuzzy fallback for typos,
  missing accents, and alternate first names ("Charlie Chaplin" → Charles Chaplin).
- Bidirectional BFS over the actor/movie graph, so the path is provably shortest and
  queries take well under a second.
- `uv run test_stars.py` runs the self-check. Stdlib only, no dependencies.

The IMDb data is licensed for personal, non-commercial use. This code is MIT.
