"""OpenAlex works: topic search (per_page=100, abstract required) and batched ID lookups."""

import json

from delve.core.settings import get_settings
from delve.ingest.resolver import normalise_arxiv, normalise_doi, normalise_openalex
from delve.ingest.schema import Parsed, authorship, to_date, work
from delve.ingest.sources.base import Connector
from delve.text.normalise import squash, strip_html

API = "https://api.openalex.org/works"
FROM_PUBLICATION = "2018-01-01"  # recent years first
BATCH = 100  # max IDs per filter


class OpenAlex(Connector):
    source = "openalex"
    rate = 5.0

    def auth_params(self) -> dict:
        key = get_settings().openalex_api_key
        return {"api_key": key} if key else {}

    def search(self, query: str, limit: int, since: str | None = None) -> int:
        """Cursor-page a relevance search. `since` (YYYY-MM-DD) keeps only works published since."""
        # from_updated_date / from_created_date need a paid plan (403 on a free key, 23-11-2026)
        filt = f"has_abstract:true,from_publication_date:{max(FROM_PUBLICATION, since or '')}"
        cursor, got = "*", 0
        while cursor and got < limit:
            data = self.request(
                "GET",
                API,
                params={
                    "search": query,
                    "filter": filt,
                    "per_page": min(BATCH, limit),
                    "cursor": cursor,
                },
            ).json()
            got += len(data["results"])
            cursor = data["meta"].get("next_cursor") if data["results"] else None
        return got

    def by_ids(self, ids: list[str]) -> None:
        for i in range(0, len(ids), BATCH):
            batch = "|".join(ids[i : i + BATCH])
            self.request(
                "GET",
                API,
                params={"filter": f"openalex:{batch},has_abstract:true", "per_page": BATCH},
            )


def rebuild_abstract(inverted: dict | None) -> str | None:
    """OpenAlex ships abstracts as {word: [positions]}; put the words back in order."""
    if not inverted:
        return None
    pos = {i: w for w, idxs in inverted.items() for i in idxs}
    return squash(" ".join(pos[i] for i in sorted(pos)))


def _arxiv_id(w: dict) -> str | None:
    for loc in w.get("locations") or []:
        if a := normalise_arxiv(loc.get("landing_page_url") or ""):
            return a
    return None


def parse(raw: bytes) -> Parsed:
    data = json.loads(raw)
    works, auths, refs = [], [], []
    for w in data.get("results", []):
        wid = normalise_openalex(w["id"])
        primary = w.get("primary_location") or {}
        best_oa = w.get("best_oa_location") or {}
        published = to_date(w.get("publication_date"))
        works.append(
            work(
                source_id=wid,
                title=strip_html(w.get("title") or w.get("display_name")) or "(untitled)",
                abstract=rebuild_abstract(w.get("abstract_inverted_index")),
                year=w.get("publication_year"),
                published=published,
                updated=to_date(w.get("updated_date")),
                venue=((primary.get("source") or {}).get("display_name")),
                language=w.get("language"),
                doi=normalise_doi(w.get("doi")),
                arxiv_id=_arxiv_id(w),
                openalex_id=wid,
                url=primary.get("landing_page_url") or w.get("doi"),
                pdf_url=best_oa.get("pdf_url") or primary.get("pdf_url"),
                cited_by_count=w.get("cited_by_count") or 0,
            )
        )
        for i, a in enumerate(w.get("authorships") or []):
            person = a.get("author") or {}
            name = a.get("raw_author_name") or person.get("display_name")
            if name:
                orcid = (person.get("orcid") or "").rsplit("/", 1)[-1] or None
                auths.append(authorship(wid, i, name, normalise_openalex(person.get("id")), orcid))
        for r in w.get("referenced_works") or []:
            refs.append({"source_id": wid, "cited_openalex_id": normalise_openalex(r)})
    return works, auths, refs
