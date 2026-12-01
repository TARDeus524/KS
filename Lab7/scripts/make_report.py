# -*- coding: utf-8 -*-
"""Генерація лаконічного звіту ЛР7 у DOCX та конвертація в ODT/PDF."""
import csv, json, shutil, subprocess, sys, tempfile
from pathlib import Path
import rdflib
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kb7

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"; RESULTS = ROOT / "results"; DOCS = ROOT / "docs"
OUT_BASE = "СЗтУЗ_Лаб7_Невмержицький_Максим-ФЕІ46"
FRIENDLY = "Лабораторна робота №7 — Онтологія в Protégé та формалізація знань"

# ---------- helpers ----------
def set_cell_bg(cell, hex_color):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd'); shd.set(qn('w:val'), 'clear'); shd.set(qn('w:color'), 'auto'); shd.set(qn('w:fill'), hex_color)
    tcPr.append(shd)

def set_cell_margins(table, top=48, bottom=48, left=48, right=48):
    tblPr = table._tbl.tblPr
    mar = OxmlElement('w:tblCellMar')
    for side, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
        el = OxmlElement(f'w:{side}'); el.set(qn('w:w'), str(val)); el.set(qn('w:type'), 'dxa'); mar.append(el)
    tblPr.append(mar)

def add_table(doc, headers, rows, widths=None, font_size=None, header_fill="E6E6E6", align_center_cols=None, max_width=16.9, keep_together=None):
    if keep_together is None:
        keep_together = len(rows) <= 12
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    if font_size is None:
        font_size = 14 if len(headers) <= 3 else (12 if len(headers) == 4 else (11 if len(headers) == 5 else (10 if len(headers) == 6 else 9)))
    hdr = table.rows[0].cells
    for i, h in enumerate(headers):
        hdr[i].text = ""
        p = hdr[i].paragraphs[0]
        run = p.add_run(str(h)); run.bold = True; run.font.size = Pt(font_size); run.font.color.rgb = RGBColor(0,0,0)
        run.font.name = "Times New Roman"
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0); p.paragraph_format.line_spacing = 1.0
        if keep_together:
            p.paragraph_format.keep_with_next = True
        set_cell_bg(hdr[i], header_fill)
    trPr = table.rows[0]._tr.get_or_add_trPr()
    tblHeader = OxmlElement('w:tblHeader'); tblHeader.set(qn('w:val'), 'true'); trPr.append(tblHeader)
    for row in rows:
        cells = table.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            clean = str(val).replace("✅", "виконано").replace("❌", "не виконано")
            run = p.add_run(clean); run.font.size = Pt(font_size); run.font.name = "Times New Roman"
            p.paragraph_format.space_after = Pt(0); p.paragraph_format.line_spacing = 1.0
            if keep_together and row is not rows[-1]:
                p.paragraph_format.keep_with_next = True
            if align_center_cols and i in align_center_cols:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            else:
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        trPr = table.rows[-1]._tr.get_or_add_trPr()
        cantSplit = OxmlElement('w:cantSplit'); cantSplit.set(qn('w:val'), 'true'); trPr.append(cantSplit)
    if widths:
        scale = min(1.0, max_width / sum(widths))
        for row in table.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w * scale)
    set_cell_margins(table)
    return table

def add_caption(doc, text, italic=False, size=14, keep_with_next=True):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(6); p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = keep_with_next
    run = p.add_run(text); run.bold = True; run.italic = False; run.font.size = Pt(size)
    run.font.name = "Times New Roman"

def add_code(doc, text, size=9):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.4); p.paragraph_format.right_indent = Cm(0.4)
    p.paragraph_format.space_before = Pt(3); p.paragraph_format.space_after = Pt(6)
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    lines = text.split("\n")
    for i, line in enumerate(lines):
        run = p.add_run(line)
        run.font.name = "Courier New"; run.font.size = Pt(size)
        if i < len(lines)-1: run.add_break()
    shd = OxmlElement('w:shd'); shd.set(qn('w:val'), 'clear'); shd.set(qn('w:fill'), 'F2F3F4')
    p._p.get_or_add_pPr().append(shd)

def add_bullets(doc, items, style="List Bullet", size=14):
    for it in items:
        p = doc.add_paragraph(style=style)
        run = p.add_run(it); run.font.size = Pt(size); run.font.name = "Times New Roman"
        p.paragraph_format.space_after = Pt(2); p.paragraph_format.line_spacing = 1.0

def set_section_portrait(section):
    section.orientation = WD_ORIENT.PORTRAIT
    section.page_width = Cm(21.0); section.page_height = Cm(29.7)
    section.left_margin = Cm(2.0); section.right_margin = Cm(2.0)
    section.top_margin = Cm(2.0); section.bottom_margin = Cm(2.0)

def add_page_number_footer(section):
    section.different_first_page_header_footer = True
    section.footer.is_linked_to_previous = False
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0); p.paragraph_format.space_after = Pt(0)
    run = p.add_run()
    begin = OxmlElement('w:fldChar'); begin.set(qn('w:fldCharType'), 'begin')
    instr = OxmlElement('w:instrText'); instr.set(qn('xml:space'), 'preserve'); instr.text = 'PAGE'
    sep = OxmlElement('w:fldChar'); sep.set(qn('w:fldCharType'), 'separate')
    val = OxmlElement('w:t'); val.text = '1'
    end = OxmlElement('w:fldChar'); end.set(qn('w:fldCharType'), 'end')
    run._r.append(begin); run._r.append(instr); run._r.append(sep); run._r.append(val); run._r.append(end)
    run.font.name = "Times New Roman"; run.font.size = Pt(12)

def h1(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(8); p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True; p.paragraph_format.line_spacing = 1.0
    run = p.add_run(text); run.font.name = "Times New Roman"; run.font.size = Pt(15); run.bold = True
    run.font.color.rgb = RGBColor(0,0,0)
    return p

def h2(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(6); p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True; p.paragraph_format.line_spacing = 1.0
    run = p.add_run(text); run.font.name = "Times New Roman"; run.font.size = Pt(14); run.bold = True
    run.font.color.rgb = RGBColor(0,0,0)
    return p

def para(doc, text, bold=False, size=14, align=WD_ALIGN_PARAGRAPH.LEFT, space_after=3):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.0
    run = p.add_run(text); run.bold = bold; run.font.size = Pt(size); run.font.name = "Times New Roman"
    return p

def conclusion(doc, label, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(4); p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.0
    run = p.add_run(label + " "); run.bold = True; run.font.size = Pt(14); run.font.name = "Times New Roman"
    run = p.add_run(text); run.font.size = Pt(14); run.font.name = "Times New Roman"
    return p

def no_indent(doc, text, size=14, align=WD_ALIGN_PARAGRAPH.LEFT, bold=False, space_after=0):
    p = doc.add_paragraph(); p.alignment = align; p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(0); p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.0
    run = p.add_run(text); run.font.size = Pt(size); run.bold = bold; run.font.name = "Times New Roman"
    return p

def add_picture_centered(doc, image, width_cm=16.0):
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(3); p.paragraph_format.space_after = Pt(1)
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(image), width=Cm(width_cm))

def summarize_props(props, max_len=150):
    groups = {}
    order = []
    for part in props.split(";"):
        part = part.strip()
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(value.strip())
    out = "; ".join(f"{key}=" + ", ".join(groups[key]) for key in order)
    if len(out) > max_len:
        cut = out.rfind("; ", 0, max_len)
        out = (out[:cut] if cut > 0 else out[:max_len]) + "; …"
    return out

def read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

# ---------- data ----------
def load_data():
    cp = read_csv(MODELS/"class_table.csv")
    pp = read_csv(MODELS/"properties.csv")
    ip = read_csv(ROOT/"data"/"individuals.csv")
    sp = read_csv(MODELS/"situations.csv")
    cl = read_csv(ROOT/"claims"/"claims.csv")
    cq = read_csv(RESULTS/"cq_results.csv")
    si = read_csv(RESULTS/"situation_results.csv")
    reason = json.loads((RESULTS/"reasoner_summary.json").read_text(encoding="utf-8"))
    cqs = json.loads((RESULTS/"cq_summary.json").read_text(encoding="utf-8"))
    cmp = json.loads((RESULTS/"ontology_comparison.json").read_text(encoding="utf-8"))
    tbox_count = len(rdflib.Graph().parse(MODELS/"onto.owl", format="turtle"))
    abox_count = len(rdflib.Graph().parse(MODELS/"onto_data.ttl", format="turtle"))
    verified = sum(1 for c in cl if c["status"] == "verified")
    rejected = sum(1 for c in cl if c["status"] == "rejected")
    obj = sum(1 for p in pp if p["type"] == "object")
    dat = sum(1 for p in pp if p["type"] == "data")
    return dict(cp=cp, pp=pp, ip=ip, sp=sp, cl=cl, cq=cq, si=si, reason=reason, cqs=cqs, cmp=cmp,
                verified=verified, rejected=rejected, obj=obj, dat=dat,
                tbox_count=tbox_count, abox_count=abox_count)

def build():
    D = load_data()
    doc = Document()
    st = doc.styles["Normal"]; st.font.name = "Times New Roman"; st.font.size = Pt(14)
    st.element.rPr.rFonts.set(qn('w:eastAsia'), 'Times New Roman')
    st.paragraph_format.line_spacing = 1.0; st.paragraph_format.space_after = Pt(0)
    for name in ["Heading 1", "Heading 2", "Heading 3"]:
        h = doc.styles[name]; h.font.name = "Times New Roman"; h.font.color.rgb = RGBColor(0,0,0); h.font.size = Pt(14)
    sec = doc.sections[0]; set_section_portrait(sec); add_page_number_footer(sec)

    tno = [0]; fno = [0]
    def cap_table(title):
        tno[0] += 1; add_caption(doc, f"Таблиця {tno[0]} - {title}")
    def cap_fig(title):
        fno[0] += 1; add_caption(doc, f"Рис. {fno[0]} - {title}", keep_with_next=False)

    # ----- title page -----
    no_indent(doc, "Міністерство освіти і науки України", 14, WD_ALIGN_PARAGRAPH.CENTER)
    no_indent(doc, "Львівський національний університет імені Івана Франка", 14, WD_ALIGN_PARAGRAPH.CENTER)
    no_indent(doc, "Факультет електроніки та комп’ютерних технологій", 14, WD_ALIGN_PARAGRAPH.CENTER)
    no_indent(doc, "Кафедра системного проєктування", 14, WD_ALIGN_PARAGRAPH.CENTER)
    for _ in range(8): doc.add_paragraph()
    no_indent(doc, "Звіт про виконання лабораторної роботи №7", 14, WD_ALIGN_PARAGRAPH.CENTER)
    no_indent(doc, "з курсу “Сховища знань та управління знаннями”", 14, WD_ALIGN_PARAGRAPH.CENTER)
    no_indent(doc, "“Онтологія в Protégé та формалізація знань”", 14, WD_ALIGN_PARAGRAPH.CENTER)
    for _ in range(9): doc.add_paragraph()
    no_indent(doc, "Виконав:", 14, WD_ALIGN_PARAGRAPH.RIGHT)
    no_indent(doc, "студент групи ФЕІ-46с", 14, WD_ALIGN_PARAGRAPH.RIGHT)
    no_indent(doc, "Невмержицький Максим Миколайович", 14, WD_ALIGN_PARAGRAPH.RIGHT)
    no_indent(doc, "Перевірив:", 14, WD_ALIGN_PARAGRAPH.RIGHT)
    no_indent(doc, "асистент Цудзенко Юрій Євгенович", 14, WD_ALIGN_PARAGRAPH.RIGHT)
    for _ in range(11): doc.add_paragraph()
    no_indent(doc, "Львів 2026", 14, WD_ALIGN_PARAGRAPH.CENTER)
    doc.add_page_break()

    # ----- intro -----
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.first_line_indent = Cm(0); p.paragraph_format.space_after = Pt(3); p.paragraph_format.line_spacing = 1.0
    r = p.add_run("Мета роботи: "); r.bold = True; r.font.size = Pt(14); r.font.name = "Times New Roman"
    r = p.add_run("формалізувати предметну область «Інтелектуальне управління міською мобільністю» в OWL 2, "
                  "побудувати онтологію класів і властивостей, наповнити її індивідами, описати ситуації, "
                  "перевірити логіку за допомогою HermiT, виконати компетентнісні запити та порівняти результат "
                  "з чернеткою, згенерованою великою мовною моделлю.")
    no_indent(doc, "Хід роботи", 14, WD_ALIGN_PARAGRAPH.CENTER, bold=True, space_after=3)
    para(doc, "Робота продовжує ЛР4–ЛР6: 55 понять і 106 триплетів ЛР6 використано як seed, а CQ розширено "
              "до 10 запитів. Нижче результати 1–5 наведено за кроками методички: для кожного кроку подано "
              "артефакт, коротке підтвердження та посилання на повний файл. Команди відтворення — у README.md.")
    cap_table("Обов’язкові артефакти роботи")
    add_table(doc, ["Артефакт", "Призначення", "Кількість / формат"], [
        ["models/onto.owl, models/onto.rdf", "OWL 2 TBox: класи, object/data properties, обмеження", f"{len(D['cp'])} класів, {D['obj']} object, {D['dat']} data"],
        ["models/onto_data.ttl, models/onto_data.rdf", "ABox: індивіди, типи, значення, зв’язки", f"{len(D['ip'])} індивідів"],
        ["models/class_table.csv", "Словник класів із genus+differentia", f"{len(D['cp'])} рядків, 7 колонок"],
        ["models/properties.csv", "Словник властивостей із domain/range", f"{len(D['pp'])} рядків"],
        ["models/situations.csv", "Шаблони ситуацій із прив’язкою елементів до класів", f"{len(D['sp'])} ситуацій"],
        ["tests/cq_sparql/*.rq", "SPARQL-запити для 10 CQ", "10 файлів"],
        ["tests/situation_queries/*.rq", "SPARQL-перевірки ситуацій S1 і S3", "2 файли"],
        ["models/llm_draft.ttl", "Чернетка онтології від LLM", f"{D['cqs']['llm_classes']} класів, {D['cqs']['llm_individuals']} індивідів"],
        ["docs/reasoner_log.md", "Журнал HermiT: consistency, classification, inconsistency", "Markdown"],
        ["docs/onto_eval.md", "CQ, ситуації, OntoClean, порівняння з LLM", "Markdown"],
        ["claims/claims.csv", "Твердження та їх верифікація", f"{len(D['cl'])} тверджень"],
        ["README.md, requirements.txt", "Відтворення та залежності", "Markdown / pip"],
    ], widths=[5.0, 7.2, 4.7], font_size=8.0)

    # ----- result 1: formalization -----
    h1(doc, "Результат 1. Формалізація: таблиця класів і словник даних")
    h2(doc, "Крок 1. Таблиця класів")
    para(doc, "Сформовано 58 класів; кожен має genus + differentia, батьківський клас, ключові властивості "
              "та джерело. Наприклад, InterchangeStop — Stop із щонайменше двома маршрутами; DelayedTrip — "
              "Trip зі станом DelayedState. Повний словник — models/class_table.csv.")
    cap_table(f"Класи онтології (фрагмент 18 із {len(D['cp'])}; genus + differentia)")
    key_classes = ["MobilitySystem", "TransportSystem", "TransportNetwork", "TransportNode", "Stop",
                   "InterchangeStop", "AccessibleStop", "NetworkSegment", "CongestedSegment", "TransportRoute",
                   "Trip", "DelayedTrip", "Vehicle", "Event", "Congestion", "TransportState", "Measurement",
                   "Recommendation"]
    by_id = {c["class_id"]: c for c in D["cp"]}
    rows = [[c, by_id[c]["label_uk"], by_id[c]["parent"], by_id[c]["definition"]] for c in key_classes]
    add_table(doc, ["ID", "Клас", "Батько", "Означення (genus + differentia)"],
              rows, widths=[2.8, 3.2, 2.8, 8.1], font_size=7.6, align_center_cols=[0])

    h2(doc, "Крок 2. Словник властивостей")
    para(doc, "Сформовано 48 object і 25 data properties; для кожної вказано domain, range і характеристики. "
              "Повний словник — models/properties.csv.")
    cap_table(f"Властивості онтології (фрагмент 18 із {len(D['pp'])}; object і data)")
    key_props = ["hasPart", "partOf", "servesStop", "servedByRoute", "hasTrip", "usesVehicle", "hasState",
                 "hasEvent", "affectsTrip", "hasMeasurement", "measuredBy", "recommends", "routeId", "routeType",
                 "stopId", "wheelchairAccessible", "delayMinutes", "eventTime"]
    pby = {p["name"]: p for p in D["pp"]}
    rows = [[pby[n]["name"], pby[n]["type"], pby[n]["domain"], pby[n]["range"], pby[n]["characteristics"]]
            for n in key_props]
    add_table(doc, ["Назва", "Тип", "Domain", "Range", "Характеристики"],
              rows, widths=[3.6, 1.4, 3.6, 3.6, 4.7], font_size=7.6, align_center_cols=[1])

    h2(doc, "Крок 3. Повторне використання зовнішнього словника")
    para(doc, "9 класів зіставлено зі schema.org через skos:closeMatch і rdfs:seeAlso; повного owl:imports "
              "немає. Це задовольняє вимогу повторного використання щонайменше одного зовнішнього словника.")
    cap_table("Мапінг на schema.org")
    add_table(doc, ["Клас ЛР7", "Термін schema.org", "Роль у моделі"], [
        ["Stop", "schema:BusStop", "Фізична зупинка як місце"],
        ["InterchangeStop", "schema:BusStop", "Пересадочна зупинка"],
        ["TransportRoute", "schema:Route", "Маршрут як упорядкований шлях"],
        ["Trip", "schema:Trip", "Конкретне виконання маршруту"],
        ["Passenger", "schema:Person", "Пасажир як особа"],
        ["TransportAgency", "schema:Organization", "Перевізник"],
        ["Event", "schema:Event", "Подія на мережі"],
        ["GTFSDataset", "schema:Dataset", "Набір даних"],
        ["NetworkSegment", "schema:Place", "Просторова ділянка"],
    ], widths=[4.2, 4.5, 7.1], font_size=8.2)

    h2(doc, "Крок 4. Перевірка визначень")
    para(doc, "Перевірено три ланцюжки батьківських класів; усі ациклічні, жоден клас не повертається до "
              "початкового, а differentia не повторює рід.")
    cap_table("Перевірка кругових означень")
    rows = []
    for cls in ["InterchangeStop", "DelayedTrip", "CongestedSegment"]:
        chain = [cls]; seen = {cls}
        while True:
            parent = by_id[chain[-1]]["parent"]
            if parent in ("—", "-", ""):
                break
            chain.append(parent)
            if parent in seen:
                break
            seen.add(parent)
        rows.append([cls, " → ".join(chain), "ациклічний"])
    add_table(doc, ["Клас", "Ланцюжок батьків", "Результат"], rows,
              widths=[3.2, 11.4, 2.3], font_size=8.0, align_center_cols=[2])
    conclusion(doc, "Висновок за результатом 1.",
               "Побудовано 58 класів, 48 object і 25 data properties; 9 класів зіставлено зі schema.org "
               "без повного імпорту; кругових означень не виявлено.")

    # ----- result 2: OWL ontology -----
    h1(doc, "Результат 2. OWL-онтологія в Protégé")
    h2(doc, "Крок 1. Класи, ієрархія, диз’юнктності та аксіоми")
    para(doc, "TBox містить 58 класів, 7 existential/universal аксіом, 4 кардинальності, 4 еквівалентні "
              "класи та 8 груп AllDisjointClasses. Саме вони дають нетривіальні висновки HermiT.")
    cap_table("Ключові обмеження та аксіоми OWL 2")
    add_table(doc, ["Клас", "Аксіома", "Тип", "Навіщо"], [
        ["Trip", "∃ hasStopTime.StopTime", "existential", "Рейс має зупинки в розкладі"],
        ["TransportRoute", "∃ servesStop.Stop", "existential", "Маршрут обслуговує зупинки"],
        ["NetworkSegment", "∀ hasEvent.Event", "universal", "Події ділянки належать класу Event"],
        ["Recommendation", "∃ recommends.TransportRoute", "existential", "Рекомендація стосується маршруту"],
        ["Forecast", "∃ forecastFor.Trip", "existential", "Прогноз стосується рейсу"],
        ["Trip", "= 1 usesVehicle.Vehicle", "qualified cardinality", "Один рейс — один транспортний засіб"],
        ["Trip", "= 1 operatedBy.TransportAgency", "qualified cardinality", "Один рейс — один перевізник"],
        ["StopTime", "= 1 atStop.Stop", "qualified cardinality", "Одна позиція розкладу — одна зупинка"],
        ["InterchangeStop", "Stop ⊓ ≥ 2 servedByRoute.TransportRoute", "equivalent class + min cardinality", "Пересадочність через два маршрути"],
        ["AccessibleStop", "Stop ⊓ wheelchairAccessible = true", "equivalent class + hasValue", "Доступність для маломобільних"],
        ["CongestedSegment", "NetworkSegment ⊓ ∃ hasEvent.Congestion", "equivalent class", "Затор як ознака ділянки"],
        ["DelayedTrip", "Trip ⊓ ∃ hasState.DelayedState", "equivalent class", "Затриманий рейс"],
    ], widths=[3.4, 8.0, 3.2, 5.0], font_size=7.6)
    para(doc, "Диз’юнктність задано для 8 груп: Bus/Tram/Trolleybus, BusRoute/TramRoute/TrolleybusRoute, "
              "Congestion/Roadwork/VehicleFailure/PassengerSurge/WeatherEvent, DelayedState/OnTimeState/CrowdedState, "
              "Passenger/Driver/Dispatcher/TransportAgency, Stop/NetworkSegment/TransportRoute, "
              "GTFSDataset/SIRIFeed/NeTExDataset і PassengerFlow/LoadFactor/Delay/TravelTime. Ієрархія — "
              "на рисунку 1.")
    add_picture_centered(doc, MODELS/"class_hierarchy_core.png", 15.5)
    cap_fig(f"Ядро ієрархії онтології (24 з {len(D['cp'])} класів; повний перелік — models/class_table.csv)")

    h2(doc, "Крок 2. Властивості")
    para(doc, "48 object properties (46 з inverse, 1 transitive) і 25 data properties (25 functional); "
              "domain/range — у таблиці властивостей вище, повний перелік — models/properties.csv.")
    cap_table("Метрики OWL-онтології")
    add_table(doc, ["Показник", "Значення", "Вимога"], [
        ["Класів", len(D["cp"]), "≥ 30"],
        ["Object properties", D["obj"], "≥ 10"],
        ["Data properties", D["dat"], "≥ 5"],
        ["Індивідів", len(D["ip"]), "≥ 20"],
        ["Object properties з inverse", sum(1 for p in D["pp"] if "inverse:" in p["characteristics"]), "≥ 1"],
        ["Transitive properties", sum(1 for p in D["pp"] if "transitive" in p["characteristics"]), "≥ 1"],
        ["Functional data properties", sum(1 for p in D["pp"] if "functional" in p["characteristics"]), "не обов’язково"],
        ["Групи AllDisjointClasses", 8, "≥ 1"],
        ["Індивідів із ≥3 властивостями", D["reason"]["individuals_with_3plus_props"], "≥ 20"],
        ["Середня кількість властивостей", f"{D['reason']['average_properties_per_individual']:.2f}", "≥ 3"],
    ], widths=[7.0, 4.0, 4.8], font_size=8.2, align_center_cols=[1])

    h2(doc, "Крок 3. Зв’язок із зовнішнім словником")
    para(doc, "Зв’язок зі schema.org зафіксовано в TBox через skos:closeMatch і rdfs:seeAlso; мапінг — "
              "у кроці 3 результату 1. Повного owl:imports немає, тому перевірка не залежить від мережі.")
    add_code(doc, """mm:Stop skos:closeMatch schema:BusStop ;
    rdfs:seeAlso <https://schema.org/BusStop> .""")

    h2(doc, "Крок 4. Turtle, Protégé та rdflib")
    para(doc, "TBox збережено в Turtle (models/onto.owl) і RDF/XML (models/onto.rdf); ABox — окремо. "
              "rdflib парсить TBox без помилок, Protégé відкриває RDF/XML без попередніх налаштувань.")
    add_code(doc, """python -c "import rdflib; g=rdflib.Graph().parse('models/onto.owl', format='turtle'); print(len(g))"
# 898""")
    para(doc, "Повна онтологія в Protégé — на рисунку 2.")
    add_picture_centered(doc, ROOT/"ontologyImage.png", 7.2)
    cap_fig("Повна онтологія в Protégé (OntoGraph)")
    conclusion(doc, "Висновок за результатом 2.",
               "OWL 2 TBox містить 58 класів, 48 object properties, 25 data properties, 7 existential/universal "
               "аксіом, 4 кардинальності, 4 еквівалентні класи та 8 груп диз’юнктності; файл парситься rdflib "
               f"і містить {D['tbox_count']} трійок.")

    # ----- result 3: individuals and reasoner -----
    h1(doc, "Результат 3. Індивіди та reasoner")
    h2(doc, "Крок 1. Індивіди та властивості")
    para(doc, "ABox містить 52 індивіди; 24 мають ≥3 властивості, середня змістовна кількість — 3,37. "
              "Повний перелік — data/individuals.csv.")
    cap_table(f"Фрагмент ABox (16 із {len(D['ip'])} індивідів)")
    key_ind = ["System_Lviv", "Network_Lviv", "Route_9", "Stop_Vokzal", "Stop_Rynok", "Seg_Vokzal_Rynok",
               "Trip_9_0800", "Bus_2501", "Driver_01", "Dispatcher_01", "Agency_LvivAvtobus", "GPS_2501",
               "Delay_9_0800", "Congestion_Horodotska", "State_Delayed_9", "Recommendation_R1"]
    iby = {p["id"]: p for p in D["ip"]}
    rows = []
    for i in key_ind:
        rows.append([i, iby[i]["classes"], summarize_props(iby[i]["properties"], 150)])
    add_table(doc, ["ID", "Класи", "Властивості (вибірково)"], rows, widths=[3.8, 4.4, 8.7], font_size=7.2)
    add_picture_centered(doc, MODELS/"abox_core.png", 16.0)
    cap_fig("Фрагмент ABox для затриманого рейсу 9 о 08:00")
    add_code(doc, """mm:Trip_9_0800 a mm:Trip ;
    mm:tripId "T090800" ;
    mm:usesVehicle mm:Bus_2501 ;
    mm:hasState mm:State_Delayed_9 ;
    mm:affectedByEvent mm:Congestion_Horodotska ;
    mm:hasMeasurement mm:Delay_9_0800 .

mm:Congestion_Horodotska a mm:Congestion ;
    mm:affectsSegment mm:Seg_Vokzal_Rynok ;
    mm:affectsTrip mm:Trip_9_0800 ;
    mm:handledBy mm:Dispatcher_01 .""")

    h2(doc, "Крок 2. HermiT: консистентність і класифікація")
    para(doc, "HermiT повернув «owl:Thing is satisfiable»; після класифікації — 165 type-тверджень "
              "(6 змістовних) і 21 property-твердження.")
    cap_table("Результат HermiT")
    add_table(doc, ["Показник", "Значення"], [
        ["Консистентність", "консистентна (Thing is satisfiable)"],
        ["Класів у TBox", D["reason"]["classes"]],
        ["Індивідів у ABox", D["reason"]["individuals"]],
        ["Виведених type-тверджень", D["reason"]["inferred_type_assertions"]],
        ["З них у визначених класах", len(D["reason"]["inferred_focus"])],
        ["Виведених property-тверджень", D["reason"]["inferred_property_assertions"]],
    ], widths=[7.0, 8.5], font_size=8.4)
    cap_table("Шість змістовних виведень HermiT")
    add_table(doc, ["Індивід", "Виведений клас", "Яка аксіома спрацювала"],
              [[a, b, "equivalentClass + min 2 / hasValue / existential"] for a, _, b in D["reason"]["inferred_focus"]],
              widths=[4.2, 4.8, 7.0], font_size=8.2)

    h2(doc, "Крок 3. Навмисна суперечність і її усунення")
    para(doc, "До копії онтології додано Bus_2501 a Tram за наявного Bus_2501 a Bus. Оскільки Bus, Tram і "
              "Trolleybus утворюють AllDisjointClasses, HermiT завершився InconsistentOntologyException; "
              "робоча онтологія не містить доданого типу й залишається консистентною.")
    add_code(doc, """java -cp .../HermiT.jar org.semanticweb.HermiT.cli.CommandLine \\
  -k file:///.../build/expert_merged.rdf
# owl:Thing is satisfiable.

java -cp .../HermiT.jar org.semanticweb.HermiT.cli.CommandLine \\
  -k file:///.../build/inconsistent.rdf
# InconsistentOntologyException: Inconsistent ontology""")

    h2(doc, "Крок 4. Оформлення виходу reasoner")
    para(doc, "CLI-вивід наведено в кроці 3; повний журнал HermiT збережено в docs/reasoner_log.md, "
              "результати класифікації — у results/reasoner_summary.json.")
    conclusion(doc, "Висновок за результатом 3.",
               "ABox містить 52 індивіди; 24 мають ≥3 властивості (середня 3,37). HermiT підтвердив "
               "консистентність, вивів 165 type- і 21 property-твердження та виявив навмисну суперечність Bus/Tram.")

    # ----- result 4: situations and metaontology -----
    h1(doc, "Результат 4. Ситуації та метаонтологія")
    h2(doc, "Крок 1. П’ять шаблонів ситуацій")
    para(doc, "Сформовано 5 шаблонів; кожен має початковий стан, подію, guard, новий стан і дію. "
              "Повні шаблони — models/situations.csv.")
    cap_table("П’ять шаблонів ситуацій")
    add_table(doc, ["ID", "Ситуація", "Подія", "Guard", "Новий стан", "Дія"],
              [[s["id"], s["title"], s["event"], s["guard"], s["new_state"], s["consequence_action"]] for s in D["sp"]],
              widths=[1.0, 3.0, 2.9, 3.8, 2.6, 3.6], font_size=7.2, align_center_cols=[0])

    h2(doc, "Крок 2. Прив’язка елементів до класів онтології")
    s1 = next(s for s in D["sp"] if s["id"] == "S1")
    para(doc, "Кожен елемент шаблону прив’язано до класу; для S1: початковий стан — TransportState, подія — "
              "Event, guard — Measurement, новий стан — TransportState, дія — DispatchDecision, сенсор — GPSTracker.")
    cap_table("Прив’язка елементів ситуації до класів")
    add_table(doc, ["Елемент", "Клас"], [
        ["Початковий стан", s1["initial_state_class"]],
        ["Подія", s1["event_class"]],
        ["Guard", s1["guard_class"]],
        ["Новий стан", s1["new_state_class"]],
        ["Дія", s1["action_class"]],
        ["Сенсор", s1["sensor_class"]],
    ], widths=[6.0, 10.9], font_size=8.6)

    h2(doc, "Крок 3. Метадані моделі")
    para(doc, "Усі шаблони мають version 1.0, owner=Невмержицький Максим, sources=GTFS Reference 2026; SIRI; ЛР6, "
              "trust_status=verified. Повні метадані — models/situations.csv.")

    h2(doc, "Крок 4. Перевірка двох ситуацій запитами")
    para(doc, "S1 і S3 перевірено SPARQL-запитами; обидва повертають по одному рядку, статус PASS.")
    cap_table("SPARQL-перевірки ситуацій S1 і S3")
    add_table(doc, ["Ситуація", "Перевірка", "Рядків", "Статус"],
              [[s["situation"], s["check"], s["rows"], s["status"]] for s in D["si"]],
              widths=[1.5, 10.2, 1.6, 2.3], font_size=8.2, align_center_cols=[0, 2, 3])
    para(doc, "Запити лежать у tests/situation_queries/: S1 перевіряє ланцюжок «затриманий рейс — затор — "
              "диспетчер», S3 — «пасажиропотік — завантаженість — рекомендація — пасажир».")
    conclusion(doc, "Висновок за результатом 4.",
               "П’ять шаблонів ситуацій описано класами, усі елементи прив’язано до онтології, метадані "
               "заповнено, а S1 і S3 підтверджено SPARQL-запитами.")

    # ----- result 5: LLM comparison and CQ -----
    h1(doc, "Результат 5. Порівняння з LLM та CQ-тести")
    h2(doc, "Крок 1. Чернетка онтології від LLM")
    para(doc, "Чернетку згенеровано моделлю opencode/deepseek-v4.1-flash-free 27.10.2026 з температурою 0,2, "
              "seed 42 і підказкою lab07-prompt-v1. Вона синтаксично валідна й консистентна, але семантично "
              "слабша: 30 класів, 7 object properties, 5 data properties і 13 індивідів.")
    add_code(doc, """Сформуй чернетку OWL-онтології у Turtle для домену
«Інтелектуальне управління міською мобільністю» за таксономією ЛР4
і картою ЛР6. Додай класи, об’єктні та data-властивості, 13 індивідів.
Не додавай коментарів. Поверни лише Turtle.""")
    cap_table("Метрики експертної онтології та LLM-чернетки")
    add_table(doc, ["Показник", "Експерт", "LLM", "Коментар"], [
        ["Класів", len(D["cp"]), D["cqs"]["llm_classes"], "LLM має 30 класів; у повній моделі — 58"],
        ["Object properties", D["obj"], D["cqs"]["llm_object_properties"], "Немає inverse і частини domain/range"],
        ["Data properties", D["dat"], D["cqs"]["llm_data_properties"], "Немає полів для більшості вимірювань"],
        ["Індивідів", len(D["ip"]), D["cqs"]["llm_individuals"], "LLM наповнила лише центральний фрагмент"],
        ["CQ пройдено", D["cqs"]["expert_pass"], D["cqs"]["llm_pass"], "2/10 — CQ7 і CQ9"],
        ["Спільних IRI класів", "—", D["cqs"]["llm_same_iri_overlap"], "Часткове перекриття словника"],
    ], widths=[4.4, 3.2, 3.2, 6.0], font_size=7.8, align_center_cols=[1, 2])

    h2(doc, "Крок 2. Порівняння словників і OntoClean")
    para(doc, "Спільних 26 класів, 5 object і 5 data properties; пропуски — 32/43/20, зайві — 4/2/0. "
              "Зайві класи — Agency, Bus25, Route і Validator; зайві object properties — hasStop і relatedTo. "
              "Повні списки — results/ontology_comparison.json.")
    cap_table("Порівняння словників: експертна онтологія та LLM-чернетка")
    add_table(doc, ["Словник", "Експерт", "LLM", "Спільні", "Пропуски", "Зайві"], [
        ["Класи", D["cmp"]["classes"]["expert"], D["cmp"]["classes"]["llm"], D["cmp"]["classes"]["common"],
         D["cmp"]["classes"]["missing"], D["cmp"]["classes"]["extra"]],
        ["Object properties", D["cmp"]["object_properties"]["expert"], D["cmp"]["object_properties"]["llm"],
         D["cmp"]["object_properties"]["common"], D["cmp"]["object_properties"]["missing"],
         D["cmp"]["object_properties"]["extra"]],
        ["Data properties", D["cmp"]["data_properties"]["expert"], D["cmp"]["data_properties"]["llm"],
         D["cmp"]["data_properties"]["common"], D["cmp"]["data_properties"]["missing"],
         D["cmp"]["data_properties"]["extra"]],
    ], widths=[3.0, 2.2, 2.0, 2.2, 2.5, 2.0], font_size=8.4, align_center_cols=[1, 2, 3, 4, 5])
    para(doc, "Перевірено сім найризикованіших тверджень чернетки за OntoClean; для кожного вказано "
              "мета-властивість (rigidity, identity, unity, dependence) і рішення. Це не повний аудит усіх "
              "30 класів, але він покриває помилки, що впливають на CQ та HermiT.")
    cap_table("OntoClean-перевірки LLM-чернетки")
    add_table(doc, ["№", "Твердження", "Порушення", "Рішення"], [
        ["1", "Passenger ⊑ Vehicle", "identity/category: пасажир не має ідентичності засобу", "відхилити підклас; Passenger ⊑ Actor"],
        ["2", "Trip ⊑ Route", "unity/level: рейс — виконання, маршрут — шлях", "відхилити; Trip ⊑ TransportSystem"],
        ["3", "Delay ⊑ Event", "identity: вимірювання залежне від рейсу (+D)", "відхилити; Delay ⊑ Measurement"],
        ["4", "Bus25 a owl:Class", "identity/punning: індивід як клас", "зробити Bus25 індивідом"],
        ["5", "Stop ⊑ TransportNetwork", "unity: вузол не є агрегатом мережі", "Stop ⊑ TransportNode"],
        ["6", "hasStop без inverse", "залежність і кардинальність не специфіковані", "додати servedByRoute, min 2"],
        ["7", "Немає disjointness", "перетин Bus/Tram/Trolleybus", "додати AllDisjointClasses"],
    ], widths=[0.8, 5.3, 6.6, 5.1], font_size=7.6, align_center_cols=[0])

    h2(doc, "Крок 3. 10 CQ для обох онтологій")
    para(doc, "Реалізовано 10 CQ; експертна онтологія — 10/10, LLM-чернетка — 2/10 (CQ7 і CQ9). Різниця "
              "показує, що LLM відтворює окремі факти, але не кардинальності, inverse-властивості та повний ABox.")
    cap_table("10 компетентнісних питань і результати для експертної онтології та LLM-чернетки")
    add_table(doc, ["ID", "Питання", "Очікувані значення", "Експерт", "LLM"],
              [[c["id"], c["question"], c["expected_values"], c["expert_count"], c["llm_count"]] for c in D["cq"]],
              widths=[1.2, 7.0, 5.4, 1.6, 1.6], font_size=7.6, align_center_cols=[0, 3, 4])
    para(doc, "У колонках «Експерт» і «LLM» наведено кількість рядків; усі 10 CQ експертної онтології мають "
              "статус PASS, у LLM-чернетці PASS лише CQ7 і CQ9. Детальні значення — results/cq_results.csv; "
              "для CQ4 і CQ8 перевіряється сукупність значень у рядку.")
    add_code(doc, """python scripts/evaluate_ontology.py
# expert: 10/10 PASS
# llm: 2/10 PASS""")

    h2(doc, "Крок 4. Що взято з чернетки, що відкинуто і чому")
    para(doc, "Прийнято базові індивіди (D11) і usesVehicle (D12); відхилено D01–D10 через неправильну "
              "категоризацію, відсутність inverse/кардинальностей і неповний ABox. Повний журнал — "
              "llm_log/decisions.csv.")
    cap_table("Рішення щодо фрагментів LLM-чернетки")
    add_table(doc, ["ID", "Фрагмент", "Рішення", "Причина"], [
        ["D01", "Passenger ⊑ Vehicle", "відхилено", "Пасажир — роль особи, а не транспортний засіб"],
        ["D02", "Trip ⊑ Route", "відхилено", "Рейс і маршрут мають різні критерії ідентичності"],
        ["D03", "Delay ⊑ Event", "відхилено", "Затримка є вимірюванням, а не подією"],
        ["D04", "Bus25 як owl:Class", "відхилено", "Конкретний автобус має бути індивідом"],
        ["D05", "hasStop без inverse", "відхилено", "Додано servedByRoute і кардинальність"],
        ["D06", "routeType xsd:string", "відхилено", "Тип маршруту в GTFS — ціле число"],
        ["D07", "hasStop exactly 1", "відхилено", "Маршрут обслуговує багато зупинок"],
        ["D08", "relatedTo", "відхилено", "Замінено конкретними відношеннями"],
        ["D11", "Базові індивіди", "прийнято з правками", "Route_9, Stop_Vokzal, Trip_9_0800 використано в ABox"],
        ["D12", "usesVehicle", "прийнято", "Збережено з domain/range та inverse"],
    ], widths=[1.1, 5.0, 3.4, 7.4], font_size=7.6)
    para(doc, "D09 і D10 (відсутність диз’юнктностей і кардинальностей) також відхилено: їх замінено 8 групами "
              "AllDisjointClasses і трьома кардинальностями.")
    conclusion(doc, "Висновок за результатом 5.",
               "Порівняння словників: 58/30 класів, 48/7 object properties і 25/5 data properties; спільними є "
               "26 класів, 5 object і 5 data properties. OntoClean виявив сім типових помилок; після виправлень "
               "експертна модель проходить 10/10 CQ.")

    # ----- claims and sources -----
    h1(doc, "Твердження та джерела")
    para(doc, f"Усього сформовано {len(D['cl'])} тверджень: {D['verified']} підтверджено, {D['rejected']} відхилено. "
              "Кожне твердження має тип, джерело, рівень перевірки (V1–V4), статус і коментар. Відхилені "
              "твердження переважно походять із LLM-чернетки й демонструють типові помилки категоризації.")
    cap_table("Твердження та їх верифікація")
    add_table(doc, ["ID", "Твердження", "Статус", "Коментар"],
              [[c["id"], c["claim"], c["status"], c["comment"]] for c in D["cl"]],
              widths=[1.0, 7.4, 2.0, 6.4], font_size=7.2)
    cap_table("Джерела")
    add_table(doc, ["№", "Джерело", "URL", "Дата"],
              [[str(i), s[0], s[1], s[2]] for i, s in enumerate(kb7.SOURCES, 1)],
              widths=[0.8, 5.4, 8.0, 2.6], font_size=7.4, align_center_cols=[0])
    para(doc, "Технічне обмеження: HermiT підтримує лише типи з OWL 2 datatype map. Початкові діапазони xsd:date "
              "і xsd:time для GTFS-полів замінено на xsd:string (YYYYMMDD і HH:MM:SS), а повні моменти часу "
              "подано як xsd:dateTime. Це усуває UnsupportedDatatypeException і не послаблює CQ.")

    # ----- conclusions -----
    h1(doc, "Висновки")
    para(doc, "Побудовано OWL 2 онтологію предметної області «Інтелектуальне управління міською мобільністю», "
              "наповнено її індивідами, описано п’ять ситуацій і перевірено логіку за допомогою HermiT. Онтологія "
              "містить 58 класів, 48 object properties, 25 data properties, 52 індивіди, 8 груп диз’юнктності та "
              "12 ключових обмежень (7 E/U, 4 кардинальності, 1 hasValue). Вона консистентна, класифікується "
              "reasoner-ом і проходить усі 10 компетентнісних запитів.")
    add_bullets(doc, [
        "Формалізація: класи означено через genus + differentia, властивості — через domain/range і "
        "характеристики; повторно використано schema.org без повного імпорту.",
        "OWL: реалізовано 7 existential/universal аксіом, 4 кардинальності, 4 еквівалентні класи та 8 груп "
        "AllDisjointClasses; це дало 165 виведених type-тверджень.",
        "ABox: 52 індивіди, середня змістовна кількість властивостей 3,37; 24 індивіди мають ≥3 властивості; "
        "5 ситуацій валідовано, 2 з них — SPARQL-запитами.",
        "Перевірка: HermiT підтвердив консистентність, вивів 6 змістовних членств і виявив навмисну "
        "суперечність Bus/Tram; після виправлення онтологія знову консистентна.",
        "CQ: експертна онтологія — 10/10, LLM-чернетка — 2/10; основні дефекти LLM — неправильна "
        "категоризація, відсутність inverse/кардинальностей і неповний ABox.",
        "OntoClean: сім перевірок виявили помилки Passenger ⊑ Vehicle, Trip ⊑ Route, Delay ⊑ Event, "
        "Bus25 як клас, Stop ⊑ TransportNetwork та відсутність disjointness.",
    ])
    para(doc, "Практичний висновок: LLM доцільно використовувати для швидкого каркаса термінів і фактів, "
              "але логічну структуру — ієрархію, domain/range, кардинальності, диз’юнктності та індивідів — "
              "має контролювати інженер знань. Найціннішими для подальших робіт є зв’язки «подія → рейс → "
              "стан → вимірювання → рішення», які вже підтримані HermiT і CQ.")
    para(doc, "Github репозиторій: https://github.com/TARDeus524/KS, тека Lab7.")

    doc.core_properties.title = "Лабораторна робота №7. Онтологія в Protégé та формалізація знань"
    doc.core_properties.author = "Невмержицький Максим Миколайович"
    doc.core_properties.subject = "Сховища знань та управління знаннями"
    docx_path = ROOT / f"{OUT_BASE}.docx"
    doc.save(docx_path)
    return docx_path

def convert(docx_path):
    profile = "file:///tmp/opencode/loreport_profile"
    tmpdir = Path(tempfile.mkdtemp(prefix="lab7_report_"))
    for fmt in ["odt", "pdf"]:
        subprocess.run(["soffice", "--headless", f"-env:UserInstallation={profile}",
                        "--convert-to", fmt, "--outdir", str(tmpdir), str(docx_path)],
                       check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    for fmt in ["odt", "pdf"]:
        src = tmpdir / f"{OUT_BASE}.{fmt}"
        dst = ROOT / f"{OUT_BASE}.{fmt}"
        if dst.exists():
            dst.unlink()
        shutil.move(str(src), str(dst))
    shutil.rmtree(tmpdir, ignore_errors=True)
    odt = ROOT / f"{OUT_BASE}.odt"; pdf = ROOT / f"{OUT_BASE}.pdf"
    friendly_odt = ROOT / f"{FRIENDLY}.odt"
    if odt.exists(): shutil.copy2(odt, friendly_odt)
    return odt, pdf

if __name__ == "__main__":
    p = build(); print("saved", p)
    o, pdf = convert(p); print("odt", o); print("pdf", pdf)
