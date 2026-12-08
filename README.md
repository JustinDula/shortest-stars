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
- `find` also takes a Connect the Stars link in place of two names:
  `uv run stars.py find "https://connectthestars.xyz/?from=1245-Scarlett-Johansson&to=3967-Kate-Beckinsale"`
  (matched by the names in the link; the numbers are TMDb ids, which IMDb data doesn't have).
- `--edna-mode` skips superhero movies ("no capes!"), matched by title and by Marvel/DC writer credits (e.g. "based on the Marvel comics by", Stan Lee, Bob Kane).
- Movies that aren't out yet (future or unknown year) are skipped unless you pass `--include-unreleased`;
  `--min-year 2000` keeps the chain to movies from 2000 on.
- `uv run test_stars.py` runs the self-check. Stdlib only, no dependencies.

The IMDb data is licensed for personal, non-commercial use. This code is MIT.
