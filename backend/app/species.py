"""Species visiting feeders and gardens in Central Europe: (Latin name, common names by language, synonyms).

Synonyms also cover proxy species from the AIY birds_V1 classifier labels, since the model does not
know some European birds: Poecile atricapillus (black-capped chickadee, N. America) -> marsh tit,
Certhia americana -> Eurasian treecreeper. Willow tit, crested tit and lesser spotted woodpecker are
not recognized at all: confirm those manually.

To adapt the app to another region, edit this list. It is synced into the database on startup
(new species are added, names and synonyms are updated; species are never deleted).
"""

# The Latin name is the key everywhere (database, API, models). Common names are translations shown
# in the UI; add another language by adding a key here and in frontend/src/i18n.ts.
# "Aves" (birds) is a placeholder for confirming a visit whose species cannot be told; the classifier
# never suggests it.
FEEDER_SPECIES: list[tuple[str, dict[str, str], str]] = [
    ("Aves", {"en": "Unknown", "pl": "nieznany"}, ""),
    ("Parus major", {"en": "Great tit", "pl": "bogatka"}, ""),
    ("Cyanistes caeruleus", {"en": "Eurasian blue tit", "pl": "modraszka"}, "Parus caeruleus"),
    ("Poecile palustris", {"en": "Marsh tit", "pl": "sikora uboga"}, "Parus palustris, Poecile atricapillus"),
    ("Poecile montanus", {"en": "Willow tit", "pl": "czarnogłówka"}, "Parus montanus"),
    ("Periparus ater", {"en": "Coal tit", "pl": "sosnówka"}, "Parus ater"),
    ("Lophophanes cristatus", {"en": "Crested tit", "pl": "czubatka"}, "Parus cristatus"),
    ("Aegithalos caudatus", {"en": "Long-tailed tit", "pl": "raniuszek"}, ""),
    ("Sitta europaea", {"en": "Eurasian nuthatch", "pl": "kowalik"}, ""),
    ("Certhia familiaris", {"en": "Eurasian treecreeper", "pl": "pełzacz leśny"}, "Certhia americana"),
    ("Passer domesticus", {"en": "House sparrow", "pl": "wróbel"}, ""),
    ("Passer montanus", {"en": "Eurasian tree sparrow", "pl": "mazurek"}, ""),
    ("Fringilla coelebs", {"en": "Common chaffinch", "pl": "zięba"}, ""),
    ("Fringilla montifringilla", {"en": "Brambling", "pl": "jer"}, ""),
    ("Chloris chloris", {"en": "European greenfinch", "pl": "dzwoniec"}, "Carduelis chloris"),
    ("Carduelis carduelis", {"en": "European goldfinch", "pl": "szczygieł"}, ""),
    ("Spinus spinus", {"en": "Eurasian siskin", "pl": "czyżyk"}, "Carduelis spinus"),
    ("Linaria cannabina", {"en": "Common linnet", "pl": "makolągwa"}, "Carduelis cannabina"),
    ("Pyrrhula pyrrhula", {"en": "Eurasian bullfinch", "pl": "gil"}, ""),
    ("Coccothraustes coccothraustes", {"en": "Hawfinch", "pl": "grubodziób"}, ""),
    ("Emberiza citrinella", {"en": "Yellowhammer", "pl": "trznadel"}, ""),
    ("Turdus merula", {"en": "Common blackbird", "pl": "kos"}, ""),
    ("Turdus pilaris", {"en": "Fieldfare", "pl": "kwiczoł"}, ""),
    ("Erithacus rubecula", {"en": "European robin", "pl": "rudzik"}, ""),
    ("Phoenicurus ochruros", {"en": "Black redstart", "pl": "kopciuszek"}, ""),
    ("Troglodytes troglodytes", {"en": "Eurasian wren", "pl": "strzyżyk"}, ""),
    ("Prunella modularis", {"en": "Dunnock", "pl": "pokrzywnica"}, ""),
    ("Regulus regulus", {"en": "Goldcrest", "pl": "mysikrólik"}, ""),
    ("Bombycilla garrulus", {"en": "Bohemian waxwing", "pl": "jemiołuszka"}, ""),
    ("Sturnus vulgaris", {"en": "Common starling", "pl": "szpak"}, ""),
    ("Dendrocopos major", {"en": "Great spotted woodpecker", "pl": "dzięcioł duży"}, ""),
    ("Dryobates minor", {"en": "Lesser spotted woodpecker", "pl": "dzięciołek"}, "Dendrocopos minor"),
    ("Garrulus glandarius", {"en": "Eurasian jay", "pl": "sójka"}, ""),
    ("Pica pica", {"en": "Eurasian magpie", "pl": "sroka"}, ""),
    ("Coloeus monedula", {"en": "Western jackdaw", "pl": "kawka"}, "Corvus monedula"),
    ("Columba livia", {"en": "Feral pigeon", "pl": "gołąb miejski"}, "Columba livia domestica"),
    ("Columba palumbus", {"en": "Common wood pigeon", "pl": "grzywacz"}, ""),
    ("Streptopelia decaocto", {"en": "Eurasian collared dove", "pl": "sierpówka"}, ""),
    ("Accipiter nisus", {"en": "Eurasian sparrowhawk", "pl": "krogulec"}, ""),
]
