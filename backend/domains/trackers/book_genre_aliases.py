"""
Tabelle statiche dei generi Libri (alias esatti IT/EN/ES/FR/DE, generi composti, generi generici
e voci non-genere da scartare) usate da `book_genre_taxonomy.py` (v15.10.0).
"""
from __future__ import annotations

from typing import Sequence, Set, Tuple

# (canonical_key, etichetta_italiana, peso_specificita, alias_esatti)
GENRE_DEFS: Sequence[Tuple[str, str, int, Sequence[str]]] = (
    ("giallo", "Giallo", 85, (
        "giallo", "gialli", "mystery", "mystery fiction", "detective", "detectives",
        "mystery & detective", "mystery detective", "poliziesco", "procedure poliziesche",
        "crime", "crime fiction", "giallo classico", "whodunit", "novela de misterio",
        "roman policier", "kriminalroman",
    )),
    ("storia", "Storia", 82, (
        "storia", "storia mondiale", "history", "world history",
        "historia", "historia universal", "histoire", "histoire universelle", "weltgeschichte",
    )),
    ("romanzo_storico", "Romanzo storico", 84, (
        "romanzo storico", "narrativa storica", "historical fiction", "historical",
        "storico", "storica", "novela historica", "sagas", "regency",
    )),
    ("thriller", "Thriller", 78, (
        "thriller", "thrillers", "suspense", "thrillers & suspense", "thrillers suspense",
        "psychological thriller", "thriller psicologico", "psychological", "spy thriller",
        "spionaggio", "espionage", "supernatural thrillers",
    )),
    ("fantasy", "Fantasy", 80, (
        "fantasy", "fantastico", "fantasy fiction", "epic fantasy", "fantasy epico",
        "high fantasy", "urban fantasy", "dark fantasy", "sword and sorcery", "epic",
        "english fantasy fiction", "ficcion fantastica inglesa",
    )),
    ("fantascienza", "Fantascienza", 84, (
        "fantascienza", "science fiction", "sci fi", "scifi", "space opera",
        "cyberpunk", "hard science fiction", "american science fiction",
    )),
    ("distopia", "Distopia", 92, (
        "distopia", "distopico", "dystopian", "dystopian fiction", "dystopia",
        "post apocalyptic", "post apocalittico",
    )),
    ("horror", "Horror", 86, (
        "horror", "orrore", "horror fiction", "gothic", "gotico", "gothic fiction",
        "gothic & horror", "gothic horror", "soprannaturale", "supernatural",
        "occult & supernatural", "occult supernatural", "ghost fiction",
        "ghost stories", "storie di fantasmi", "paranormal fiction",
    )),
    ("rosa", "Rosa", 75, (
        "rosa", "romance", "romanzo rosa", "narrativa rosa", "love stories",
        "romantico", "contemporary romance", "historical romance",
    )),
    ("formazione", "Formazione", 86, (
        "formazione", "romanzo di formazione", "coming of age", "bildungsroman",
    )),
    ("avventura", "Avventura", 72, (
        "avventura", "adventure", "action & adventure", "action adventure",
        "azione e avventura", "adventure fiction", "azione", "action",
    )),
    ("biografia", "Biografia", 82, (
        "biografia", "biografie", "biography", "autobiografia", "autobiography",
        "biography & autobiography", "biography autobiography", "biografie e memorie",
        "memoir", "memorie",
    )),
    ("saggistica", "Saggistica", 70, (
        "saggistica", "saggio", "saggi", "essays", "non fiction", "nonfiction",
        "saggistica generale",
    )),
    ("scienze_sociali", "Scienze sociali", 87, (
        "scienze sociali", "social science", "social sciences", "antropologia",
        "anthropology", "sociologia", "sociology",
    )),
    ("filosofia", "Filosofia", 90, ("filosofia", "philosophy", "etica", "ethics")),
    ("psicologia", "Psicologia", 88, (
        "psicologia", "psychology", "self help", "crescita personale", "self improvement",
    )),
    ("scienza", "Scienza", 88, (
        "scienza", "scienze", "science", "scienza e natura", "science & nature",
        "science nature", "divulgazione scientifica", "popular science",
        "fisica", "physics", "astronomia", "astronomy", "cosmologia", "cosmology",
        "biologia", "biology", "scienze biologiche", "life sciences", "evolution",
        "evoluzione", "quantum theory", "relativity",
    )),
    ("poesia", "Poesia", 90, ("poesia", "poesie", "poetry")),
    ("fumetti", "Fumetti", 88, (
        "fumetti", "fumetto", "comics", "graphic novel", "graphic novels",
        "comics & graphic novels", "comics graphic novels", "fumetti e graphic novel", "manga",
    )),
    ("classici", "Classici", 76, (
        "classici", "classics", "classic", "classic literature", "letteratura classica",
        "classics of literature", "fiction classics",
    )),
    ("ragazzi", "Ragazzi", 74, (
        "ragazzi", "young adult", "young adult fiction", "ya", "juvenile fiction",
        "narrativa per ragazzi", "bambini", "children", "children s books",
    )),
    ("umorismo", "Umorismo", 84, (
        "umorismo", "humor", "humour", "commedia", "comedy", "satira", "satire", "umoristico",
    )),
    ("drammatico", "Drammatico", 72, ("drammatico", "dramma", "drama", "teatro")),
    ("religione", "Religione", 86, (
        "religione", "religion", "spiritualita", "spirituality", "teologia", "theology",
    )),
    ("viaggi", "Viaggi", 85, ("viaggi", "viaggio", "travel", "letteratura di viaggio", "travel writing")),
    ("arte", "Arte", 87, (
        "arte", "art", "architettura", "architecture", "storia dell arte", "art history",
        "musica", "music", "cinema", "performing arts",
    )),
    ("cucina", "Cucina", 89, ("cucina", "cooking", "gastronomia", "food", "ricette", "recipes")),
    ("economia", "Economia", 86, (
        "economia", "economics", "business", "business & economics", "business economics",
        "economia e finanza", "finanza", "finance", "management",
    )),
    ("politica", "Politica", 86, (
        "politica", "politics", "political science", "scienze politiche", "geopolitica", "geopolitics",
    )),
    ("tecnologia", "Tecnologia", 88, (
        "tecnologia", "technology", "informatica", "computers", "computer science",
        "programming", "programmazione", "engineering", "ingegneria",
    )),
    ("critica_letteraria", "Critica letteraria", 89, ("critica letteraria", "literary criticism")),
    ("mistero", "Mistero", 83, ("mistero", "misteri", "enigma", "occulto", "esoterismo")),
)

COMPOUND_DEFS: Sequence[Tuple[Sequence[str], Sequence[str]]] = (
    (("giallo storico", "gialli storici", "historical mystery", "medieval mystery"), ("giallo", "romanzo_storico")),
    (("fantascienza e fantasy", "fantasy e fantascienza", "science fiction & fantasy", "science fiction fantasy", "sci fi & fantasy"), ("fantascienza", "fantasy")),
    (("filosofia politica", "political philosophy"), ("filosofia", "politica")),
    (("storia e politica", "history & politics"), ("storia", "politica")),
    (("paranormal fiction suspense & thriller", "paranormal fiction suspense thriller"), ("horror", "thriller")),
    (("romanzo storico rosa", "historical romance fiction"), ("rosa", "romanzo_storico")),
    (("thriller fantascientifico", "sci fi thriller"), ("thriller", "fantascienza")),
)

# Ombrello "Thriller e gialli": vale 1 solo genere (MAI 2) e assegna "Giallo" SOLO se confermato da un'altra voce
THRILLER_GIALLI_UMBRELLA_RAW: Tuple[str, ...] = (
    "gialli e thriller",
    "thriller e gialli",
    "giallo e thriller",
    "mystery & thriller",
    "mystery thriller",
    "thrillers & mysteries",
)

UMBRELLA_COMPOUND_RAW: Tuple[str, ...] = (
    "fantascienza e fantasy",
    "fantasy e fantascienza",
    "science fiction & fantasy",
    "science fiction fantasy",
    "sci fi & fantasy",
)

GENERIC_DEFS: Sequence[Tuple[str, str, Sequence[str]]] = (
    ("narrativa", "Narrativa", (
        "narrativa", "fiction", "ficcion", "general fiction", "literary fiction", "literary",
        "narrativa letteraria", "narrativa e letteratura", "fiction & literature",
        "narrativa generale", "narrativa contemporanea", "contemporary fiction",
        "narrativa moderna", "romanzo", "romanzi", "novel", "novels", "letteratura",
        "literature", "general", "generale", "italian fiction", "english fiction",
        "american fiction", "french fiction", "english literature", "american literature",
        "italian literature", "romans", "nouvelles", "romance literature", "women",
    )),
    ("libri", "Libri", ("libri", "libro", "books", "book", "ebook", "ebooks", "audiobook", "audiobooks")),
)

NON_GENRE_EXACT: Set[str] = {
    "new york times bestseller", "new york times reviewed", "open library staff picks",
    "hugo award winner", "nebula award winner", "pulitzer prize winner", "nobel prize",
    "large type books", "gift books", "media tie in", "popular works", "popular",
    "english language", "italian language", "french language", "spanish language",
    "german language", "latin language", "translations into english", "translations into italian",
    "italy", "italia", "england", "united states", "france", "spain", "germany", "colorado",
    "london", "rome", "roma", "napoli", "napoles", "middle ages", "20th century", "19th century",
    "21st century", "social life and customs", "social conditions", "social classes",
    "manners and customs", "manners", "interpersonal relations", "human beings", "humans",
    "hombre", "homme", "families", "family", "family life", "friendship", "female friendship",
    "amistad", "brothers and sisters", "sisters", "young women", "young ladies", "poor girls",
    "courtship", "upper class", "entail", "police", "murderers", "assassins", "serial murderers",
    "serial murders", "serial murder investigation", "wizards", "quests", "quete",
    "civilization", "civilisation", "historical chronology", "chronologie historique",
    "technology and civilization", "technologie et civilisation", "church history",
    "historia eclesiastica", "monastic libraries", "medieval libraries", "bibliotecas monasticas",
    "monastic and religious life", "monasticism and religious orders", "monasticismo y vida religiosa",
    "semiotics", "semiotique", "hermetism", "novela didactica", "demonology", "precognition",
    "backstories", "caretakers", "cabin fever", "psychics", "clairvoyance", "topiary", "roque",
    "long now manual for civilization", "wu li xue", "pu ji du wu",
}
