"""Graph statistics for the report (MAIN_PROMPT §8.4): recomputes PageRank on the citation and
member graphs (the same job as `make jobs`) and records nodes, edges, density, top-10 and the
Louvain community count."""

from sqlalchemy.orm import Session

from delve.eval.common import write
from delve.graph import pagerank
from delve.ingest.bronze import Store


def run(db: Session, store: Store) -> dict:
    out = pagerank.run(db)
    table = [
        {
            "graph": name,
            "nodes": g["nodes"],
            "edges": g["edges"],
            "density": g["density"],
            "communities": g.get("communities"),
            "top PageRank": g["top10"][0]["label"] if g["top10"] else None,
        }
        for name, g in (("Citation (papers)", out["citation"]), ("Member", out["member"]))
    ]
    return write(db, "graph", out, table)
