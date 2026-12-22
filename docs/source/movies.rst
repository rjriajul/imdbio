Movies, Series & Episodes
=========================

Searching
---------

Use :func:`~imdbio.services.search_title` to find titles by name:

.. code-block:: python

    from imdbio import search_title, TitleType

    # Basic search
    results = search_title("The Matrix")

    # Exact match
    results = search_title("The Matrix", exact_match=True)

    # Filter by year
    results = search_title("The Matrix", year=1999)

    # Filter by type
    results = search_title("The Matrix", title_type=TitleType.Movies)

    # Multiple types
    results = search_title("The Matrix", title_type=(TitleType.Movies, TitleType.Series))

The result object contains both ``titles`` and ``names``.

Getting movie details
---------------------

.. code-block:: python

    from imdbio import get_movie

    movie = get_movie("tt0133093")

    # Basic info
    print(movie.title, movie.year, movie.rating, movie.kind)
    print(movie.genres, movie.duration, movie.mpaa)
    print(movie.languages, movie.countries)
    print(movie.stars, movie.directors)

    # Place in IMDb's rating list (up to 250 means it is in the Top 250)
    print(movie.top_rank)

    # Cast with characters, and crew by department
    for actor in movie.categories["cast"][:5]:
        print(actor.name, actor.characters)
    print(movie.categories["visual_effects"])

    # Series detection
    if movie.is_series():
        print("Series:", movie.info_series)
    elif movie.is_episode():
        print("Episode:", movie.info_episode)

    # Company credits
    for company in movie.company_credits.get("production", []):
        print(f"  {company.name} ({', '.join(company.countries or [])})")

``get_movie`` returns ``None`` when IMDb has no title with that ID. Each
department holds at most 250 people, and each actor at most 250 characters.

Series and episodes
-------------------

.. code-block:: python

    from imdbio import get_season_episodes, get_all_episodes

    # Episodes for a specific season
    eps = get_season_episodes("tt1520211", season=1)

    # Episodes IMDb has no season number for
    extras = get_season_episodes("tt0436992", season="unknown")

    # All episodes ever
    all_eps = get_all_episodes("tt1520211")
