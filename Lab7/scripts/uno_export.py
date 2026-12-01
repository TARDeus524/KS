# -*- coding: utf-8 -*-
"""Оновлює зміст/полета в DOCX через LibreOffice UNO і експортує ODT/PDF."""
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

_uno_path = Path(f"/usr/lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages")
if _uno_path.exists() and str(_uno_path) not in sys.path:
    sys.path.append(str(_uno_path))
import uno
from com.sun.star.beans import PropertyValue


def _prop(name, value):
    p = PropertyValue()
    p.Name = name
    p.Value = value
    return p


def _connect(port, timeout=30):
    local = uno.getComponentContext()
    resolver = local.ServiceManager.createInstanceWithContext(
        "com.sun.star.bridge.UnoUrlResolver", local)
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            ctx = resolver.resolve(
                f"uno:socket,host=127.0.0.1,port={port};urp;StarOffice.ComponentContext")
            desktop = ctx.ServiceManager.createInstanceWithContext(
                "com.sun.star.frame.Desktop", ctx)
            return desktop, ctx
        except Exception as exc:
            last = exc
            time.sleep(0.5)
    raise RuntimeError(f"LibreOffice UNO не піднявся: {last}")


def _update_fields(doc):
    indexes = doc.getDocumentIndexes()
    for i in range(indexes.getCount()):
        indexes.getByIndex(i).update()
    fields = doc.getTextFields()
    if hasattr(fields, "getCount"):
        fields = [fields.getByIndex(i) for i in range(fields.getCount())]
    for field in fields:
        try:
            field.update()
        except Exception:
            pass


def export_report(docx_path, root, out_base, friendly):
    docx_path = Path(docx_path).resolve()
    root = Path(root).resolve()
    profile = Path(tempfile.mkdtemp(prefix="lo_profile_"))
    port = 2083
    proc = subprocess.Popen([
        "soffice", "--headless", "--norestore", "--nofirststartwizard",
        f"-env:UserInstallation={profile.as_uri()}",
        f"--accept=socket,host=127.0.0.1,port={port};urp;StarOffice.ServiceManager",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    doc = None
    try:
        desktop, _ = _connect(port)
        doc = desktop.loadComponentFromURL(
            uno.systemPathToFileUrl(str(docx_path)), "_blank", 0,
            (_prop("Hidden", True), _prop("ReadOnly", False)))
        _update_fields(doc)
        doc.storeToURL(uno.systemPathToFileUrl(str(docx_path)),
                       (_prop("FilterName", "MS Word 2007 XML"), _prop("Overwrite", True)))
        odt = root / f"{out_base}.odt"
        pdf = root / f"{out_base}.pdf"
        doc.storeToURL(uno.systemPathToFileUrl(str(odt)),
                       (_prop("FilterName", "writer8"), _prop("Overwrite", True)))
        doc.storeToURL(uno.systemPathToFileUrl(str(pdf)),
                       (_prop("FilterName", "writer_pdf_Export"), _prop("Overwrite", True)))
        friendly_odt = root / f"{friendly}.odt"
        if odt.exists():
            shutil.copy2(odt, friendly_odt)
        return odt, pdf
    finally:
        if doc is not None:
            try:
                doc.close(True)
            except Exception:
                pass
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.terminate()
        shutil.rmtree(profile, ignore_errors=True)
