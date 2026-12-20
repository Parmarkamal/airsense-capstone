"""
Update all dynamic Word fields (TOC, List of Figures, List of Tables, Page Numbers)
via Microsoft Word COM, save the updated DOCX, export AirSense_Capstone_Report_Final.pdf,
and render key audit pages to temporary PNGs for visual inspection.
"""

from __future__ import annotations

import sys
from pathlib import Path

import win32com.client as win32

AIRSENSE_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = AIRSENSE_ROOT / "report_output"
DOCX_PATH = (OUT_DIR / "AirSense_Capstone_Report_Final.docx").resolve()
PDF_PATH = (OUT_DIR / "AirSense_Capstone_Report_Final.pdf").resolve()


def export_docx_to_pdf() -> int:
    if not DOCX_PATH.exists():
        raise FileNotFoundError(f"DOCX not found: {DOCX_PATH}")

    word = win32.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    doc = None
    try:
        doc = word.Documents.Open(str(DOCX_PATH))
        doc.Repaginate()
        for toc in doc.TablesOfContents:
            toc.Update()
        doc.Fields.Update()
        for sec in doc.Sections:
            for hdr in sec.Headers:
                hdr.Range.Fields.Update()
            for ftr in sec.Footers:
                ftr.Range.Fields.Update()
        doc.Repaginate()
        for toc in doc.TablesOfContents:
            toc.Update()
        doc.Fields.Update()

        total_pages = int(doc.ComputeStatistics(2))  # wdStatisticPages = 2
        doc.Save()
        doc.ExportAsFixedFormat(
            OutputFileName=str(PDF_PATH),
            ExportFormat=17,  # wdExportFormatPDF
            OpenAfterExport=False,
            OptimizeFor=0,
            Range=0,
            Item=0,
            IncludeDocProps=True,
            KeepIRM=True,
            CreateBookmarks=1,  # wdExportCreateHeadingBookmarks
            DocStructureTags=True,
            BitmapMissingFonts=True,
            UseISO19005_1=False,
        )
        print(f"EXPORTED_PDF_OK: {PDF_PATH} | TOTAL_PAGES: {total_pages}")
        return total_pages
    finally:
        if doc is not None:
            doc.Close(False)
        word.Quit()


if __name__ == "__main__":
    export_docx_to_pdf()
