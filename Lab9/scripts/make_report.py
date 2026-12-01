# -*- coding: utf-8 -*-
"""Генерує фінальний звіт ЛР9 у DOCX; PDF/ODT конвертуються окремо."""
import csv
import json
import ast
import shutil
import subprocess
import tempfile
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.section import WD_ORIENT
from docx.shared import Cm, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from kb9 import LAB9, RESULTS, DOCS, CLAIMS, LLM_LOG, QUERIES

OUT_BASE = "СЗтУЗ_Лаб9_Невмержицький_Максим-ФЕІ46"
OUT = LAB9 / f"{OUT_BASE}.docx"


def j(name):
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


def clean(s):
    return str(s).replace("`", "").replace("\r", "")


def shade(cell, fill="E8EEF5"):
    pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    pr.append(shd)


def cell_margins(table, top=55, bottom=55, left=65, right=65):
    pr = table._tbl.tblPr
    mar = OxmlElement("w:tblCellMar")
    for side, val in (("top", top), ("bottom", bottom), ("start", left), ("end", right)):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), str(val))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    pr.append(mar)


def set_repeat_header(row):
    trpr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    trpr.append(el)


def add_caption(doc, text, keep=True):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(5)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = keep
    p.paragraph_format.first_line_indent = Cm(0)
    r = p.add_run(clean(text))
    r.bold = True
    r.font.name = "Times New Roman"
    r.font.size = Pt(12)
    return p


def add_table(doc, headers, rows, size=9, widths=None):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_repeat_header(t.rows[0])
    for i, title in enumerate(headers):
        c = t.rows[0].cells[i]
        c.text = ""
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.0
        r = p.add_run(clean(title))
        r.bold = True
        r.font.name = "Times New Roman"
        r.font.size = Pt(size)
        shade(c)
    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.keep_together = True
            r = p.add_run(clean(val))
            r.font.name = "Times New Roman"
            r.font.size = Pt(size)
        trpr = t.rows[-1]._tr.get_or_add_trPr()
        cs = OxmlElement("w:cantSplit")
        cs.set(qn("w:val"), "true")
        trpr.append(cs)
    if widths:
        for row in t.rows:
            for i, width in enumerate(widths):
                row.cells[i].width = Cm(width)
    cell_margins(t)
    return t


def add_para(doc, text, size=12, bold=False, align=WD_ALIGN_PARAGRAPH.LEFT, after=4):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.line_spacing = 1.0
    r = p.add_run(clean(text))
    r.font.name = "Times New Roman"
    r.font.size = Pt(size)
    r.bold = bold
    return p


def add_code(doc, text, size=8):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.3)
    p.paragraph_format.right_indent = Cm(0.3)
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.keep_together = True
    p.paragraph_format.line_spacing = 1.0
    for i, line in enumerate(str(text).splitlines()):
        r = p.add_run(line)
        r.font.name = "Courier New"
        r.font.size = Pt(size)
        if i < len(str(text).splitlines()) - 1:
            r.add_break()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), "F3F4F5")
    p._p.get_or_add_pPr().append(shd)


def heading(doc, text, level=1):
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(8 if level == 1 else 5)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.line_spacing = 1.0
    r = p.add_run(clean(text))
    r.font.name = "Times New Roman"
    r.font.size = Pt(15 if level == 1 else 13)
    r.bold = True
    r.font.color.rgb = RGBColor(0, 0, 0)
    return p


def step(doc, title, confirmation):
    heading(doc, title, 2)
    add_para(doc, confirmation)


def field_page_number(p):
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    begin = OxmlElement("w:fldChar"); begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText"); instr.set(qn("xml:space"), "preserve"); instr.text = "PAGE"
    sep = OxmlElement("w:fldChar"); sep.set(qn("w:fldCharType"), "separate")
    txt = OxmlElement("w:t"); txt.text = "1"
    end = OxmlElement("w:fldChar"); end.set(qn("w:fldCharType"), "end")
    for x in (begin, instr, sep, txt, end):
        run._r.append(x)
    run.font.name = "Times New Roman"
    run.font.size = Pt(10)


def cover(doc):
    sec = doc.sections[0]
    sec.different_first_page_header_footer = True
    for text in (
        "МІНІСТЕРСТВО ОСВІТИ І НАУКИ УКРАЇНИ",
        "ЛЬВІВСЬКИЙ НАЦІОНАЛЬНИЙ УНІВЕРСИТЕТ ІМЕНІ ІВАНА ФРАНКА",
        "Факультет електроніки та комп’ютерних технологій",
        "Кафедра системного проєктування",
    ):
        add_para(doc, text, size=12, align=WD_ALIGN_PARAGRAPH.CENTER, after=3)
    for _ in range(4):
        add_para(doc, "", size=12, after=4)
    add_para(doc, "ЗВІТ", size=16, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_para(doc, "до лабораторної роботи №9", size=14, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_para(doc, "«Графова база знань у Neo4j»", size=16, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after=8)
    add_para(doc, "з дисципліни «Сховища знань та управління знаннями»", size=12, align=WD_ALIGN_PARAGRAPH.CENTER)
    for _ in range(5):
        add_para(doc, "", size=12, after=5)
    add_para(doc, "Виконав: студент групи ФЕІ-46с", align=WD_ALIGN_PARAGRAPH.RIGHT)
    add_para(doc, "Невмержицький Максим Миколайович", align=WD_ALIGN_PARAGRAPH.RIGHT)
    add_para(doc, "Перевірив: ____________________", align=WD_ALIGN_PARAGRAPH.RIGHT)
    for _ in range(4):
        add_para(doc, "", size=12, after=4)
    add_para(doc, "Львів — 2026", align=WD_ALIGN_PARAGRAPH.CENTER)
    doc.add_page_break()
    field_page_number(sec.footer.paragraphs[0])


def build():
    graph = j("graph_counts.json")
    imp = j("import_log.json")
    cy = j("cypher_results.json")
    gds = j("gds_report.json")
    profile = j("profile_optimization.json")
    compare = j("sparql_vs_cypher.json")
    t2c = j("t2c_eval.json")
    claims = list(csv.DictReader((CLAIMS / "claims.csv").open(encoding="utf-8-sig")))
    doc = Document()
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.PORTRAIT
    sec.page_width = Cm(21)
    sec.page_height = Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2)
    sec.top_margin = sec.bottom_margin = Cm(2)
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12)
    normal.paragraph_format.space_after = Pt(3)
    normal.paragraph_format.line_spacing = 1.0
    cover(doc)

    heading(doc, "Мета роботи")
    add_para(doc, "Спроєктувати графову схему під компетентнісні питання, імпортувати знання в Neo4j, забезпечити цілісність обмеженнями та індексами, виконати запити Cypher і аналіз графа GDS, а також порівняти LPG із SPARQL та оцінити text-to-Cypher.")
    heading(doc, "Хід роботи")
    add_para(doc, "Робота продовжує модель міської мобільності з лабораторних робіт №6–8. Дані карти понять, OWL/ABox і GTFS перетворено у LPG; запити перевірено виконанням у Neo4j 5.26.1, а SPARQL — у Fuseki 4.10.0.")
    add_para(doc, "Використано Python 3.14, Neo4j Python Driver 6.4.1, APOC Core 5.26.1, GDS 2.20.0, RDFLib 7.6.0 та Apache Jena Fuseki 4.10.0.")
    add_caption(doc, "Таблиця 1 — Основні артефакти лабораторної роботи")
    add_table(doc, ["Результат", "Артефакти", "Джерело перевірки"], [
        ["R1. Схема", "docs/graph_schema.png; docs/cq_mapping.md", "результати побудови LPG"],
        ["R2. Імпорт", "data/*.csv; import/*.cypher", "results/import_log.json"],
        ["R3. Cypher", "queries/*.cypher; docs/cypher_results.md", "results/cypher_results.json"],
        ["R4. GDS/PROFILE", "docs/gds_report.md", "results/gds_report.json; profile_optimization.json"],
        ["R5. Порівняння", "docs/sparql_vs_cypher.md; tests/t2c_questions.jsonl", "results/sparql_vs_cypher.json; t2c_eval.json"],
    ], size=9)

    # R1
    heading(doc, "Результат 1. Графова схема під CQ")
    relationship_types = len(graph["concept_types"]) + len(graph["entity_types"]) + 2
    step(doc, "Крок 1. Побудова схеми", f"LPG-схема містить {graph['nodes_total']} вузлів: {graph['nodes_concepts']} Concept, {graph['nodes_classes']} Class і {graph['nodes_entities']} Entity. У моделі задано {relationship_types} типи зв'язків; схема також показує властивості походження.")
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(DOCS / "graph_schema.png"), width=Cm(16.5))
    add_caption(doc, "Рисунок 1 — Графова схема міської мобільності у Neo4j", keep=False)

    step(doc, "Крок 2. Відображення CQ на Cypher-шляхи", "У таблиці наведено 12 компетентнісних питань і відповідні шляхи; запити CQ1–CQ10 успадковано з ЛР7, CQ11–CQ12 доповнюють модель змінною довжиною та shortestPath.")
    cq_rows = [
        ["CQ1", "Пересадочні зупинки", "(s:InterchangeStop)"],
        ["CQ2", "Маршрути на Вокзалі", "(r:TransportRoute)-[:servesStop]->(s:Stop {stopName})"],
        ["CQ3", "Затриманий рейс", "(t:Trip)-[:hasState]->(st:DelayedState)"],
        ["CQ4", "Вплив затору", "(seg)-[:hasEvent]->(c:Congestion)-[:affectsTrip]->(t:Trip)"],
        ["CQ5", "Доступні зупинки", "(s:AccessibleStop) / wheelchairAccessible=true"],
        ["CQ6", "Інтервал ≤ 10 хв", "(f:Frequency)-[:frequencyOfRoute]->(r) WHERE f.headwayMinutes<=10"],
        ["CQ7", "Автобусні рейси", "(t:Trip)-[:tripOfRoute]->(r:BusRoute)"],
        ["CQ8", "Прогноз і рекомендація", "(fc:Forecast)<-[:basedOnForecast]-(d)-[:hasRecommendation]->(rec)"],
        ["CQ9", "Затримка > 10 хв", "(d:Delay)-[:measurementOf]->(t:Trip) WHERE d.delayMinutes>10"],
        ["CQ10", "Джерела даних", "(ds:Entity)-[:datasetDescribes]->(n:TransportNetwork)"],
        ["CQ11", "Непрямі залежності", "(a:Concept)<-[:DEPENDS_ON*1..4]-(x:Concept)"],
        ["CQ12", "Найкоротший шлях", "shortestPath((rec:Recommendation)-[*..6]-(r:TransportRoute))"],
    ]
    add_caption(doc, "Таблиця 2 — Відповідність CQ шаблонам шляхів Cypher")
    add_table(doc, ["CQ", "Питання", "Шаблон"], cq_rows, size=8)

    step(doc, "Крок 3. Властивості походження", "На зв'язках передбачено source, confidence і validFrom; для зв'язків карти v2 додано evidence та status. Дати validFrom взято зі знімків ЛР6–8 і календаря GTFS.")
    add_caption(doc, "Таблиця 3 — Властивості походження зв'язків")
    add_table(doc, ["Властивість", "Значення", "Приклад"], [
        ["source", "джерело твердження", "ЛР6: Експертна карта v2; ЛР7: data/individuals.csv"],
        ["confidence", "числова впевненість", "значення карти v2 з triples_final.csv; 1.0 для ABox"],
        ["validFrom", "дата початку чинності", "2026-10-27 (карта/знімок); 2026-01-01 (календар)"],
        ["evidence, status", "доказ і статус", "цитата; verified — для карти v2"],
    ], size=9)

    step(doc, "Крок 4. Порівняння з онтологією ЛР7", "OWL-конструкції трансформовано у мітки, властивості вузлів і типи зв'язків. OWL-обмеження та inference не запускаються в LPG-запиті; матеріалізовані висновки HermiT перенесено як додаткові мітки.")
    add_caption(doc, "Таблиця 4 — Відображення OWL у LPG")
    add_table(doc, ["ЛР7 OWL/RDF", "Neo4j LPG", "Пояснення"], [
        ["owl:Class (62)", ":Class вузли", "окремі сутності класів"],
        ["rdfs:subClassOf (57)", ":SUBCLASS_OF", "прямі зв'язки класів"],
        ["rdf:type", "мітки вузлів", "кілька типів — кілька міток"],
        ["ObjectProperty (105 фактичних ребер)", "типізований зв'язок", "напр. servesStop, hasTrip"],
        ["DatatypeProperty (73 твердження)", "властивість вузла", "напр. stopName, delayMinutes"],
        ["InverseOf", "обидва напрями явно", "LPG не виводить inverse автоматично"],
        ["OWL restrictions", "не перенесено", "частину висновків матеріалізовано у мітках"],
    ], size=8)
    add_para(doc, f"Висновок за результатом 1. Побудовано LPG із трьома родинами вузлів, більш ніж шістьма конкретними мітками та {relationship_types} типами зв'язків. Для 12 CQ задано шаблони Cypher; походження знань відображено на ребрах.")

    # R2
    heading(doc, "Результат 2. Імпорт, обмеження та індекси")
    step(doc, "Крок 1. Підготовка CSV", f"Підготовлено {graph['nodes_total']} вузлів і {graph['rels_total']} зв'язків: {graph['nodes_concepts']} понять, {graph['nodes_classes']} класів, {graph['nodes_entities']} ABox-сутностей.")
    add_caption(doc, "Таблиця 5 — Файли імпорту та розміри")
    add_table(doc, ["Файл", "Рядків даних"], [
        ["data/nodes_concepts.csv", str(graph["nodes_concepts"])],
        ["data/nodes_classes.csv", str(graph["nodes_classes"])],
        ["data/nodes_entities.csv", str(graph["nodes_entities"])],
        ["data/rels_concepts.csv", str(graph["rels_concepts"])],
        ["data/rels_ontology.csv", str(graph["rels_subclass_of"])],
        ["data/rels_formalized.csv", str(graph["rels_formalized"])],
        ["data/rels_entity.csv", str(graph["rels_entities"])],
    ], size=9)

    user_indexes = [x for x in imp["indexes"] if x.get("name") in {"concept_name", "entity_stop_name", "class_label"}]
    user_constraints = [x for x in imp["constraints"] if x.get("name") in {"concept_id", "class_id", "entity_id"}]
    step(doc, "Крок 2. Обмеження та індекси", f"SHOW CONSTRAINTS підтвердив {len(user_constraints)} унікальні обмеження; SHOW INDEXES показав {len(user_indexes)} користувацькі індекси (окремо від системних індексів Neo4j).")
    add_caption(doc, "Таблиця 6 — Створені обмеження та користувацькі індекси")
    def index_properties(index):
        value = index.get("properties", "")
        if isinstance(value, list):
            return ", ".join(value)
        try:
            parsed = ast.literal_eval(value)
            return ", ".join(parsed) if isinstance(parsed, list) else str(parsed)
        except (ValueError, SyntaxError, TypeError):
            return str(value)
    add_table(doc, ["Тип", "Назва", "Ключ"], [
        ["Обмеження", "concept_id", "Concept.id"],
        ["Обмеження", "class_id", "Class.id"],
        ["Обмеження", "entity_id", "Entity.id"],
    ] + [["Індекс", x.get("name", ""), index_properties(x)] for x in user_indexes], size=8)

    step(doc, "Крок 3. Ідемпотентність", f"Повторний запуск LOAD CSV/MERGE дав ті самі числа: {imp['counts_after_first']['nodes']} вузлів і {imp['counts_after_first']['rels']} зв'язків; idempotent={imp['idempotent']}.")
    add_caption(doc, "Таблиця 7 — Кількості до та після повторного імпорту")
    add_table(doc, ["Вимір", "Перший імпорт", "Повторний імпорт", "Результат"], [
        ["Вузли", str(imp["counts_after_first"]["nodes"]), str(imp["counts_after_second"]["nodes"]), "без змін"],
        ["Зв'язки", str(imp["counts_after_first"]["rels"]), str(imp["counts_after_second"]["rels"]), "без змін"],
    ], size=9)

    step(doc, "Крок 4. Перевірка унікальності", "Створення Concept з уже зайнятим id завершилося ConstraintValidationFailed; тестовий вузол не залишено в графі.")
    add_code(doc, imp["constraint_violation"].get("message", ""), size=8)
    add_para(doc, f"Висновок за результатом 2. CSV завантажено через LOAD CSV/MERGE. Перевірки зафіксували {imp['counts_after_first']['nodes']} вузлів, {imp['counts_after_first']['rels']} зв'язків, {len(user_constraints)} унікальні обмеження, {len(user_indexes)} явні індекси та стабільні кількості після повторного імпорту.")

    # R3
    heading(doc, "Результат 3. Запити Cypher")
    step(doc, "Крок 1. Запити з потрібними конструкціями", f"Виконано {cy['query_count']} запитів: змінні шляхи, shortestPath, агрегації, фільтри, OPTIONAL MATCH і WITH.")
    add_caption(doc, "Таблиця 8 — Запити, CQ, результат та інтерпретація")
    add_table(doc, ["Запит / CQ", "Питання", "Рядки", "Час, мс", "Інтерпретація"], [
        [q["file"][:3].upper(), (q.get("cq") or "") + ": " + (q.get("question") or ""),
         str(q["count"]), f"{q['elapsed_ms']:.2f}", q.get("purpose") or ""]
        for q in cy["queries"]
    ], size=7.5)
    step(doc, "Крок 2. Результати та інтерпретація", "Для кожного запиту записано фактичний набір рядків у results/cypher_results.json і пояснення у docs/cypher_results.md; наведена таблиця містить усі 15 запитів.")
    qres = {q["file"]: q for q in cy["queries"]}
    add_caption(doc, "Таблиця 9 — Фактичні відповіді Cypher (довгі шляхи наведено фрагментом)")
    result_rows = []
    for q in cy["queries"]:
        raw = json.dumps(q["rows"], ensure_ascii=False)
        if q["file"] == "q12_impact_dependencies.cypher":
            raw = "10 шляхів; приклади: " + json.dumps(q["rows"][:2], ensure_ascii=False) + "; повний набір — results/cypher_results.json"
        elif len(raw) > 260:
            raw = raw[:255] + "…; повний набір — results/cypher_results.json"
        result_rows.append([q["file"][:3].upper(), raw])
    add_table(doc, ["Запит", "Фактична відповідь"], result_rows, size=7)
    impact_depth = max((r.get("depth", 0) for q in cy["queries"] if q["file"] == "q12_impact_dependencies.cypher" for r in q["rows"]), default=0)
    step(doc, "Крок 3. Аналіз впливу", f"Два окремі запити аналізують вплив події на операційний підграф і багаторівневі залежності понять; максимальна фактична глибина другого — {impact_depth}.")
    add_code(doc, (QUERIES / "q11_impact_congestion.cypher").read_text(encoding="utf-8") + "\n" +
             (QUERIES / "q12_impact_dependencies.cypher").read_text(encoding="utf-8"), size=7.5)
    step(doc, "Крок 4. Ручна перевірка", f"Три запити незалежно звірено з Lab7/data/individuals.csv; статус PASS отримали {cy['manual_pass']}/3.")
    add_caption(doc, "Таблиця 10 — Ручна звірка на ABox")
    add_table(doc, ["Перевірка", "Очікувано з CSV", "Cypher", "Статус"], [
        [k, ", ".join(v["expected"]), ", ".join(v["got"]), v["status"]]
        for k, v in cy["manual_verification"].items()
    ], size=8)
    add_para(doc, "Висновок за результатом 3. Запити повернули очікувані факти для пересадочних зупинок, маршрутів, затримок і рекомендацій. Три вибрані відповіді незалежно звірені з вихідним CSV ABox.")

    # R4
    heading(doc, "Результат 4. Аналіз графа та продуктивність")
    step(doc, "Крок 1. PageRank і Louvain", f"GDS-проєкція містить {gds['projection']['nodeCount']} понять і {gds['projection']['relationshipCount']} зв'язків. PageRank пораховано для топ-10, Louvain виявив {gds['community_count']} спільнот.")
    add_caption(doc, "Таблиця 11 — Топ-10 понять PageRank")
    add_table(doc, ["№", "Поняття", "PageRank"], [
        [str(i), x["concept"], str(x["pagerank"])]
        for i, x in enumerate(gds["pagerank_top10"], 1)
    ], size=9)
    add_caption(doc, "Таблиця 12 — Найбільші спільноти Louvain")
    add_table(doc, ["Community ID", "Розмір", "Частина складу"], [
        [str(x["communityId"]), str(x["size"]), ", ".join(x["members"][:10])]
        for x in gds["communities"][:4]
    ], size=8)
    step(doc, "Крок 2. Інтерпретація", "Вищий PageRank отримали поняття, які займають центральне місце у зв'язках карти. Louvain згрупував предметну область на доменні кластери транспортної мережі та розкладу, оперативної аналітики і рухомого складу.")
    add_para(doc, "«Шлях у станції», «Рейс», «Джерело транспортних даних» і «Зупинка» пов'язують інфраструктуру, розклад і спостереження. Найбільші спільноти містять GTFS/Transmodel/маршрути/зупинки (23 поняття) та диспетчеризацію/телеметрію/затримки/прогнозування (15 понять). Окрема група з п'яти понять об'єднує типи рухомого складу. Одиничні спільноти для малих або ізольованих понять не є статистично стійким доменним поділом. Отже, метрики допомагають знаходити ядро карти та перевіряти, чи з'єднані її тематичні частини.")
    step(doc, "Крок 3. PROFILE і оптимізація", "Для Q02 і Q06 знято плани PROFILE до та після створення індексів; у післяпланах з'явилися NodeIndexSeek і NodeIndexSeekByRange.")
    add_caption(doc, "Таблиця 13 — Плани PROFILE до та після оптимізації")
    def ops(key):
        return profile["queries"][key]["ops"]
    add_table(doc, ["Запит", "Оператор до", "Оператор після", "Час до/після, мс"], [
        ["Q06 headway", ", ".join(o["operator"].split("@")[0] for o in ops("q06_before") if "Scan" in o["operator"] or "Seek" in o["operator"]),
         ", ".join(o["operator"].split("@")[0] for o in ops("q06_after") if "Scan" in o["operator"] or "Seek" in o["operator"]),
         f"{profile['queries']['q06_before']['elapsed_ms']} / {profile['queries']['q06_after']['elapsed_ms']}"],
        ["Q02 stopName", ", ".join(o["operator"].split("@")[0] for o in ops("q02_before") if "Scan" in o["operator"] or "Seek" in o["operator"]),
         ", ".join(o["operator"].split("@")[0] for o in ops("q02_after") if "Scan" in o["operator"] or "Seek" in o["operator"]),
         f"{profile['queries']['q02_before']['elapsed_ms']} / {profile['queries']['q02_after']['elapsed_ms']}"]
    ], size=8)
    community_nodes = sum(x["n"] for x in gds["community_distribution"])
    step(doc, "Крок 4. Запис результатів GDS", f"PageRank і community записані у вузли :Concept; у графі є {gds['writeback_check'][0]['nodes_with_pagerank']} вузлів з pagerank. Розподіл community охоплює {community_nodes} понять.")
    add_para(doc, "Висновок за результатом 4. На проєкції з 55 вузлів PageRank і Louvain дали інтерпретовані кластери, значення збережені у графі. Індекси переводять вузловий пошук на індексні оператори; малі абсолютні часи PROFILE залежать від кешу.")

    # R5
    heading(doc, "Результат 5. Порівняння зі SPARQL та text-to-Cypher")
    step(doc, "Крок 1. П'ять пар SPARQL і Cypher", f"Порівняно 5 однакових питань у Fuseki та Neo4j; збіг нормалізованих наборів відповідей — {sum(x['match'] for x in compare['pairs'])}/5.")
    add_caption(doc, "Таблиця 14 — Результати парних запитів")
    add_table(doc, ["CQ / питання", "SPARQL рядки/мс", "Cypher рядки/мс", "Збіг"], [
        [x["cq"] + ": " + x["question"], f"{x['sparql_rows']} / {x['sparql_ms_median']}",
         f"{x['cypher_rows']} / {x['cypher_ms_median']}", "так" if x["match"] else "ні"]
        for x in compare["pairs"]
    ], size=8)
    step(doc, "Крок 2. Порівняння мов", "На вибірці з п'яти питань SPARQL-запити довші через префікси та IRI, а Cypher компактніше описує LPG-шляхи. Час наведено як медіану п'яти локальних прогонів і не узагальнюється на більші графи.")
    add_caption(doc, "Таблиця 15 — Порівняння читабельності, довжини, часу, зручності та обмежень")
    add_table(doc, ["Критерій", "SPARQL", "Cypher"], [
        ["Читабельність", "Стандартні RDF-шаблони, але префікси/IRI збільшують запис.", "Короткі шляхи за мітками та типами ребер."],
        ["Довжина", f"{min(x['sparql_char_len'] for x in compare['pairs'])}–{max(x['sparql_char_len'] for x in compare['pairs'])} символів для парної вибірки.", f"{min(x['cypher_char_len'] for x in compare['pairs'])}–{max(x['cypher_char_len'] for x in compare['pairs'])} символів для парної вибірки."],
        ["Час", f"медіана {min(x['sparql_ms_median'] for x in compare['pairs']):.2f}–{max(x['sparql_ms_median'] for x in compare['pairs']):.2f} мс.", f"медіана {min(x['cypher_ms_median'] for x in compare['pairs']):.2f}–{max(x['cypher_ms_median'] for x in compare['pairs']):.2f} мс у цьому прогоні."],
        ["Зручність", "RDF/OWL, сумісність із семантичними даними.", "Обхід LPG-шляхів та агрегації графа."],
        ["Обмеження", "Inference задається можливостями сховища.", "OWL inference не виконується автоматично; висновки матеріалізовано."],
    ], size=8)
    step(doc, "Крок 3. Text-to-Cypher та read-only роль", "12 питань передано генератору з описом схеми; кожен кандидат містив LIMIT. Neo4j-користувач з роллю reader виконав читальні запити, а пробний CREATE завершився відмовою.")
    add_code(doc, t2c["write_readonly_proof"].get("message", ""), size=7.5)
    step(doc, "Крок 4. Метрика та помилки", f"Сира коректність становить {t2c['raw_correct']}/{t2c['questions']} = {100*t2c['raw_share']:.1f}%; після виправлень — {t2c['final_correct']}/{t2c['questions']} = {100*t2c['final_share']:.1f}%. Три помилки: boolean порівняно з рядком (T5), надто загальна мітка (T7), обернений напрямок operatesTrip (T11).")
    add_caption(doc, "Таблиця 16 — Результат text-to-Cypher для 12 питань")
    add_table(doc, ["ID", "Питання", "Сире", "Після перевірки"], [
        [x["qid"], x["question"], "коректно" if x["raw_correct"] else "помилка",
         "коректно" if x["final_correct"] else "помилка"] for x in t2c["rows"]
    ], size=7.5)
    add_para(doc, "Використання генеративної моделі задекларовано; схема prompt, сирий вихід і рішення збережено у llm_log/. Сирі кандидати не редагувалися; три правки наведено окремо та підтверджено виконанням у Neo4j.")
    add_para(doc, "Висновок за результатом 5. Усі п'ять пар SPARQL/Cypher повернули однакові відповіді. Text-to-Cypher досяг 75.0% коректності до правок і 100.0% після верифікації; роль reader, перевірка схеми й LIMIT знижують ризик некоректних або записувальних запитів.")

    # Claims and sources
    heading(doc, "Твердження та джерела")
    verified = sum(c["status"] == "verified" for c in claims)
    rejected = sum(c["status"] == "rejected" for c in claims)
    pending = sum(c["status"] == "pending" for c in claims)
    add_para(doc, f"Усього тверджень: {len(claims)}; verified — {verified}; rejected — {rejected}; pending — {pending}; частка підтверджених — {100*verified/len(claims):.1f}%. Відхилені твердження стосуються некоректних сирих чернеток T5, T7 і T11; кожну виправлено після виконання.", size=10)
    add_caption(doc, "Таблиця 17 — Перевірені й відхилені твердження")
    add_table(doc, ["ID", "Твердження", "Рівень", "Статус", "Доказ"], [
        [c["id"], c["claim"], c["verification_level"], c["status"],
         (c["evidence"][:90] + "…") if len(c["evidence"]) > 90 else c["evidence"]]
        for c in claims
    ], size=7.5)
    add_caption(doc, "Таблиця 18 — Джерела")
    add_table(doc, ["Джерело", "Використання"], [
        ["ЛР6/models/triples_final.csv", "55 понять, 106 верифікованих зв'язків карти v2; source для Concept ребер."],
        ["ЛР7/models/onto.owl; models/onto_data.ttl; data/individuals.csv", "Класи, таксономія, типи, фактичні властивості та ручні очікування."],
        ["ЛР8/data/kb.ttl; data/links.ttl", "RDF-граф для LPG і Fuseki/SPARQL."],
        ["Neo4j Cypher Manual 5; Graph Data Science documentation", "Cypher 5.26, PROFILE, PageRank, Louvain; neo4j.com/docs/cypher-manual/5/ та neo4j.com/docs/graph-data-science/ (доступ 2026-11-09)."],
        ["Apache Jena Fuseki 4.10.0", "Локальне виконання SPARQL; jena.apache.org/documentation/fuseki2/ (доступ 2026-11-09)."],
    ], size=8)

    # Conclusions 5–7 points
    heading(doc, "Висновки")
    conclusions = [
        f"Побудовано LPG, що об'єднує карту понять, класи онтології й операційні індивіди; імпорт охопив {imp['counts_after_first']['nodes']} вузлів і {imp['counts_after_first']['rels']} зв'язків.",
        "Обмеження унікальності й індекси перевірено виконанням; повторний імпорт ідемпотентний, дублювання id відхиляється.",
        f"{cy['query_count']} запитів Cypher покривають CQ, змінну довжину, shortestPath, агрегації, фільтри, OPTIONAL MATCH та WITH; три відповіді звірено з ABox.",
        "GDS PageRank і Louvain виявили центральні поняття та тематичні групи; властивості записано у вузли для подальших запитів.",
        "У п'яти парних прикладах SPARQL і Cypher дали однакові результати; Cypher був коротшим у цій вибірці.",
        "Text-to-Cypher має семантичні ризики: типи значень, надто загальні мітки та напрямки зв'язків; виконання з read-only роллю й порівняння з очікуванням дали змогу їх знайти.",
    ]
    for i, text in enumerate(conclusions, 1):
        add_para(doc, f"{i}. {text}", size=12)
    add_para(doc, "Практичний висновок: Neo4j зручний для оперативного обходу предметних зв'язків і аналізу впливу, тоді як RDF/SPARQL зберігає стандартизовану семантику й сумісність із OWL; у спільному Domain Knowledge Hub ці представлення взаємодоповнюють одне одного.")
    add_para(doc, "Репозиторій: https://github.com/TARDeus524/KS/tree/master/Lab9", size=10)

    # Set all document paragraphs to TNR for consistency.
    for p in doc.paragraphs:
        for r in p.runs:
            r.font.name = r.font.name or "Times New Roman"
    doc.core_properties.title = "Лабораторна робота №9. Графова база знань у Neo4j"
    doc.core_properties.author = "Невмержицький Максим Миколайович"
    doc.core_properties.subject = "Сховища знань та управління знаннями"
    doc.save(OUT)
    odt, pdf = convert(OUT)
    print(OUT)
    print(odt)
    print(pdf)


def convert(docx_path):
    tmpdir = Path(tempfile.mkdtemp(prefix="lab9_report_"))
    profile_dir = Path(tempfile.mkdtemp(prefix="lab9_lo_profile_"))
    profile_uri = profile_dir.as_uri()
    try:
        for fmt in ("odt", "pdf"):
            subprocess.run(["libreoffice", "--headless", f"-env:UserInstallation={profile_uri}",
                            "--convert-to", fmt, "--outdir", str(tmpdir), str(docx_path)],
                           check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        outputs = []
        for fmt in ("odt", "pdf"):
            src = tmpdir / f"{OUT_BASE}.{fmt}"
            dst = LAB9 / f"{OUT_BASE}.{fmt}"
            if dst.exists():
                dst.unlink()
            shutil.move(str(src), str(dst))
            outputs.append(dst)
        return tuple(outputs)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
        shutil.rmtree(profile_dir, ignore_errors=True)


if __name__ == "__main__":
    build()
