# -*- coding: utf-8 -*-
"""Генерує claims.csv і summary.md з результатів запусків."""
import csv
import json

from kb9 import CLAIMS, RESULTS


def load(name):
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


def main():
    graph = load("graph_counts.json")
    imp = load("import_log.json")
    cy = load("cypher_results.json")
    gds = load("gds_report.json")
    sparql = load("sparql_vs_cypher.json")
    t2c = load("t2c_eval.json")

    claims = [
        ["C01", f"Граф містить {imp['counts_after_first']['nodes']} вузлів.", "fact", "results/import_log.json", "V2", "verified", "counts_after_first.nodes"],
        ["C02", f"Граф містить {imp['counts_after_first']['rels']} зв'язків.", "fact", "results/import_log.json", "V2", "verified", "counts_after_first.rels"],
        ["C03", f"Створено {len([c for c in imp['constraints'] if c.get('name') in {'concept_id','class_id','entity_id'}])} унікальні обмеження та {len([i for i in imp['indexes'] if i.get('name') in {'concept_name','entity_stop_name','class_label'}])} користувацькі індекси.", "fact", "results/import_log.json", "V2", "verified", "SHOW CONSTRAINTS та SHOW INDEXES"],
        ["C04", "Повторний LOAD CSV/MERGE не змінив числа вузлів і зв'язків.", "fact", "results/import_log.json", "V2", "verified" if imp["idempotent"] else "rejected", f"idempotent={imp['idempotent']}"],
        ["C05", "Повторне створення наявного Concept.id порушило унікальне обмеження.", "fact", "results/import_log.json", "V2", "verified" if bool(imp["constraint_violation"]) else "rejected", imp["constraint_violation"].get("message", "")],
        ["C06", f"У Neo4j виконано {cy['query_count']} запитів Cypher.", "fact", "results/cypher_results.json", "V2", "verified", "кількість рядків queries/*.cypher"],
        ["C07", f"Незалежна ручна звірка пройшла {cy['manual_pass']}/3 рази.", "fact", "results/cypher_results.json", "V2", "verified" if cy["manual_pass"] == 3 else "rejected", json.dumps(cy["manual_verification"], ensure_ascii=False)],
        ["C08", f"PageRank-топ-1: {gds['pagerank_top10'][0]['concept']} ({gds['pagerank_top10'][0]['pagerank']}).", "fact", "results/gds_report.json", "V4", "verified", "pagerank_top10[0]"],
        ["C09", f"Louvain утворив {gds['community_count']} спільнот.", "fact", "results/gds_report.json", "V4", "verified", "community_count"],
        ["C10", f"PageRank записано у {gds['writeback_check'][0]['nodes_with_pagerank']} вузлів :Concept.", "fact", "results/gds_report.json", "V4", "verified", "writeback_check"],
        ["C11", f"Результати SPARQL і Cypher збіглися у {sum(p['match'] for p in sparql['pairs'])}/5 парах.", "fact", "results/sparql_vs_cypher.json", "V4", "verified" if sparql["all_match"] else "rejected", "normalized result-set comparison"],
        ["C12", f"Сирі text-to-Cypher чернетки правильні {t2c['raw_correct']}/{t2c['questions']}.", "fact", "results/t2c_eval.json", "V4", "verified", f"raw_share={t2c['raw_share']}"],
        ["C13", f"Після виправлень правильні {t2c['final_correct']}/{t2c['questions']} відповіді.", "fact", "results/t2c_eval.json", "V4", "verified", f"final_share={t2c['final_share']}"],
        ["C14", "Роль reader заблокувала пробну операцію CREATE.", "fact", "results/t2c_eval.json", "V4", "verified" if t2c["checks"]["read_only_role"] else "rejected", t2c["write_readonly_proof"].get("message", "")],
    ]
    for qid, desc in (("T5", "рядок 'true' порівняно з boolean"),
                      ("T7", "TransportRoute повернув також трамвайний рейс"),
                      ("T11", "обернений напрямок operatesTrip")):
        r = next(x for x in t2c["rows"] if x["qid"] == qid)
        claims.append([f"C{len(claims)+1:02}", f"Сира чернетка {qid} коректно відповідала питанню.",
                       "hypothesis", "llm_log/raw_t2c_output.jsonl", "V4",
                       "verified" if r["raw_correct"] else "rejected",
                       f"{desc}; actual={r['raw_result']}; expected={r['expected']}"])

    CLAIMS.mkdir(exist_ok=True)
    path = CLAIMS / "claims.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "claim", "type", "source", "verification_level", "status", "evidence"])
        w.writerows(claims)
    stats = {s: sum(c[5] == s for c in claims) for s in ("verified", "rejected", "pending")}
    total = len(claims)
    rejected = [c for c in claims if c[5] == "rejected"]
    lines = ["# Підсумок тверджень ЛР9", "",
             f"- Усього: {total}",
             f"- verified: {stats['verified']}",
             f"- rejected: {stats['rejected']}",
             f"- pending: {stats['pending']}",
             f"- Частка підтверджених: {stats['verified']}/{total} = {100*stats['verified']/total:.1f}%", "",
             "## Відхилені твердження", ""]
    lines += [f"- {c[0]}: {c[1]} ({c[6]})" for c in rejected]
    if not rejected:
        lines.append("Відхилених тверджень немає.")
    lines += ["", "Числа та статуси походять із `claims/claims.csv`; технічні рівні V2/V4 наведено відповідно до методу перевірки."]
    (CLAIMS / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"claims: {total}; {stats}")


if __name__ == "__main__":
    main()
