"""Export the explicitly requested sample comparison and local review PDFs."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Spacer
from portal.reports import summary_pdf, detail_pdf, para
from portal.storage import now


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--comparison", type=Path, required=True)
    parser.add_argument("--desktop", type=Path, required=True)
    parser.add_argument("--model-comparison",type=Path,required=True)
    args = parser.parse_args()
    result = json.loads((args.candidate/"findings.json").read_text())
    comparison = json.loads(args.comparison.read_text())
    model_comparison = json.loads(args.model_comparison.read_text())
    model_covered = sum(row["status"] == "covered" for row in model_comparison["coverage"])
    covered = sum(row["status"] == "covered" for row in comparison["coverage"])
    total = len(comparison["coverage"])
    job = {"reference":"SHREE VINAYAK DEVELOPERS | Local portal review", "filename":"DIGITAL .TATA HOUSING NEW FORMAT - SHREE VINAYAK DEVELOPERS.pdf",
           "employee":"Combined checker validation", "id":"vinayak-local-validation", "created_at":now(), "details_filename":"Vinayak_Local_Review_Detailed.pdf"}
    summary_pdf(args.desktop/"Vinayak_Local_Review_One_Page.pdf",job,result)
    detail_pdf(args.desktop/"Vinayak_Local_Review_Detailed.pdf",job,result)
    story = [para("VINAYAK | CHECKER COVERAGE COMPARISON",17,True),
             para("Local model: " + result["model"] + " | Explicit document checks + AI assistance",9),
             para(f"Combined checker: {covered}/{total} covered ({covered/total:.0%}) | Model alone: {model_covered}/{total}",13,True),
             para("Acceptance target: every verified reference issue in this sample must be identified. Partial coverage counts as a miss. This measures sample recall; it does not guarantee accuracy on other reports.",8.5),Spacer(1,7)]
    rows = [[para("Reference check",8,True),para("Location",8,True),para("Model alone",8,True),para("Combined",8,True),para("Final IDs",8,True)]]
    locations = ["pp. 3, 4","pp. 3, 4","pp. 4-6","pp. 1, 4","p. 2","p. 3","pp. 2-4","pp. 5, 7","pp. 5, 6"]
    for index,row in enumerate(comparison["coverage"]):
        rows.append([para(row["check"],8),para(locations[index],8),para(model_comparison["coverage"][index]["status"].upper(),7.5),para(row["status"].upper(),7.5,True),para(", ".join(row["local_ids"]) or "-",8)])
    table = Table(rows,colWidths=[231,58,76,76,72],hAlign="LEFT")
    table.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"TOP"),("BACKGROUND",(0,0),(-1,0),colors.HexColor("#e7efec")),
                              ("LINEBELOW",(0,0),(-1,-1),0.4,colors.HexColor("#dae3df")),("LEFTPADDING",(0,0),(-1,-1),6),
                              ("RIGHTPADDING",(0,0),(-1,-1),6),("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),3)]))
    story += [table,Spacer(1,12),para("Quality of the returned findings",10,True)]
    counts = {key:sum(f["judgment"]==key for f in comparison["local_findings"]) for key in ("supported","partly_supported","unsupported","duplicate")}
    story.append(para(" | ".join(f"{key.replace('_',' ')}: {value}" for key,value in counts.items()),8.5))
    story.append(para(comparison["summary"],8.5))
    rules = sum(f["source"] == "rule_check" for f in result["findings"])
    story += [para(f"Attribution: {rules}/{len(result['findings'])} final findings came from explicit document checks. The model alone did not achieve 100% coverage. This report was used during development; an unseen report set has not been evaluated.",8.5),
              Spacer(1,8),para(f"Method: original seven-page PDF; independent OpenAI reference; a recorded local reasoning pass; current explicit checks and source-evidence filters; OpenAI source-grounded comparison ({comparison['model']}).",8),
              para(f"Observed source-analysis call plus final processing: {result['elapsed_seconds']:.0f} seconds on an 8 GB Apple M2 Mac. The source analysis was reused for this comparison, not rerun. Windows speed is unmeasured.",8),
              para("OpenAI was used only for the requested validation. Daily portal reviews use local AI. Review the accompanying detailed PDFs before legal sign-off.",8)]
    SimpleDocTemplate(str(args.desktop/"Vinayak_Model_Comparison.pdf"),pagesize=A4,leftMargin=40,rightMargin=40,topMargin=36,bottomMargin=36).build(story)
    print(f"Comparison: {covered}/{total} covered. Quality counts: {counts}")


if __name__ == "__main__":
    main()
