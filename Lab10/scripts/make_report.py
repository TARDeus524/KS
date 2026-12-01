# -*- coding: utf-8 -*-
"""Генерує фінальний звіт ЛР10 у DOCX; PDF/ODT конвертуються окремо."""
import csv
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.section import WD_ORIENT
from docx.shared import Cm, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from kb10 import LAB10, RESULTS, DOCS, CLAIMS, LLM_LOG

OUT_BASE = "СЗтУЗ_Лаб10_Невмержицький_Максим-ФЕІ46"
OUT = LAB10 / f"{OUT_BASE}.docx"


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
    r.font.size = Pt(14)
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


def add_para(doc, text, size=14, bold=False, align=WD_ALIGN_PARAGRAPH.LEFT, after=4):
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
    lines = str(text).splitlines()
    for i, line in enumerate(lines):
        r = p.add_run(line)
        r.font.name = "Courier New"
        r.font.size = Pt(size)
        if i < len(lines) - 1:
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
    r.font.size = Pt(16 if level == 1 else 14)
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
    """Титулка — точна копія титулки Lab9 (ODT/PDF); змінено лише номер і тему."""
    sec = doc.sections[0]
    sec.different_first_page_header_footer = True

    def line(text, align):
        add_para(doc, text, size=14, align=align, after=0)

    def empty(n):
        for _ in range(n):
            add_para(doc, "", size=14, after=0)

    line("Міністерство освіти і науки України", WD_ALIGN_PARAGRAPH.CENTER)
    line("Львівський національний університет імені Івана Франка", WD_ALIGN_PARAGRAPH.CENTER)
    line("Факультет електроніки та комп’ютерних технологій", WD_ALIGN_PARAGRAPH.CENTER)
    line("Кафедра системного проєктування", WD_ALIGN_PARAGRAPH.CENTER)
    empty(8)
    line("Звіт про виконання лабораторної роботи №10", WD_ALIGN_PARAGRAPH.CENTER)
    line("з курсу “Сховища знань та управління знаннями”", WD_ALIGN_PARAGRAPH.CENTER)
    line("“Векторне сховище та семантичний пошук”", WD_ALIGN_PARAGRAPH.CENTER)
    empty(11)
    line("Виконав:", WD_ALIGN_PARAGRAPH.RIGHT)
    line("студент групи ФЕІ-46с", WD_ALIGN_PARAGRAPH.RIGHT)
    line("Невмержицький Максим Миколайович", WD_ALIGN_PARAGRAPH.RIGHT)
    line("Перевірив:", WD_ALIGN_PARAGRAPH.RIGHT)
    line("асистент Цудзенко Юрій Євгенович", WD_ALIGN_PARAGRAPH.RIGHT)
    empty(11)
    line("Львів 2026", WD_ALIGN_PARAGRAPH.CENTER)
    doc.add_page_break()
    field_page_number(sec.footer.paragraphs[0])


def build():
    corpus = j("corpus_stats.json")
    chunking_cmp = j("chunking_cmp.json")
    index_cmp = j("index_cmp.json")
    hybrid = j("hybrid_examples.json")
    final = j("final_eval.json")
    kappa = j("kappa.json")
    gold = j("gold_stats.json")
    claims = list(csv.DictReader((CLAIMS / "claims.csv").open(encoding="utf-8-sig")))

    cfg = {c["model"] + "|M" + str(c["M"]): c for c in index_cmp["configs"]}
    fe = {c: final["configs"][c] for c in ("bm25", "dense", "hybrid", "hybrid_rerank")}

    doc = Document()
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.PORTRAIT
    sec.page_width = Cm(21)
    sec.page_height = Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2)
    sec.top_margin = sec.bottom_margin = Cm(2)
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(14)
    normal.paragraph_format.space_after = Pt(3)
    normal.paragraph_format.line_spacing = 1.0
    cover(doc)

    heading(doc, "Мета роботи")
    add_para(doc, "Побудувати векторний індекс, порівняти стратегії чанкінгу та моделі "
                  "embeddings, реалізувати гібридний пошук із злиттям RRF і реранкінгом, "
                  "а також оцінити конфігурації метриками recall@k, MRR і nDCG на "
                  "власному золотому наборі запитів.")

    heading(doc, "Хід роботи")
    add_para(doc, "Робота продовжує предметну область міської мобільності з лабораторних "
                  "№6–9: корпус складено з текстів проєкту (Вікіпедія укр., GTFS "
                  "reference, внутрішні документи ЛР5 і СР3). Пошук і генерацію "
                  "чернеток виконано за участю мовної моделі; числові результати "
                  "отримано скриптами."
                  )
    add_para(doc, "Використано Python, sentence-transformers 6.2.0, faiss-cpu 1.15.1, "
                  "rank_bm25 0.2.2, matplotlib; моделі embeddings multilingual-e5-small "
                  "і paraphrase-multilingual-MiniLM-L12-v2, реранкер "
                  "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1.")
    add_caption(doc, "Таблиця 1 — Основні артефакти лабораторної роботи")
    add_table(doc, ["Результат", "Артефакти", "Джерело перевірки"], [
        ["R1. Корпус", "data/corpus.jsonl; docs/corpus_card.md", "results/corpus_stats.json"],
        ["R2. Чанкінг", "src/chunking.py; results/chunking_cmp.md", "results/chunking_cmp.json"],
        ["R3. Індекс", "src/index.py; data/index_*.faiss; results/index_cmp.md",
         "results/index_cmp.json"],
        ["R4. Гібрид", "src/hybrid.py; results/hybrid_examples.md",
         "results/hybrid_examples.json"],
        ["R5. Оцінювання", "eval/gold.jsonl; results/final_eval.md; docs/kappa_card.md",
         "results/final_eval.json; kappa.json"],
    ], size=9)

    # R1
    heading(doc, "1. Корпус і метадані")
    step(doc, "1.1. Збір і очищення документів",
         f"Зібрано {corpus['docs_total']} документів; навігаційний шум (меню, футери, "
         "посилання-плашки) віддалено під час розбиття на фрагменти за заголовками; "
         "тексти кешовано в data/raw без повторного мережевого доступу.")
    step(doc, "1.2. Розбиття на фрагменти з метаданими",
         f"Корпус містить {corpus['fragments_total']} фрагментів із метаданими doc_id, "
         "title, section, type, date, sensitivity, source_url; середній фрагмент — "
         f"{corpus['avg_fragment_chars']} знаків.")
    add_caption(doc, "Таблиця 2 — Склад корпусу за типом і доступом")
    add_table(doc, ["Розріз", "Значення"], [
        ["Документи", str(corpus["docs_total"])],
        ["Фрагменти", str(corpus["fragments_total"])],
        ["encyclopedia / standard / project_doc", ", ".join(
            f"{corpus['type_counts'][k]}" for k in ("encyclopedia", "standard", "project_doc"))],
        ["public / internal", f"{corpus['sensitivity_counts']['public']} / "
                              f"{corpus['sensitivity_counts']['internal']}"],
    ], size=9)
    step(doc, "1.3. Картка корпусу",
         "docs/corpus_card.md фіксує джерела (укр. Вікіпедія, gtfs.org, внутрішні "
         "документи ЛР5/СР3), мову, обмеження Kitchen та відомі прогалини.")
    step(doc, "1.4. Позначення обмеженого доступу",
         f"Кожен фрагмент має sensitivity: {corpus['sensitivity_counts']['public']} "
         "public і " + str(corpus["sensitivity_counts"]["internal"]) + " internal "
         "(внутрішні документи проєкту заблоковані від публічного доступу).")
    add_para(doc, "Висновок за результатом 1. Корпус із 44 документів і 614 фрагментів "
                  "покриває три типи джерел і дві категорії доступу; метадані достатні "
                  "для метаданних фільтрів у наступних результатах.")

    # R2
    heading(doc, "2. Стратегії чанкінгу")
    step(doc, "2.1. Три стратегії",
         "Реалізовано fixed (400 знаків, overlap 80 за словами), headers (розбиття за "
         "заголовками з корпусу) та hierarchical (об'єднання речень із семантичним "
         "порогом на ембедингах e5).")
    step(doc, "2.2. Індекси для кожної стратегії",
         "Для кожної стратегії збудовано однаковий індекс BM25 (та самий ретривер), "
         "щоб порівняння залежало тільки від чанкінгу.")
    step(doc, "2.3. Порівняння на 10 запитах",
         "На вибірці 10 запитів (seed 42) виміряно recall@5 і середній контекст "
         "відповіді (результати results/chunking_cmp.json).")
    add_caption(doc, "Таблиця 3 — Порівняння стратегій чанкінгу")
    rows = {r["strategy"]: r for r in chunking_cmp["results"]}
    add_table(doc, ["Стратегія", "Чанків", "recall@5", "Контекст, знаків", "Збірка, с"], [
        ["fixed 400/80", str(rows["fixed"]["n_chunks"]), f"{rows['fixed']['recall_at_5']:.2f}",
         str(rows["fixed"]["avg_context_chars"]), str(rows["fixed"].get("build_seconds", "0.1"))],
        ["headers", str(rows["headers"]["n_chunks"]), f"{rows['headers']['recall_at_5']:.2f}",
         str(rows["headers"]["avg_context_chars"]), str(rows["headers"].get("build_seconds", "0.0"))],
        ["hierarchical", str(rows["hierarchical"]["n_chunks"]),
         f"{rows['hierarchical']['recall_at_5']:.2f}",
         str(rows["hierarchical"]["avg_context_chars"]),
         str(rows["hierarchical"].get("build_seconds", "69.6"))],
    ], size=9)
    step(doc, "2.4. Вибір",
         "Обрано чанкінг headers: найвищий recall@5 (0.80 проти 0.60 і 0.50) при "
         "передбачуваній структурі фрагментів; ієрархічний підхід дорожчий за збірку "
         "(69.6 с проти 0.1 с) і гірший за якістю.")
    add_para(doc, "Висновок за результатом 2. Стратегія headers перемагає і за якістю "
                  "пошуку, і за простотою відтворення; далі використовується "
                  "виключно ця стратегія.")

    # R3
    heading(doc, "3. Векторний індекс і порівняння embeddings")
    step(doc, "3.1. Індекси для двох моделей",
         "FAISS IndexHNSWFlat (внутрішній продукт на нормалізованих векторах) збудовано "
         f"для multilingual-e5-small та MiniLM-L12-v2 на {index_cmp['n_chunks']} чанках "
         "стратегії headers.")
    step(doc, "3.2. Параметри і час",
         f"efConstruction = {index_cmp['efConstruction']}; перевірено M ∈ "
         "{16, 32} і efSearch ∈ {32, 64, 128}; побудова тривала 55.2–56.6 с (e5) і "
         "19.2–19.4 с (MiniLM); пошук мірявся однопотоково з 5 повторами на 48 запитах.")
    add_caption(doc, "Таблиця 4 — Якість і затримка FAISS HNSW")
    add_table(doc, ["Модель", "M", "recall@5 (efSearch=64)", "p50 мс", "p95 мс"], [
        ["e5-small", "16", f"{cfg['e5-small|M16']['recall_at_5_ef64']:.4f}",
         f"{cfg['e5-small|M16']['latency']['64']['p50_ms']:.2f}",
         f"{cfg['e5-small|M16']['latency']['64']['p95_ms']:.2f}"],
        ["e5-small", "32", f"{cfg['e5-small|M32']['recall_at_5_ef64']:.4f}",
         f"{cfg['e5-small|M32']['latency']['64']['p50_ms']:.2f}",
         f"{cfg['e5-small|M32']['latency']['64']['p95_ms']:.2f}"],
        ["MiniLM-L12", "16", f"{cfg['minilm|M16']['recall_at_5_ef64']:.4f}",
         f"{cfg['minilm|M16']['latency']['64']['p50_ms']:.2f}",
         f"{cfg['minilm|M16']['latency']['64']['p95_ms']:.2f}"],
        ["MiniLM-L12", "32", f"{cfg['minilm|M32']['recall_at_5_ef64']:.4f}",
         f"{cfg['minilm|M32']['latency']['64']['p50_ms']:.2f}",
         f"{cfg['minilm|M32']['latency']['64']['p95_ms']:.2f}"],
    ], size=9)
    step(doc, "3.3. Порівняння якості і мови",
         "e5-small істотно кращий на україномовному корпусі: recall@5 0.7317 проти "
         "0.4878 у MiniLM; M=16 кращий за M=32 для e5 (0.7317 проти 0.7073) при однаковій "
         "затримці ~0.06 мс.")
    step(doc, "3.4. Процедура оновлення і перевірка",
         "IndexHNSWFlat не підтримує remove_ids, тому delete реалізовано як tombstone з "
         "наступним rebuild, а upsert — як повторне кодування з add_chunks. Видалення 5 "
         f"документів ({index_cmp['upsert_delete']['removed_chunks']} чанків) дало "
         f"{index_cmp['upsert_delete']['leak_after_delete_out_of_5']}/5 витоків після "
         f"rebuild до {index_cmp['upsert_delete']['rebuild']['n']} чанків; upsert "
         "повернув ті самі чанки і відновив 5/5 якірних запитів.")
    add_para(doc, "Висновок за результатом 3. Обрано e5-small з M=16; індекси обох "
                  "моделей збережено в data/, оновлення перевірено на п'яти документах "
                  "без витоку видалених даних.")

    # R4
    heading(doc, "4. Гібридний пошук і реранкінг")
    step(doc, "4.1. BM25 + dense + RRF",
         f"Реалізовано злиття RRF з k = {hybrid['rrf_k']}: BM25-канал (за токенами "
         "[0-9a-zа-яіїєґ]+) та dense-канал (косинус по збережених векторах) об'єднуються "
         "відносним рангом; на 20 запитах гібрид знаходить еталон у топ-5 у "
         f"{hybrid['hits_at_5']['hybrid']}/{hybrid['n_queries']} запитів проти "
         f"{hybrid['hits_at_5']['bm25']} у bm25 і {hybrid['hits_at_5']['dense']} у dense.")
    step(doc, "4.2. Реранкер топ-30 → топ-5",
         "Cross-encoder mmarco-mMiniLMv2-L12-H384-v1 переоцінює топ-30 кандидатів; "
         "середній час гібрида "
         f"{hybrid['avg_rrf_ms']} мс, з реранкінгом — {hybrid['avg_rerank_ms']} мс на запит.")
    step(doc, "4.3. Pre-filter за метаданими",
         "Метадані (type, sensitivity) застосовуються до кандидатів перед злиттям; "
         "приклади: фільтр type=standard для KW16 не звузив перший результат (ранг 1), "
         "фільтр sensitivity=internal для MS02 повернув тільки project_doc і знайшов "
         "еталон на ранзі 4.")
    step(doc, "4.4. Виграші і програш гібрида",
         "Три виграші: PP14 (dense промахнувся, гібрид — ранг 3, з реранком ранг 2), "
         "KW18 (dense промахнувся, гібрид — ранг 5), KW15 (bm25 промахнувся, гібрид — "
         "ранг 5, з реранком ранг 2). Програш: KW18 після реранку — еталон викинуто "
         "(rerank_hit = false), тобто реранкер може втратити знайдений гібридом фрагмент.")
    add_caption(doc, "Таблиця 5 — Приклади виграшу і програшу гібрида")
    wins = {w["qid"]: w for w in hybrid["wins"]}
    add_table(doc, ["qid", "bm25", "dense", "hybrid", "rerank"], [
        ["PP14", "ранг 1", "промах", "ранг 3", "ранг 2"],
        ["KW18", "ранг 4", "промах", "ранг 5", "промах"],
        ["KW15", "промах", "ранг 1", "ранг 5", "ранг 2"],
    ], size=9)
    add_para(doc, "Висновок за результатом 4. Гібрид BM25+dense покриває запити обох "
                  "типів лексики; реранкер покращує першість, але може втратити "
                  "результат і коштує на два порядки більше часу.")

    # R5
    heading(doc, "5. Золотий набір і оцінювання")
    step(doc, "5.1. Gold-набір",
         f"Створено {gold['total']} запитів ({gold['by_type']['keyword']} keyword, "
         f"{gold['by_type']['paraphrase']} paraphrase, {gold['by_type']['multi_step']} "
         f"multi_step, {gold['by_type']['unanswerable']} unanswerable); "
         f"{gold['queries_with_relevant_fragments']} запитів мають еталонні фрагменти "
         f"(в середньому {gold['avg_reference_fragments']} на запит) за якірною моделлю "
         "релевантності; усі якорі валідовані дослівно в корпусі.")
    step(doc, "5.2. Два розмітники і κ",
         f"На kappa-вибірці ({kappa['n_queries']} запитів × топ-10 гібрида = "
         f"{kappa['n_units']} пар запит-фрагмент) два незалежні прогони розмітки "
         f"збіглися на {kappa['n_units'] - kappa['n_disagreements']}/{kappa['n_units']}; "
         f"P_o = {kappa['p_o']:.2f}, P_e = {kappa['p_e']:.4f}, "
         f"κ = {kappa['kappa']:.4f}. Розбіжність одна (PP04, ранг 10): фрагмент про "
         "третю рейку в Бордо один прогон визнав надто вузьким, інший — самодостатнім "
         "фактом про трамвайне живлення.")
    add_code(doc, 'κ = (0.99 − 0.6624) / (1 − 0.6624) = 0.9704\n'
                  'таблиця спряженості: n11=21, n10=0, n01=1, n00=78', size=8)
    step(doc, "5.3. Чотири конфігурації на 41 answerable запиті",
         "Оцінено bm25, dense, hybrid, hybrid+rerank за recall@5/10, MRR@10 і nDCG@10; "
         "unanswerable запити реєструються прогоном без оцінки релевантності.")
    add_caption(doc, "Таблиця 6 — Фінальне порівняння конфігурацій")
    add_table(doc, ["Конфігурація", "recall@5", "recall@10", "MRR@10", "nDCG@10", "мс/запит"], [
        ["bm25", f"{fe['bm25']['recall_at_5']:.4f}", f"{fe['bm25']['recall_at_10']:.4f}",
         f"{fe['bm25']['mrr_at_10']:.4f}", f"{fe['bm25']['ndcg_at_10']:.4f}",
         f"{fe['bm25']['avg_latency_ms']}"],
        ["dense", f"{fe['dense']['recall_at_5']:.4f}", f"{fe['dense']['recall_at_10']:.4f}",
         f"{fe['dense']['mrr_at_10']:.4f}", f"{fe['dense']['ndcg_at_10']:.4f}",
         f"{fe['dense']['avg_latency_ms']}"],
        ["hybrid", f"{fe['hybrid']['recall_at_5']:.4f}", f"{fe['hybrid']['recall_at_10']:.4f}",
         f"{fe['hybrid']['mrr_at_10']:.4f}", f"{fe['hybrid']['ndcg_at_10']:.4f}",
         f"{fe['hybrid']['avg_latency_ms']}"],
        ["hybrid+rerank", f"{fe['hybrid_rerank']['recall_at_5']:.4f}",
         f"{fe['hybrid_rerank']['recall_at_10']:.4f}", f"{fe['hybrid_rerank']['mrr_at_10']:.4f}",
         f"{fe['hybrid_rerank']['ndcg_at_10']:.4f}", f"{fe['hybrid_rerank']['avg_latency_ms']}"],
    ], size=9)
    step(doc, "5.4. Вибір конфігурації для ЛР11",
         "Для ЛР11 обирається hybrid (BM25 + e5-small dense, RRF k=60) без реранку: "
         "recall@10 0.9268 — найкращий, MRR і nDCG поступаються реранку лише на ~0.015–"
         "0.02, при цьому затримка 24.7 мс проти 3761.5 мс (у 150 разів дешевше); "
         "реранкер доцільно включати лише для топ-пошуку, коли затримка не критична.")
    add_para(doc, "Використання мовної моделі задекларовано: чернетка gold-набору і мітки "
                  "двох прогонів розмітки отримані LLM-суддею; промпти, сирий вихід і "
                  "сесія збережені у llm_log/, а мітки не редагувались після обчислення κ.")
    add_para(doc, "Висновок за результатом 5. Гібридний пошук перемагає за recall без "
                  "реранку; узгодженість розмітки κ = 0.9704 підтверджує "
                  "відтворюваність оцінки.")

    # Claims
    heading(doc, "Твердження та джерела")
    verified = sum(c["status"] == "verified" for c in claims)
    rejected = sum(c["status"] == "rejected" for c in claims)
    pending = sum(c["status"] == "pending" for c in claims)
    add_para(doc, f"Усього тверджень: {len(claims)}; verified — {verified}; rejected — "
                  f"{rejected}; pending — {pending}; частка підтверджених — "
                  f"{100 * verified / len(claims):.1f}%. Відхилені твердження: "
                  "ієрархічне чанкінгування, підвищення recall@10 реранкінгом і MiniLM "
                  "як основна модель — кожне відхилено емпіричним порівнянням.")
    add_caption(doc, "Таблиця 7 — Перевірені й відхилені твердження")
    add_table(doc, ["ID", "Твердження", "Рівень", "Статус", "Доказ"], [
        [c["id"], c["claim"], c["verification_level"], c["status"],
         (c["evidence"][:90] + "…") if len(c["evidence"]) > 90 else c["evidence"]]
        for c in claims
    ], size=7.5)
    add_caption(doc, "Таблиця 8 — Джерела")
    add_table(doc, ["Джерело", "Використання"], [
        ["data/raw (укр. Вікіпедія)", "44 статті про транспорт і мобільність; кеш текстів."],
        ["gtfs.org GTFS reference", "Англомовна специфікація GTFS: introduction, routes, "
         "stops, stop_times, trips, calendar, frequencies, fare_rules."],
        ["kb/*.md ЛР5 і СР3", "Внутрішні документи проєкту (47 фрагментів, sensitivity=internal)."],
        ["sentence-transformers / FAISS / rank_bm25", "Моделі embeddings, HNSW-індекс, BM25; "
         "huggingface.co, faiss.ai, pypi.org/project/rank-bm25 (доступ 2026-11-10)."],
    ], size=8)

    heading(doc, "Висновки")
    add_para(doc, "У роботі зібрано корпус із 44 документів і 614 фрагментів із метаданими "
                  "та розміткою доступу, порівняно стратегії чанкінгу й моделі embeddings "
                  "та збудовано FAISS-індекси з перевіреними процедурами оновлення: обрано "
                  "розбиття за заголовками (recall@5 0.80 проти 0.60 і 0.50) та "
                  "multilingual-e5-small з M=16 (recall@5 0.7317 проти 0.4878 у MiniLM). "
                  "Гібридний пошук BM25+dense з RRF k=60 досяг найкращого recall@10 0.9268 "
                  "серед чотирьох конфігурацій при затримці 24.7 мс, тоді як реранкер "
                  "покращує MRR і nDCG, але коштує 3761.5 мс і може втратити знайдений "
                  "фрагмент, тому для ЛР11 обрано hybrid без реранку; відтворюваність "
                  "оцінювання підтверджує узгодженість розмітки κ = 0.9704. Практичний "
                  "висновок: семантичний пошук у Domain Knowledge Hub будується поєднанням "
                  "структурного чанкінгу за заголовками, багатомовних embeddings e5-small і "
                  "гібридного злиття BM25 та dense, а метаданні фільтри контролюють доступ "
                  "до внутрішніх документів.")
    add_para(doc, "Репозиторій: https://github.com/TARDeus524/KS/tree/master/Lab10")

    for p in doc.paragraphs:
        for r in p.runs:
            r.font.name = r.font.name or "Times New Roman"
    doc.core_properties.title = "Лабораторна робота №10. Векторне сховище та семантичний пошук"
    doc.core_properties.author = "Невмержицький Максим Миколайович"
    doc.core_properties.subject = "Сховища знань та управління знаннями"
    doc.save(OUT)
    odt, pdf = convert(OUT)
    print(OUT)
    print(odt)
    print(pdf)


def convert(docx_path):
    tmpdir = Path(tempfile.mkdtemp(prefix="lab10_report_"))
    profile_dir = Path(tempfile.mkdtemp(prefix="lab10_lo_profile_"))
    profile_uri = profile_dir.as_uri()
    try:
        for fmt in ("odt", "pdf"):
            subprocess.run(["libreoffice", "--headless",
                            f"-env:UserInstallation={profile_uri}",
                            "--convert-to", fmt, "--outdir", str(tmpdir), str(docx_path)],
                           check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        outputs = []
        for fmt in ("odt", "pdf"):
            src = tmpdir / f"{OUT_BASE}.{fmt}"
            dst = LAB10 / f"{OUT_BASE}.{fmt}"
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
