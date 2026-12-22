Extras
======

Alternate titles (AKAs)
-----------------------

.. code-block:: python

    from imdbio import get_akas

    akas = get_akas("tt0133093")
    for aka in akas["akas"][:5]:
        print(f"{aka.title} ({aka.country_name})")

User reviews
------------

.. code-block:: python

    from imdbio import get_reviews

    reviews = get_reviews("tt0133093")  # first 50
    for review in reviews[:3]:
        print(f"Rating: {review['authorRating']}/10")
        print(f"Summary: {review['summary']}")
        print(f"Spoiler: {review['spoiler']}")
        print("---")

    more = get_reviews("tt0133093", limit=200)

Trivia
------

.. code-block:: python

    from imdbio import get_trivia

    trivia = get_trivia("tt0133093")  # first 50
    for fact in trivia[:3]:
        print(fact['body'][:200] + "...")

    everything = get_trivia("tt0133093", limit=None)

Quotes
------

.. code-block:: python

    from imdbio import get_quotes

    for quote in get_quotes("tt0133093", limit=5):
        print(quote)
        print("---")

Parental guide
--------------

.. code-block:: python

    from imdbio import get_parental_guide

    pg = get_parental_guide("tt0133093")
    for cat in pg.categories:
        print(cat)
        for txt in cat.category_texts_list(spoiler=True):
            print(f"  - {txt}")

Awards
------

.. code-block:: python

    from imdbio import get_movie

    movie = get_movie("tt0133093")
    if movie.awards:
        print("Wins:", movie.awards.wins)
        print("Nominations:", movie.awards.nominations)
        if movie.awards.prestigious_award:
            print("Prestigious:", movie.awards.prestigious_award)

:func:`~imdbio.services.get_awards` lists every win and nomination of a title,
or of a person when the ID starts with ``nm``:

.. code-block:: python

    from imdbio import get_awards

    for award in get_awards("tt0133093"):
        print(award.year, award.event, award.award, award.category)
        print("Won" if award.is_winner else "Nominated", award.nominees)

    for award in get_awards("nm0000206"):
        print(award, award.titles)

Media gallery
-------------

.. code-block:: python

    from imdbio import get_media_gallery

    gallery = get_media_gallery("tt0133093")  # first 50
    print(f"{len(gallery.items)} of {gallery.total}")
    for item in gallery.items:
        print(item.url, item.type, item.caption)

    everything = get_media_gallery("tt0133093", limit=None)

Interests
---------

.. code-block:: python

    from imdbio import get_all_interests

    interests = get_all_interests("tt0133093")
    print(interests)
