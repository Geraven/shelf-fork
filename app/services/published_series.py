"""Reference bibliographies for French cycles and their specific editions.

Use dated entries for newly published installments, one row per physical
volume for split editions, and exact series names plus author surnames.
The automatic catalogue lookup still serves series outside these references.
"""
from datetime import date

from app.config import BOOK_MEDIA_TYPES
from app.services import lists
from app.services.series_reference import title_key

GEMMELL = "https://www.bragelonne.fr/blog/les-univers-de-david-gemmell/"
ENCHAINES = "https://www.glenat.com/auteur/joel-callede/"
ROSHAR = "https://www.livredepoche.com/livres-series-les-archives-de-roshar/"

_REFERENCES = (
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
    ("L’Héritage", "paolini", "https://www.paolini.net/works/", ("Eragon", "L’Aîné", "Brisingr", "L’Héritage")),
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
         "series_label": f"{position} (partie {part})", "release_date": release}
        for position, title, dates in (
            (1, "La Voie des rois", ("2015-05-20", "2015-06-10")),
            (2, "Le Livre des Radieux", ("2017-05-10", "2017-05-10")),
            (3, "Justicière", ("2019-05-02", "2019-06-19")),
            (4, "Rythme de guerre", ("2021-01-20", "2021-09-15")),
            (5, "Vent et vérité", ("2025-07-02", "2026-01-14")),
        ) for part, release in enumerate(dates, 1)
    )),
)

_BY_NAME = {title_key(name): (author, url, volumes) for name, author, url, volumes in _REFERENCES}


def for_series(name, local):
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


def unassigned_volumes(db):
    placeholders = ", ".join("?" for _ in BOOK_MEDIA_TYPES)
    return db.execute(
        "SELECT i.id, i.title, i.authors, i.owned, i.hardcover_book_id, i.series_position, "
        "i.series_label, i.cover_path, "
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
