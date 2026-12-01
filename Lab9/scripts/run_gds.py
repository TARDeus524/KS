# -*- coding: utf-8 -*-
"""GDS-аналіз графа: PageRank і Louvain на поняттєвої підмережі карти v2.
Результати зберігаються як властивості вузлів (pagerank, community)."""
import json

from neo4j import GraphDatabase

from kb9 import RESULTS, NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, LOAD_DATE

PROJ_NAME = "mm-concepts"
REL_TYPES = ["HAS_PART", "DEPENDS_ON", "IS_A", "SERVES"]


def main() -> None:
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    out = {"date": LOAD_DATE, "projection": PROJ_NAME, "rel_types": REL_TYPES}

    with driver.session() as s:
        # очистити попередню проекцію
        s.run(f"CALL gds.graph.drop('{PROJ_NAME}', false)").consume()

        stats = s.run(
            f"""CALL gds.graph.project('{PROJ_NAME}', 'Concept',
                $rels) YIELD graphName, nodeCount, relationshipCount
             RETURN graphName, nodeCount, relationshipCount""",
            rels=REL_TYPES).single().data()
        out["projection"] = stats

        # PageRank (stream, потім write)
        pr = [r.data() for r in s.run(f"""CALL gds.pageRank.stream('{PROJ_NAME}')
             YIELD nodeId, score
             WITH gds.util.asNode(nodeId) AS n, score
             RETURN n.name AS concept, round(score, 4) AS pagerank
             ORDER BY pagerank DESC LIMIT 10""")]
        out["pagerank_top10"] = pr
        s.run(f"""CALL gds.pageRank.write('{PROJ_NAME}', {{writeProperty: 'pagerank'}})
             YIELD nodePropertiesWritten""").consume()

        # Louvain (stream, потім write)
        comm = [r.data() for r in s.run(f"""CALL gds.louvain.stream('{PROJ_NAME}',
                 {{relationshipTypes: ['HAS_PART', 'DEPENDS_ON', 'IS_A', 'SERVES'], concurrency: 1}})
             YIELD nodeId, communityId, intermediateCommunityIds
             WITH gds.util.asNode(nodeId) AS n, communityId
             RETURN communityId,
                    collect(n.name) AS members,
                    count(*) AS size
             ORDER BY size DESC""")]
        out["communities"] = [
            {"communityId": c["communityId"], "size": c["size"], "members": c["members"]}
            for c in comm]
        out["community_count"] = len(comm)
        s.run(f"""CALL gds.louvain.write('{PROJ_NAME}',
             {{writeProperty: 'community', concurrency: 1}}) YIELD nodePropertiesWritten""").consume()

        # розподіл спільнот після write
        dist = [r.data() for r in s.run(
            "MATCH (c:Concept) WHERE c.community IS NOT NULL "
            "RETURN c.community AS ci, count(*) AS n ORDER BY n DESC")]
        out["community_distribution"] = dist
        out["pagerank_note"] = (
            "PageRank обчислено спрямованою проекцією (HAS_PART, DEPENDS_ON, IS_A, SERVES);"
            " Louvain — неорієнтованою на тих самих типах зв'язків.")
        out["writeback_check"] = [r.data() for r in s.run(
            "MATCH (c:Concept) WHERE c.pagerank IS NOT NULL RETURN count(*) AS nodes_with_pagerank")]

    driver.close()
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "gds_report.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"top": out["pagerank_top10"][0],
                      "communities": out["community_count"],
                      "written": out["writeback_check"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
