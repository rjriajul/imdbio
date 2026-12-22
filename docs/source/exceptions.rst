Exceptions
==========

imdbio defines a clean exception hierarchy for predictable error handling.

.. code-block:: python

    from imdbio import GraphQLError, ImdbioError, get_movie

    try:
        movie = get_movie("tt0133093")
    except GraphQLError as e:
        print(f"IMDb's API failed: {e.status_code} {e}")
        print(f"The web page failed too: {e.__cause__}")
    except ImdbioError as e:
        print(f"Generic imdbio error: {e}")

Where the data comes from
-------------------------

Every function asks IMDb's GraphQL API. When that fails, ``get_movie``,
``get_name``, ``get_season_episodes`` and ``get_all_episodes`` try the IMDb web
page instead. If both fail, the API error is raised and the web page error is its
``__cause__``.

Hierarchy
---------

- :class:`~imdbio.exceptions.ImdbioError` (base)
   - :class:`~imdbio.exceptions.HTTPError` — non-200 HTTP responses
      - :class:`~imdbio.exceptions.WAFError` — HTTP 202 from AWS WAF
   - :class:`~imdbio.exceptions.GraphQLError` — GraphQL API failures
   - :class:`~imdbio.exceptions.ParseError` — HTML/JSON parsing failures
