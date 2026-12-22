People
======

Get person details
------------------

.. code-block:: python

    from imdbio import get_name

    person = get_name("nm0000206")  # Brad Pitt
    print(person.name, person.birth_date, person.death_date)
    print(person.bio, person.primary_profession)
    print(person.knownfor)

Filmography
-----------

.. code-block:: python

    from imdbio import get_filmography

    filmography = get_filmography("nm0000206")
    for role, films in filmography.items():
        print(f"\nRole: {role}")
        for film in films:
            print(f"  {film.title} ({film.year}) [{film.imdbId}]")

The list is complete, however long it is. Appearances as themselves, archive
footage, thanks, production department and additional crew are left out unless
you ask for them with ``roles``:

.. code-block:: python

    from imdbio import CreditRole, get_filmography

    directed = get_filmography("nm0000206", roles=[CreditRole.DIRECTOR])
    shows = get_filmography("nm0000206", roles=["self"])
    everything = get_filmography("nm0000206", roles=CreditRole)

    for film in shows["self"]:
        print(film.title, film.characters)

:func:`~imdbio.services.get_name` returns at most 250 credits per role.
