"""Read-only bookstore checks. Keep tentative work matches separate from ISBN hits."""
from app.services import book_identity, isbn, library_catalogue, series_list


def wanted(db):
    """Only verified volume codes, excluding closed series and owned volumes."""
    for card in library_catalogue.acquisitions(db, series_list.series_list(db)):
        for volume in card["missing"]:
            pair = isbn.stored_isbn_pair(volume.get("isbn"), volume.get("comparison_isbn"))
            if pair:
                yield {"title": volume["title"], "authors": card["name"],
                       "codes": isbn.match_codes(*pair), "status": "buy"}


def compare(db, metadata, code):
    identity = book_identity.volume_identity
    target = identity(metadata, code)
    if not target.author or not target.title:
        return {"status": "unknown"}
    hits = []
    for row in db.execute(
        "SELECT title, authors, series_name, series_position, series_label, isbn, isbn10 "
        "FROM items_live WHERE owned=1 AND media_type IN ('book', 'comic', 'manga')"
    ):
        other = identity(row)
        if not other.author or other.author != target.author:
            continue
        if target.series and other.series and target.series != other.series:
            continue
        if target.number and other.number and target.number != other.number:
            continue
        same_slot = target.series_slot and target.series_slot == other.series_slot
        if not same_slot:
            if target.title != other.title or target.heading or other.heading:
                continue
            if target.number != other.number or target.title in (other.series, target.series):
                continue
        hits.append(row)
    if len(hits) == 1:
        row = hits[0]
        pair = isbn.stored_isbn_pair(row["isbn"], row["isbn10"])
        status = "possible" if not pair else "owned" if pair[0] == code else "edition"
        return {"status": status, "title": row["title"], "authors": row["authors"]}
    return {"status": "unknown", "title": metadata.get("title"), "authors": metadata.get("authors")}
