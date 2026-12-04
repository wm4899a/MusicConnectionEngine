CATEGORY_ROOTS = {
    "person": frozenset({
        "Q5",         # human
        "Q215627",    # person
    }),

    "musical_group": frozenset({
        "Q215380",    # musical group
        "Q9212979",   # musical duo
        "Q5741069",   # rock band
    }),

    "musical_tradition": frozenset({
        "Q188451",    # music genre
        "Q75054287",  # music by country or region
    }),

    "musical_instrument": frozenset({
        "Q34379",     # musical instrument
        "Q110295396", # type of musical instrument
        "Q1254773",   # family of musical instruments
    }),

    "musical_scene": frozenset({
        "Q28820001",  # musical scene
    }),

    "geographic_place": frozenset({
        "Q486972",    # human settlement
        "Q515",       # city
        "Q3957",      # town
        "Q532",       # village
        "Q56061",     # administrative territorial entity
        "Q15284",     # municipality
    }),

    "political_entity": frozenset({
        "Q6256",      # country
        "Q3624078",   # sovereign state
        "Q3024240",   # historical country
        "Q7275",      # state
        "Q1048835",   # political territorial entity
    }),

    "educational_institution": frozenset({
        "Q3914",      # school
        "Q3918",      # university
        "Q184644",    # conservatory
        "Q38723",     # higher education institution
        "Q2385804",   # educational institution
        "Q5341295",   # educational organization
        "Q383092",    # art academy
    }),

    "organization": frozenset({
        "Q43229",     # organization
        "Q708676",    # charitable organization
        "Q163740",    # nonprofit organization
    }),

    "music_industry": frozenset({
        "Q18127",     # record label
        "Q2442401",   # record company
        "Q1542343",   # independent record label
    }),

    "language": frozenset({
        "Q33742",     # natural language
        "Q1288568",   # modern language
        "Q25295",     # language family
    }),

    "occupation": frozenset({
        "Q28640",     # profession
        "Q12737077",  # occupation
        "Q66715801",  # musical profession
    }),

    "historical_event": frozenset({
        "Q1190554",   # occurrence (provisional broad root)
    }),

    "musical_work": frozenset({
        "Q207628",    # composed musical work
    }),
}

# --------------------------------------------------
# ONTOLOGY REFINEMENT
# --------------------------------------------------

CATEGORY_ROOTS["geographic_place"] |= frozenset({
    "Q1093829",   # city in the United States
    "Q1549591",   # big city
    "Q62049",     # county seat
    "Q484170",    # commune of France
    "Q42744322",  # urban municipality in Germany
    "Q15127012",  # town in the United States
    "Q70208",     # municipality of Switzerland
    "Q13218357",  # city of California
    "Q76514543",  # municipality of Georgia
    "Q7830213",   # township of New Jersey
    "Q2911266",   # borough of New Jersey
    "Q180673",    # ceremonial county of England
    "Q23442",     # island
    "Q7897276",   # unparished area
    "Q1620908",   # historical region
    "Q2974552",   # city in New Jersey
    "Q211690",    # London borough
    "Q777120",    # borough of Pennsylvania
    "Q769603",    # non-metropolitan county
})

CATEGORY_ROOTS["language"] |= frozenset({
    "Q33384",     # dialect
    "Q941501",    # language group
})

CATEGORY_ROOTS["occupation"] |= frozenset({
    "Q108300140", # ISCO-08 occupation group
})

CATEGORY_ROOTS["musical_tradition"] |= frozenset({
    "Q12020884",  # musical movement
})

CATEGORY_ROOTS["educational_institution"] |= frozenset({
    "Q1055028",   # college of University of Cambridge
})

# Separate sovereign and historical countries
# from broader political territorial entities.

CATEGORY_ROOTS["political_entity"] = frozenset({
    "Q6256",      # country
    "Q3624078",   # sovereign state
    "Q3024240",   # historical country
})

# Broad occurrences are not necessarily
# historically significant events.

del CATEGORY_ROOTS["historical_event"]

CATEGORY_ROOTS.update({

    "event": frozenset({
        "Q1190554",   # occurrence
    }),

    "historical_period": frozenset({
        "Q11514315",  # historical period
    }),

    "historical_region": frozenset({
        "Q1620908",   # historical region
    }),

    "social_movement": frozenset({
        "Q49773",    # social movement
    }),

    "political_movement": frozenset({
        "Q2738074",  # political movement
    }),

    "cultural_movement": frozenset({
        "Q2198855",  # cultural movement
        "Q3326717",  # literary movement
    }),

    "counterculture": frozenset({
        "Q188976",   # counterculture
    }),

    "migration": frozenset({
        "Q177626",   # human migration
        "Q187668",   # emigration
    }),

    "cultural_heritage": frozenset({
        "Q210272",   # cultural heritage
    }),

    "musical_movement": frozenset({
        "Q12020884", # musical movement
    }),

    "music_technology": frozenset({
        "Q1060750",  # digital audio workstation
    }),

    "musical_concept": frozenset({
        "Q115211517", # musical concept
    }),

    "musical_release": frozenset({
        "Q482994",   # album
    }),

    "media": frozenset({
        "Q5398426",  # television series
        "Q21191270", # television series episode
        "Q3464665",  # television series season
        "Q27787439", # film festival edition
    }),

    "musical_event": frozenset({
        "Q868557",   # music festival
        "Q41582469", # music festival edition
        "Q1955280",  # music competition
        "Q106594041", # annual music competition
        "Q20603222", # classical music competition
    }),

    "structural": frozenset({
        "Q19478619", # metaclass
        "Q24017414", # second-order class
        "Q23958852", # variable-order class
    }),
})