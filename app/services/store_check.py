"""Read-only bookstore checks. Keep tentative work matches separate from ISBN hits."""
from app.services import book_identity, isbn, library_catalogue, series_list, store_series


def wanted(db, previews):
    """Only verified volume codes, excluding closed series and owned volumes."""
    for card in library_catalogue.acquisitions(db, series_list.series_list(db)):
        # Store a shared strip once, even when ten volumes are missing.
        preview_index = len(previews)
        for i, volume in enumerate(card["volumes"]):
            if volume["status"] == "owned":
                continue
            pair = isbn.stored_isbn_pair(volume.get("isbn"), volume.get("comparison_isbn"))
            if pair:
                if preview_index == len(previews):
                    previews.append({"name": card["name"], "volumes": [
                        store_series.tile(v) for v in card["volumes"]
                    ]})
                yield {"title": volume["title"], "authors": card["name"],
                       "preview": preview_index, "focus": i,
                       "codes": isbn.match_codes(*pair), "status": "buy"}


def compare(db, metadata, code):
    identity = book_identity.volume_identity
    target = identity(metadata, code)
    if not target.author or not target.title:
        return {"status": "unknown"}
    hits = []
    for row in db.execute(
        f"SELECT title, subtitle, authors, series_name, series_position, series_label, isbn, isbn10, {book_identity.PROVISIONAL_SQL} AS provisional "
        "FROM items_live i WHERE owned=1 AND media_type IN ('book', 'comic', 'manga')"
    ):
        other = identity(row)
        if not other.author or other.author != target.author:
            continue
        if target.series and other.series and target.series != other.series:
            continue
        if target.number and other.number and target.number != other.number:
            continue
        same_slot = target.series_slot and target.series_slot == other.series_slot
        if same_slot and target.title != other.title and not (target.heading or other.heading):
            continue
        if not same_slot:
            if target.title != other.title or target.heading or other.heading:
                continue
            if target.number != other.number or target.title in (other.series, target.series):
                continue
        hits.append(row)
    if len(hits) == 1:
        row = hits[0]
        pair = None if row["provisional"] else isbn.stored_isbn_pair(row["isbn"], row["isbn10"])
        status = "possible" if not pair else "owned" if pair[0] == code else "edition"
        return {"status": status, "title": row["title"], "authors": row["authors"]}
    return {"status": "possible" if hits else "unknown", "title": metadata.get("title"), "authors": metadata.get("authors")}
