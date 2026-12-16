"""Reference bibliographies for French cycles and their specific editions.

Use dated entries for newly published installments, one row per physical
volume for split editions, and exact series names plus author surnames.
The automatic catalogue lookup still serves series outside these references.
"""
from datetime import date

from app.config import BOOK_MEDIA_TYPES
from app.services import book_identity, isbn, lists
from app.services.series_reference import title_key

GEMMELL = "https://www.bragelonne.fr/blog/les-univers-de-david-gemmell/"
ENCHAINES = "https://www.glenat.com/auteur/joel-callede/"
ROSHAR = "https://www.livredepoche.com/livres-series-les-archives-de-roshar/"

_REFERENCES = (
    ("Les Mondes de Thorgal — Kriss de Valnor", "sente",
     "https://www.thorgal.com/albums/kriss-de-valnor", (
        "Je n’oublie rien !", "La Sentence des Walkyries", "Digne d’une reine", "Alliances",
        "Rouge comme le Raheborg", "L’île des Enfants perdus", "La Montagne du temps", "Le Maître de justice",
    )),
    ("Les Mondes de Thorgal — La Jeunesse", "yann",
     "https://www.thorgal.com/albums/jeunesse-de-thorgal", (
        "Les Trois Sœurs Minkelsönn", "L’Œil d’Odin", "Runa", "Berserkers", "Slive",
        "Le Drakkar des glaces", "La Dent bleue", "Les Deux Bâtards", "Les Larmes de Hel", "Sydönia", "Grym",
    )),
    ("Légende", "swolfs", "https://www.askell.com/BD/Legende.php", (
        "L’Enfant loup", {"title": "Ceux des forêts profondes", "aliases": ("Les Forêts profondes",)},
        "La Grande Battue", "Le Maître des songes", "Hauteterres", "Le Secret des Eïles", "Neiges",
        "De mains de femmes", "Renouveau", "Révolutions", "Dieux nous garde",
    )),
    ("Arthur et les Minimoys", "besson", "https://www.bdfi.net/series/pages/arthur_minimoys.php", (
        "Arthur et les Minimoys", "Arthur et la cité interdite", "Arthur et la vengeance de Maltazar",
        "Arthur et la guerre des deux mondes",
    )),
    ("Power Games", "clancy", "https://www.albin-michel.fr/power-games-tome-7-9782226186409", (
        "Politika", "Ruthless.com", "Ronde furtive", "Frappe biologique", "Guerre froide",
        "Sur le fil du rasoir", "L’heure de vérité",
    )),
    ("Cycle de Drenaï", "gemmell", GEMMELL, (
        "Légende", "Le Roi sur le seuil", "Waylander", "La Quête des héros perdus",
        "Waylander II : Dans le royaume du loup", "Druss la légende", "La Légende de Marche-Mort",
        "Les Guerriers de l’hiver", "Waylander III : Le Héros dans l’ombre", "Loup blanc",
        "Les Épées de la nuit et du jour",
    )),
    ("Rigante", "gemmell", GEMMELL, (
        "L’Épée de l’orage", "Le Faucon de minuit", "Le Cœur de corbeau", "Le Cavalier de l’orage",
    )),
    ("La Reine Faucon", "gemmell", GEMMELL, ("Reine des batailles", "Le Faucon éternel")),
    ("La Belgariade", "eddings",
     "https://www.lisez.com/livres/la-belgariade-tome-5-la-fin-de-partie-de-lenchanteur/9782266174725", (
        "Le Pion blanc des présages", "La Reine des sortilèges", "Le Gambit du magicien",
        "La Tour des maléfices", "La Fin de partie de l’enchanteur",
    )),
    ("La Mallorée", "eddings", "https://www.eole.avh.asso.fr/la-mallor%C3%A9e-05-la-sibylle-de-kell", (
        "Les Gardiens du Ponant", "Le Roi des Murgos", "Le Démon majeur de Karanda",
        "La Sorcière de Darshiva", "La Sibylle de Kell",
    )),
    ("Jurassic Park", "crichton", "https://www.barnesandnoble.com/series/jurassic-park-series", (
        {"title": "Le Parc jurassique", "aliases": ("Jurassic Park",)}, "Le Monde perdu",
    )),
    ("L’Héritage", "paolini", "https://www.paolini.net/works/", (
        "Eragon", "L’Aîné", "Brisingr",
        {"title": "L’Héritage", "aliases": ("L’Héritage ou La Crypte des âmes", "La Crypte des âmes"),
         "comparison_isbn": "9782747028554"},
    )),
    ("Les Chroniques des elfes", "fetjaine", "https://www.bdfi.net/series/pages/chron_elfes.php", (
        "Lliane", "L’Elfe des terres noires", "Le Sang des elfes",
    )),
    ("La Trilogie des elfes", "fetjaine", "https://www.mollat.com/Recherche/Serie/0-68287/la-trilogie-des-elfes", (
        "Le Crépuscule des elfes", "La Nuit des elfes", "L’Heure des elfes",
    )),
    ("Les Chevaliers d’Émeraude", "robillard",
     "https://www2.banq.qc.ca/ressources_en_ligne/bibliographie_quebec/refonte_2016/atvs1549090583590450430.html", (
        "Le Feu dans le ciel", "Les Dragons de l’Empereur noir", "Piège au Royaume des ombres",
        "La Princesse rebelle", "L’Île des lézards", "Le Journal d’Onyx", "L’Enlèvement",
        "Les Dieux déchus", "L’Héritage de Danalieth", "Représailles", "La Justice céleste", "Irianeth",
    )),
    ("Enchaînés — Saison 1", "callede", ENCHAINES, ("Le Tentateur", "Le Corrupteur", "Le Diviseur", "Le Menteur")),
    ("Enchaînés — Saison 2", "callede", ENCHAINES, ("Tourments", "Égarements", "Châtiments", "Jugements")),
    ("L’Assassin royal", "hobb", "https://lassassinroyal.fr/livres/", (
        "L’Apprenti assassin", "L’Assassin du roi", "La Nef du crépuscule", "Le Poison de la vengeance",
        "La Voie magique", "La Reine solitaire", "Le Prophète blanc", "La Secte maudite",
        "Les Secrets de Castelcerf", "Serments et Deuils", "Le Dragon des glaces", "L’Homme noir",
        "Adieux et Retrouvailles",
    )),
    ("Lanfeust de Troy", "arleston", "https://scrin.is/fr/series/150465-lanfeust-de-troy", (
        "L’Ivoire du Magohamoth", "Thanos l’incongru", "Castel Or-Azur", "Le Paladin d’Eckmül",
        "Le Frisson de l’haruspice", "Cixi impératrice", "Les Pétaures se cachent pour mourir",
        "La Bête fabuleuse", "La Forêt noiseuse",
        {"title": "Le Dragon d’Outretemps", "release_date": "2026-11-12", "isbn": "9782302099531"},
    )),
    ("Lanfeust Odyssey", "arleston", "https://www.comics.org/series/125051/", (
        "L’Énigme Or-Azur, partie 1", "L’Énigme Or-Azur, partie 2", "Le Banni d’Eckmül",
        "La Grande Traque", "Le Piège des sables", "Le Delta bilieux", "La Méphitique Armada",
        "Tseu-Hi la Gardienne", "Le Stratège ingénu", "Un destin Karaxastin",
    )),
    ("Lanfeust des Étoiles", "arleston", "https://www.askell.com/Troy/Lanfeust/Etoiles.php", (
        "Un, deux… Troy", "Les Tours de Meirrion", "Les Sables d’Abraxar", "Les Buveurs de mondes",
        "La Chevauchée des bactéries", "Le Râle du flibustier", "Le Secret des Dolphantes",
        "Le Sang des comètes",
    )),
    ("Les Archives de Roshar", "sanderson", ROSHAR, tuple(
        {"title": f"{title}, partie {part}", "series_position": position,
         "series_label": f"{position} (partie {part})", "release_date": release,
         "comparison_isbn": edition}
        for position, title, dates, editions in (
            (1, "La Voie des rois", ("2015-05-20", "2015-06-10"), ("9782253132905", "9782253132912")),
            (2, "Le Livre des Radieux", ("2017-05-10", "2017-05-10"), ("9782253820185", "9782253820192")),
            (3, "Justicière", ("2019-05-02", "2019-06-19"), ("9782253083726", "9782253083733")),
            (4, "Rythme de guerre", ("2021-01-20", "2021-09-15"), (None, None)),
            (5, "Vent et vérité", ("2025-07-02", "2026-01-14"), (None, None)),
        ) for part, (release, edition) in enumerate(zip(dates, editions), 1)
    )),
)

# Exact edition references whose numbering overlaps between printings.
_EDITION_REFERENCES = (
    ("La Chronique des immortels", "eckartsberg", "https://www.bandedessinee.info/Chronique-des-Immortels-La-Bord-du-gouffre-Au-bd", (
        {"title": "Au bord du gouffre, partie 1", "aliases": ("Au bord du gouffre",),
         "comparison_isbn": "9782940334971", "comparison_authors": ("hohlbein",)},
        {"title": "Au bord du gouffre, partie 2", "aliases": ("Au bord du gouffre, 2",),
         "comparison_isbn": "9782888903529"},
        {"title": "Au bord du gouffre, partie 3", "aliases": ("Au bord du gouffre, 3",),
         "comparison_isbn": "9782888903772"},
        {"title": "Le Vampyre, partie 2", "aliases": ("Le Vampire, deuxième partie",),
         "comparison_isbn": "9782888906667"},
        {"title": "Le Coup de grâce, partie 1", "comparison_isbn": "9782888909996",
         "comparison_authors": ("hohlbein",)},
    )),
)


_BY_NAME = {title_key(name): (author, url, volumes) for name, author, url, volumes in _REFERENCES}


def reference_name(key):
    return next((name for name, *_ in _REFERENCES if volume_title(name) == key), "")


def known_series(name, credits):
    entry = _BY_NAME.get(title_key(name))
    return bool(entry and entry[0] in " ".join(credits).split())


# Fixed French runs, including out-of-print books without live product pages.
# Their numbered headings are not aliases for the global duplicate detector.
_RUNS = {
    title_key("Geoff Johns présente Green Lantern — Intégrale"): (
        "https://www.comicsvf.com/fs/22801.php",
        ("9791026810766", "9791026811152", "9791026812043", "9791026814092",
         "9791026811985", "9791026818427", "9791026820741")),
    title_key("New Justice"): ("https://comicsvf.com/fs/20311.php",
        ("9791026816171", "9791026817611", "9791026818816", "9791026818601")),
    title_key("Justice League Dark Rebirth"): (
        "https://www.urban-comics.com/pdf/arcom/ARCOM1ERJUILLET2024URBANCOMICS.pdf#page=2",
        ("9791026816423", "9791026817079", "9791026818557", "9791026818632")),
    title_key("Future State Justice League"): ("https://www.comicsvf.com/fs/20963.php",
        ("9791026821038", "9791026820659")),
    title_key("Batman, la légende"): ("https://www.urban-comics.com/batman-la-legende-neal-adams-serie/",
        ("9782365776707", "9791026821434")),
    title_key("Avengers vs X-Men"): ("https://www.bdbase.fr/editeurs/panini-comics/marvel-pocket",
        ("9791039126045", "9791039126106")),
    title_key("Red Rabbit"): ("https://www.albin-michel.fr/red-rabbit-tome-1-9782226141767",
        ("9782226141767", "9782226141811")),
    title_key("Rainbow Six"): ("https://www.albin-michel.fr/rainbow-six-tome-2-9782226110619",
        ("9782226110602", "9782226110619")),
}


def _confirmed_run(name, local, url, codes):
    confirmed = False
    for row in local:
        fields = dict(row)
        if fields.get("provisional"):
            continue
        pair = isbn.stored_isbn_pair(fields.get("isbn"), fields.get("isbn10"))
        if not pair:
            continue
        if pair[0] not in codes or fields.get("series_position") not in (None, codes.index(pair[0]) + 1):
            return None
        confirmed = True
    if not confirmed:
        return None
    return [
        dict(title=f"{name} — tome {n}", series_position=n, isbn=code, hardcover_book_id=None,
             source="bibliography", reference_url=url, author_key="")
        for n, code in enumerate(codes, 1)
    ]


def for_series(name, local):
    if run := _RUNS.get(title_key(name)):
        return _confirmed_run(name, local, *run)
    entry = _BY_NAME.get(title_key(name))
    if not entry:
        return None
    author, url, volumes = entry
    authors = {title_key(row["authors"] or "") for row in local}
    if not any(author in credit.split() for credit in authors):
        return None
    return [
        {"hardcover_book_id": None, "series_position": position,
         "source": "bibliography", "reference_url": url, "author_key": author,
         **(volume if isinstance(volume, dict) else {"title": volume})}
        for position, volume in enumerate(volumes, 1)
    ]


def volume_title(title):
    return title_key(title.replace("œ", "oe").replace("Œ", "OE"))


def volume_titles(book):
    return {volume_title(title) for title in (book["title"], *book.get("aliases", ()))}


def _comparison_index():
    by_isbn, by_title, by_heading = {}, {}, {}
    for name, author, _, volumes in (*_REFERENCES, *_EDITION_REFERENCES):
        series = volume_title(name)
        for index, value in enumerate(volumes, 1):
            volume = value if isinstance(value, dict) else {"title": value}
            position = volume.get("series_position", index)
            number = volume.get("series_label", str(position))
            identity = (volume["title"], series, number)
            if code := volume.get("comparison_isbn"):
                by_isbn[code] = ((author, *volume.get("comparison_authors", ())), identity)
            for alias in volume_titles(volume):
                by_title.setdefault((author, alias), set()).add(identity)
            if "series_label" not in volume:
                by_heading[(author, series, number)] = identity
    return by_isbn, by_title, by_heading


_COMPARE_ISBN, _COMPARE_TITLE, _COMPARE_HEADING = _comparison_index()


def comparison_volume(title, credit, series, number, code, *, heading=False):
    """Resolve a catalogue title or a numbered heading against the bibliography."""
    tokens = credit.split()
    exact = _COMPARE_ISBN.get(code)
    if exact and (not tokens or any(author in tokens for author in exact[0])):
        return exact[1]
    if heading:
        matches = {_COMPARE_HEADING[key] for author in tokens
                   if (key := (author, series, number)) in _COMPARE_HEADING}
    else:
        matches = {identity for author in tokens for identity in _COMPARE_TITLE.get((author, title), ())
                   if not series or identity[1] == series}
    if len(matches) != 1:
        return None
    identity = next(iter(matches))
    # A textual title that explicitly identifies a part can normalize both
    # the imported compact label and the bibliography's expanded label.
    if number is not None and number != identity[2]:
        rank, _, part = identity[2].partition(" (partie ")
        if not part or number not in (rank, rank + chr(ord("a") - 1 + int(part[:-1]))):
            return None
    return identity


def unassigned_volumes(db):
    placeholders = ", ".join("?" for _ in BOOK_MEDIA_TYPES)
    return db.execute(
        "SELECT i.id, i.title, i.authors, i.owned, i.hardcover_book_id, i.series_position, "
        "i.series_label, i.cover_path, i.publish_year, "
        f"{book_identity.PROVISIONAL_SQL} AS provisional, "
        f"{lists.WISHLISTED_SQL} AS wishlisted FROM items_live i "
        "WHERE COALESCE(TRIM(i.series_name), '') = '' "
        f"AND i.media_type IN ({placeholders})",
        tuple(BOOK_MEDIA_TYPES),
    ).fetchall()


def include_unassigned(books, local, unassigned):
    keys = {(book["author_key"], title) for book in books for title in volume_titles(book)}
    return [*local, *(row for row in unassigned if any(
        (author, volume_title(row["title"])) in keys for author in title_key(row["authors"] or "").split()
    ))]


def released(books):
    if books is None:
        return None
    today = date.today()
    return [book for book in books
            if (not book.get("release_date") or str(book["release_date"]) <= today.isoformat())
            and (not str(book.get("year", "")).isdigit() or int(book["year"]) <= today.year)]
