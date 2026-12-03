from pathlib import Path
import pymupdf

root = Path(__file__).resolve().parent.parent
folder = root / "examples"
folder.mkdir(exist_ok=True)
pages = [
    "DEMONSTRATION ONLY - FICTIONAL LEGAL REPORT\n\nApplication: DEMO-001\nBorrower and owner: Example Developers\nSubject property: Block 100, Final Plot 200, T.P. Scheme No. 12/A.\n\nCHECKLIST\nHas residential conversion permission been obtained? NO\nIs the current owner recorded in the revenue mutation record? NO\nAre current municipal tax payment receipts available? Not Provided\n\nNo minors or litigation are reported.\n",
    "DEMONSTRATION ONLY - TITLE NARRATIVE\n\nThe subject property is Block 100, Final Plot 200, T.P. Scheme No. 12.\nNo scheme-number change is described in this report.\n\nResidential conversion permission was obtained by Collector Order 321\ndated 22/07/2022 for this subject property.\n\nRegistered Sale Deed 456 dated 28/09/2022 transferred the subject property\nto Example Developers. The current owner's name was mutated in the\nrevenue records by Entry 789 dated 02/04/2025.\n\nThe underlying records are not attached to this fictional test report.\n"
]
with pymupdf.open() as doc:
    for text in pages:
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(45,45,550,790), text, fontsize=12)
    doc.save(folder / "DEMO_REPORT.pdf")
print(folder / "DEMO_REPORT.pdf")
