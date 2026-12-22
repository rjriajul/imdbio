"""GraphQL documents sent to IMDb's API."""

_TITLE_FIELDS = """
  id
  titleText { text }
  originalTitleText { text }
  titleType { id }
  releaseYear { year }
  primaryImage { url }
  ratingsSummary { aggregateRating }
  runtime { seconds }
"""

_EPISODE_FIELDS = """
  id
  titleText { text }
  titleType { id }
  releaseYear { year }
  releaseDate { year month day }
  primaryImage { url }
  plot { plotText { plainText } }
  ratingsSummary { aggregateRating voteCount }
  runtime { seconds }
  genres { genres { text } }
  series { episodeNumber { seasonNumber episodeNumber } }
"""

_PAGE_INFO = "pageInfo { hasNextPage endCursor }"

MOVIE_QUERY = """
query Movie($id: ID!) {
  title(id: $id) {
    id
    titleText { text }
    originalTitleText { text }
    titleType { id }
    releaseYear { year endYear }
    releaseDate { year month day country { id text } }
    runtime { seconds }
    primaryImage { url }
    plot { plotText { plainText } }
    ratingsSummary { aggregateRating voteCount topRanking { rank } }
    metacritic { metascore { score } }
    genres { genres { text } }
    interests(first: 50) { edges { node { primaryText { text } } } }
    akas(first: 250) { edges { node { text } } }
    filmingLocations(first: 50) { edges { node { text } } }
    countriesDetails: countriesOfOrigin { countries { id text } }
    spokenLanguages { spokenLanguages { id text } }
    keywords(first: 50) { edges { node { keyword { text { text } } } } }
    primaryVideos(first: 10) { edges { node { id } } }
    certificates(first: 250) {
      edges {
        node {
          rating
          ratingReason
          country { id text }
          ratingsBody { id }
          attributes { text }
        }
      }
    }
    summaries: plots(first: 10, filter: { type: [SUMMARY] }) {
      edges { node { plotText { plaidHtml } } }
    }
    synopses: plots(first: 5, filter: { type: [SYNOPSIS] }) {
      edges { node { plotText { plaidHtml } } }
    }
    wins: awardNominations(first: 1, filter: { wins: WINS_ONLY }) { total }
    nominationsExcludeWins: awardNominations(first: 1, filter: { wins: EXCLUDE_WINS }) {
      total
    }
    prestigiousAwardSummary { wins nominations award { text } }
    productionBudget { budget { amount currency } }
    worldwideGross: lifetimeGross(boxOfficeArea: WORLDWIDE) { total { amount currency } }
    lifetimeGross(boxOfficeArea: DOMESTIC) { total { amount currency } }
    openingWeekendGross(boxOfficeArea: DOMESTIC) {
      gross { total { amount currency } }
    }
    technicalSpecifications {
      soundMixes { items { text } }
      colorations { items { text } }
      aspectRatios { items { aspectRatio attributes { text } } }
      cameras { items { camera } }
      laboratories { items { laboratory } }
      negativeFormats { items { negativeFormat } }
      printedFormats { items { printedFormat } }
      processes { items { process } }
    }
    companyCredits(first: 250) {
      edges {
        node {
          company { id companyText { text } }
          category { id }
          countries { text }
          attributes { text }
          displayableProperty { value { plainText } }
        }
      }
    }
    principalCreditsV2 {
      grouping { groupingId }
      credits { name { id nameText { text } } }
    }
    creditGroupings(first: 100) {
      edges {
        node {
          grouping { groupingId text }
          credits(first: 250) { edges { node { name { id nameText { text } } } } }
        }
      }
    }
    detailedCreditGroupings: creditGroupings(first: 3) {
      edges {
        node {
          grouping { groupingId text }
          credits(first: 250) {
            edges {
              node {
                name { id nameText { text } primaryImage { url } }
                creditedRoles(first: 10) {
                  edges {
                    node {
                      attributes { text }
                      characters(first: 250) { edges { node { name } } }
                    }
                  }
                }
              }
            }
          }
        }
      }
    }
    series {
      series { id titleText { text } originalTitleText { text } }
      episodeNumber { seasonNumber episodeNumber }
    }
    episodes {
      displayableSeasons(first: 250) { edges { node { season } } }
      displayableYears(first: 250) { edges { node { year } } }
    }
  }
}
"""

NAME_QUERY = (
    """
query Person($id: ID!) {
  name(id: $id) {
    id
    nameText { text }
    primaryImage { url }
    bio { text { plainText } }
    height { displayableProperty { value { plainText } } }
    primaryProfessions { category { id } }
    professions { professionCategory { linkedCreditCategory { categoryId } } }
    birthDate { date }
    birthLocation { text }
    deathDate { date }
    deathLocation { text }
    deathReason: deathCause { text }
    knownForFeatureV2: knownForV2 { credits { title { titleText { text } } } }
    creditGroupings(first: 100) {
      edges {
        node {
          grouping { groupingId text }
          credits(first: 250) {
            edges {
              node {
                title {
                  productionStatus { currentProductionStage { id } }
"""
    + _TITLE_FIELDS
    + """
                }
              }
            }
          }
        }
      }
    }
  }
}
"""
)

SEASON_QUERY = (
    """
query Season($id: ID!, $season: String!, $first: Int!, $after: ID) {
  title(id: $id) {
    id
    episodes {
      seasons { number }
      totalEpisodes: episodes(first: 1) { total }
      topTenEpisodes: episodes(first: 10, sort: { by: RATING, order: DESC }) {
        edges { node { id ratingsSummary { aggregateRating voteCount } } }
      }
      episodes(first: $first, after: $after, filter: { includeSeasons: [$season] }) {
"""
    + _PAGE_INFO
    + " edges { node {"
    + _EPISODE_FIELDS
    + "} } } } } }"
)

ALL_EPISODES_QUERY = (
    """
query AllEpisodes($id: ID!, $first: Int!, $after: ID) {
  title(id: $id) {
    episodes {
      episodes(first: $first, after: $after, sort: { by: RELEASE_DATE, order: ASC }) {
"""
    + _PAGE_INFO
    + " edges { node {"
    + _EPISODE_FIELDS
    + "} } } } } }"
)

FILMOGRAPHY_QUERY = (
    """
query Filmography($id: ID!, $roles: [ID!]!, $first: Int!, $after: ID) {
  name(id: $id) {
    credits(first: $first, after: $after, filter: { categories: $roles }) {
"""
    + _PAGE_INFO
    + """
      edges {
        node {
          category { id }
          ... on Cast { characters { name } }
          title {"""
    + _TITLE_FIELDS
    + "} } } } } }"
)

TITLE_EXTRAS_QUERY = """
query TitleExtras($id: ID!) {
  title(id: $id) {
    id
    interests(first: 50) { edges { node { primaryText { text } } } }
    akas(first: 250) {
      edges {
        node {
          title: text
          country { name: text code: id }
          language { name: text code: id }
        }
      }
    }
    parentsGuide {
      categories {
        category { id text }
        guideItems(first: 250) {
          edges { node { isSpoiler text { plaidHtml } } }
        }
        severityBreakdown { votedFor voteType }
      }
    }
  }
}
"""


def _connection_query(root: str, connection: str, fields: str) -> str:
    return f"""
query Connection($id: ID!, $first: Int!, $after: ID) {{
  {root}(id: $id) {{
    {connection}(first: $first, after: $after) {{
      total
      {_PAGE_INFO}
      edges {{ node {{ {fields} }} }}
    }}
  }}
}}
"""


_BRIEF_TITLE_FIELDS = """
  id
  titleText { text }
  originalTitleText { text }
  titleType { id }
  releaseYear { year }
"""

_AWARD_FIELDS = f"""
  isWinner
  award {{ text event {{ text }} eventEdition {{ year }} }}
  category {{ text }}
  notes {{ plainText }}
  awardedEntities {{
    ... on AwardedNames {{
      names {{ id nameText {{ text }} }}
      secondaryAwardTitles {{ title {{ {_BRIEF_TITLE_FIELDS} }} }}
    }}
    ... on AwardedTitles {{
      titles {{ {_BRIEF_TITLE_FIELDS} }}
      secondaryAwardNames {{ name {{ id nameText {{ text }} }} note {{ plainText }} }}
    }}
  }}
"""

TITLE_AWARDS_QUERY = _connection_query("title", "awardNominations", _AWARD_FIELDS)
NAME_AWARDS_QUERY = _connection_query("name", "awardNominations", _AWARD_FIELDS)

QUOTES_QUERY = _connection_query(
    "title",
    "quotes",
    """
  id
  isSpoiler
  interestScore { usersVoted usersInterested }
  lines {
    text
    stageDirection
    characters { character name { id nameText { text } } }
  }
""",
)

TRIVIA_QUERY = _connection_query(
    "title",
    "trivia",
    """
  displayableArticle { body { plaidHtml } }
  interestScore { usersVoted usersInterested }
""",
)

REVIEWS_QUERY = _connection_query(
    "title",
    "reviews",
    """
  spoiler
  summary { originalText }
  text { originalText { plaidHtml } }
  authorRating
  helpfulness { upVotes downVotes }
""",
)

IMAGES_QUERY = _connection_query(
    "title",
    "images",
    f"""
  id
  url
  width
  height
  type
  caption {{ plainText }}
  copyright
  names {{ id nameText {{ text }} }}
  titles {{ {_BRIEF_TITLE_FIELDS} }}
""",
)
