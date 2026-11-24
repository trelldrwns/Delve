"""Topic clustering (MAIN_PROMPT §9): silhouette per cut, the chosen coarse/fine cuts, the
qualitative cluster labels, and a dendrogram figure. The same clustering as the warehouse job.

Reference point: the topics' own school grouping scored with the same silhouette, and the
adjusted Rand index between the coarse clusters and the schools (do clusters follow schools?).
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from scipy.cluster.hierarchy import dendrogram  # noqa: E402
from sklearn.metrics import adjusted_rand_score, silhouette_score  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from delve.eval.common import results_dir, write  # noqa: E402
from delve.ingest.bronze import Store  # noqa: E402
from delve.warehouse import topic_clusters  # noqa: E402


def run(db: Session, store: Store) -> dict:
    cl = topic_clusters.cluster(db)
    rows, x = topic_clusters.topic_vectors(db)
    school = dict(db.execute(text(
        "select t.id, coalesce(s.name, '-') from topics t left join schools s on s.id = t.school_id"
    )).all())  # fmt: skip
    by_school = [school[r["id"]] for r in rows]
    l1 = [t["cluster_l1"] for t in cl["topics"]]
    school_sil = float(silhouette_score(x, by_school)) if len(set(by_school)) > 1 else None
    clusters = {}
    for t in cl["topics"]:
        clusters.setdefault(t["cluster_l1_label"], []).append(t["name"])

    if len(cl["linkage"]):
        fig, ax = plt.subplots(figsize=(11, 4.5))
        dendrogram(cl["linkage"], labels=[t["name"] for t in cl["topics"]], ax=ax,
                   leaf_rotation=90, leaf_font_size=7, color_threshold=None)  # fmt: skip
        ax.set_ylabel("Ward distance")
        ax.set_title(f"Topic clusters (Ward), coarse cut k={cl['k_l1']}")
        fig.tight_layout()
        fig.savefig(results_dir() / "figures" / "topic_dendrogram.png", dpi=130)
        plt.close(fig)

    table = [
        {"grouping": f"Ward k={cl['k_l1']} (coarse, cluster_l1)",
         "silhouette": cl["silhouette_l1"], "ARI vs schools": adjusted_rand_score(by_school, l1)},
        {"grouping": f"Ward k={cl['k_l2']} (fine, cluster_l2)", "silhouette": cl["silhouette_l2"],
         "ARI vs schools": adjusted_rand_score(by_school, [t["cluster_l2"] for t in cl["topics"]])},
        {"grouping": "Schools (reference)", "silhouette": school_sil, "ARI vs schools": 1.0},
    ]  # fmt: skip
    result = {"topics": len(rows), "silhouette_by_k": cl["scores"], "clusters": clusters,
              "k_l1": cl["k_l1"], "k_l2": cl["k_l2"]}  # fmt: skip
    return write(db, "topics", result, table)
