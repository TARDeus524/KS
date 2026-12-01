# -*- coding: utf-8 -*-
"""Формує звіти R3–R5 із машинних results/*.json."""
import json
from pathlib import Path

from kb9 import DOCS, RESULTS, QUERIES


def load(name):
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join("---" for _ in headers) + "|"]
    out.extend("| " + " | ".join(str(x).replace("|", "\\|").replace("\n", " ")
                                for x in row) + " |" for row in rows)
    return "\n".join(out)


def build_cypher():
    data = load("cypher_results.json")
    lines = ["# Результати виконання запитів Cypher",
             "",
             f"Виконано {data['query_count']} Cypher-запитів у Neo4j; "
             f"ручна звірка за `Lab7/data/individuals.csv`: {data['manual_pass']}/3 пройшла.",
             ""]
    for q in data["queries"]:
        lines += [f"## {q['file']} — {q['cq']}", "",
                  f"**Питання:** {q['question']}", "",
                  f"**Конструкція:** {q['purpose']}", "",
                  "```cypher", q["query"], "```", "",
                  f"**Результат:** {q['count']} рядків; {q['elapsed_ms']:.2f} мс.", "",
                  "```json", json.dumps(q["rows"], ensure_ascii=False, indent=2), "```", ""]
    lines += ["## Незалежна ручна звірка", "",
              "Очікування обчислено окремо з `Lab7/data/individuals.csv`, не з графа Neo4j.", "",
              table(["Перевірка", "Очікувалося", "Cypher", "Статус"],
                    [[k, ", ".join(v["expected"]), ", ".join(v["got"]), v["status"]]
                     for k, v in data["manual_verification"].items()]), ""]
    (DOCS / "cypher_results.md").write_text("\n".join(lines), encoding="utf-8")


def build_gds():
    data = load("gds_report.json")
    lines = ["# Звіт аналізу графа (GDS) і продуктивності", "",
             "## PageRank та Louvain", "",
             f"Проєкція `mm-concepts`: {data['projection']['nodeCount']} вузлів і "
             f"{data['projection']['relationshipCount']} зв'язків типів "
             f"{', '.join(data['rel_types'])}.", "",
             "### Топ-10 PageRank", "",
             table(["№", "Поняття", "PageRank"],
                   [[i, x["concept"], x["pagerank"]]
                    for i, x in enumerate(data["pagerank_top10"], 1)]), "",
             f"Louvain виявив {data['community_count']} спільнот; найбільші:", "",
             table(["ID", "Розмір", "Приклади понять"],
                   [[x["communityId"], x["size"], ", ".join(x["members"][:8])]
                    for x in data["communities"][:4]]), "",
             "Інтерпретація: PageRank вище у понять, що мають багато вхідних зв'язків у "
             "поняттєвій карті; серед топ-10 є «Шлях у станції», «Рейс», «Джерело транспортних даних» і «Зупинка». "
             "Це робочі концепти, які пов'язують опис інфраструктури, розкладу та оперативних даних. "
             "Найбільша спільнота (23 поняття) об'єднує GTFS/Transmodel, маршрут, зупинку, рейс і час у дорозі. "
             "Друга (15 понять) групує оперативне керування, телеметрію, затримки, пасажиропотік та прогнозування. "
             "Окрема спільнота рухомого складу містить автобус, трамвай, тролейбус, метро й узагальнений транспортний засіб. "
             "У цій невеликій карті Louvain також створив одноелементні спільноти; їх не слід трактувати як сталі доменні кластери.", "",
             f"Значення `pagerank` і `community` записані у властивості вузлів `:Concept` "
             f"({data['writeback_check'][0]['nodes_with_pagerank']} вузлів мають PageRank).", "",
             "## PROFILE та індексна оптимізація", "",
             table(["Запит", "До", "Після", "PROFILE observations"], [
                 ["Q06 інтервал", ", ".join(x for x in [o["operator"].split("@")[0] for o in data_profile['queries']['q06_before']['ops'] if "Scan" in o["operator"] or "Seek" in o["operator"] or o["operator"].startswith("Filter")]),
                  ", ".join(x for x in [o["operator"].split("@")[0] for o in data_profile['queries']['q06_after']['ops'] if "Scan" in o["operator"] or "Seek" in o["operator"] or o["operator"].startswith("Filter")]),
                  f"rows: {data_profile['queries']['q06_before']['ops'][-1]['rows']} → {data_profile['queries']['q06_after']['ops'][-1]['rows']}; "
                  f"PROFILE time: {data_profile['queries']['q06_before']['elapsed_ms']} → {data_profile['queries']['q06_after']['elapsed_ms']} ms"],
                 ["Q02 зупинка «Вокзал»", ", ".join(x for x in [o["operator"].split("@")[0] for o in data_profile['queries']['q02_before']['ops'] if "Scan" in o["operator"] or "Seek" in o["operator"] or o["operator"].startswith("Filter")]),
                  ", ".join(x for x in [o["operator"].split("@")[0] for o in data_profile['queries']['q02_after']['ops'] if "Scan" in o["operator"] or "Seek" in o["operator"] or o["operator"].startswith("Filter")]),
                  f"rows: 4 scanned → 1 index entry; PROFILE time: {data_profile['queries']['q02_before']['elapsed_ms']} → {data_profile['queries']['q02_after']['elapsed_ms']} ms"]]), "",
             "Для Q06 створено індекс `:Entity(headwayMinutes)`, для Q02 — `:Entity(stopName)`. "
             "Оптимізовані запити містять `USING INDEX`, що стабільно демонструє `NodeIndexSeekByRange`/`NodeIndexSeek` "
             "замість повного сканування або сканування типу зв'язку. На навчальному графі (169 вузлів) "
             "часи в мілісекундах чутливі до кешу; ключовий доказ — зміна плану PROFILE і кількості рядків.", ""]
    (DOCS / "gds_report.md").write_text("\n".join(lines), encoding="utf-8")


def build_compare():
    data = load("sparql_vs_cypher.json")
    t2c = load("t2c_eval.json")
    lines = ["# Порівняння SPARQL, Cypher і text-to-Cypher", "",
             f"Fuseki містить {data['sparql_triples']} триплетів (kb.ttl + links.ttl). "
             f"П'ять пар запитів порівняно за однаковими питаннями; збіг — {sum(x['match'] for x in data['pairs'])}/5.", "",
             "## SPARQL проти Cypher", "",
             table(["Пара / CQ", "Питання", "SPARQL: рядки / медіана мс / символи",
                    "Cypher: рядки / медіана мс / символи", "Збіг"],
                   [[x["id"] + " / " + x["cq"], x["question"],
                     f"{x['sparql_rows']} / {x['sparql_ms_median']} / {x['sparql_char_len']}",
                     f"{x['cypher_rows']} / {x['cypher_ms_median']} / {x['cypher_char_len']}",
                     "так" if x["match"] else "ні"] for x in data["pairs"]]), "",
             table(["Критерій", "SPARQL", "Cypher"], [
                 ["Читабельність", "Префікси й графові шаблони зрозумілі для RDF-лексики; IRI довгі.", "Компактні шляхи та мітки; простіше читати вузлові переходи."],
                 ["Довжина", "Зазвичай більша через PREFIX/IRI.", "У цих 5 парах коротші запити; виміряно в chars вище."],
                 ["Час", "Медіана 7.26–8.18 мс на локальному Fuseki.", "Медіана 6.96–8.57 мс на локальному Neo4j; мікробенчмарк не узагальнювати."],
                 ["Зручність", "Добре для RDF/OWL і стандартизованих графів.", "Зручно для обходу LPG-шляхів і властивостей вузлів."],
                 ["Обмеження", "RDF-терми й типи задаються трійками; inference залежить від налаштування сховища.", "Немає автоматичного OWL inference; виведені типи імпортовано як мітки; модель прив'язана до LPG."]]), "",
             "Результати п'яти пар збіглися після нормалізації: CQ1 — пересадочні зупинки, CQ2 — маршрути на Вокзалі, "
             "CQ3 — затриманий рейс, CQ9 — затримка понад 10 хв, CQ11 — порядок зупинок рейсу. "
             "Часи виміряні 5 разів; тут подано медіану без окремих мережевих затримок поза локальним викликом.", "",
             "## Text-to-Cypher", "",
             f"Схема в prompt, LIMIT і роль reader перевірені. Сира точність: "
             f"{t2c['raw_correct']}/{t2c['questions']} = {100*t2c['raw_share']:.1f}%; "
             f"після правок: {t2c['final_correct']}/{t2c['questions']} = {100*t2c['final_share']:.1f}%. "
             f"Спроба CREATE відхилена: `{t2c['write_readonly_proof']['neo4j_code']}`.", "",
             table(["ID", "Питання", "Сира відповідь", "Виправлення", "Фінал"],
                   [[x['qid'], x['question'], "так" if x['raw_correct'] else "ні",
                     "—" if not x['human_correction'] else "внесено після перевірки",
                     "так" if x['final_correct'] else "ні"] for x in t2c['rows']]), "",
             "### Аналіз трьох помилок", "",
             "1. **T5 — тип boolean.** Чернетка порівняла `wheelchairAccessible` з рядком `'true'`, тоді як імпорт має boolean. Результат був порожнім; виправлення використало виведену мітку `:AccessibleStop` і повернуло дві очікувані зупинки.",
             "2. **T7 — надто загальна мітка.** `:TransportRoute` включила також трамвайний маршрут, повернувши 4 рейси замість 3 автобусних. Заміна на `:BusRoute` узгодила запит з класом у схемі.",
             "3. **T11 — напрямок зв'язку.** Чернетка задала `Trip <-[:operatesTrip]- Agency`, протилежно до фактичного `Agency -[:operatesTrip]-> Trip`; результат був порожнім. Після виправлення напрямку отримано `Trip_31_0700`.", "",
             "Застосовані обмеження зменшують ризик, але не гарантують семантичну коректність: read-only роль відсікає запис, schema prompt і LIMIT обмежують простір запитів, а результат все одно порівнюється з очікуваними відповідями.", ""]
    (DOCS / "sparql_vs_cypher.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    global data_profile
    data_profile = load("profile_optimization.json")
    build_cypher()
    build_gds()
    build_compare()
    print("docs generated")


if __name__ == "__main__":
    main()
