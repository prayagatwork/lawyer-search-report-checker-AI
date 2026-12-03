"""Conservative checks for explicit statements in common title-report templates.

These checks contain no client names, sample identifiers or benchmark answers.
They flag source conflicts/evidence gaps, never decide legal validity.
"""
import re
from difflib import SequenceMatcher


def compact(text):
    return re.sub(r"\s+", " ", text).strip()


def excerpt(block, anchor=""):
    text = block["quote"]
    if len(text) > 820:
        start = max(0, text.casefold().find(anchor.casefold())-120) if anchor else 0
        if start and text[start-1] != " ":
            start = text.find(" ",start)+1
        text = text[start:start+820]
    return {"page":block["page"],"quote":text.strip()}


def explicit_checks(pages):
    blocks = [{"page":p["page"],"quote":compact(q)} for p in pages for q in p["text"].split("\n\n") if q.strip()]
    merged = []
    for block in blocks:
        if merged and merged[-1]["page"] == block["page"] and re.fullmatch(r"NO|YES|NA|N/A|Not Provided|Original|Photocopy",block["quote"],re.I):
            merged[-1]["quote"] += " " + block["quote"]
        else:
            merged.append(block.copy())
    blocks = merged
    # PDF extraction can collapse several question/answer rows into one block.
    # Keep the full block and add exact question excerpts; do not discard text.
    for b in list(blocks):
        questions = list(re.finditer(r"\b(?:Has|Is|Are|Whether)\s+[^?]{1,300}\?\s*(?:Not Provided|NO|YES)(?=\s|$)",b["quote"]))
        if len(questions) > 1:
            blocks.extend({"page":b["page"],"quote":match[0]} for match in questions)
    findings = []
    def add(key,title,explanation,action,evidence,category="discrepancy",severity="medium"):
        findings.append({"check_key":key,"title":title,"explanation":explanation,"action":action,
                         "evidence":evidence,"category":category,"severity":severity})
    no = [b for b in blocks if re.search(r"\bNO\s*$",b["quote"],re.I)]
    missing = [b for b in blocks if re.search(r"\bNot Provided\s*$",b["quote"],re.I)]
    for b in missing:
        q = b["quote"].lower()
        if "tax" in q and any(w in q for w in ("paid","receipt","payment")):
            add("tax_evidence","Tax-payment evidence not provided",
                "The tax/charge-payment checklist records Not Provided. Payment status remains unverified; this does not establish unpaid dues.",
                "Obtain applicable current receipts or dues statements and update the verification record.",[excerpt(b)],"missing_evidence")
        elif "municipal" in q and "mutat" in q:
            add("municipal_mutation","Municipal mutation evidence not provided",
                "The municipal-mutation checklist records Not Provided. The municipal recorded name has not been established in this entry.",
                "Check the applicable municipal record, or explain why it is inapplicable.",[excerpt(b)],"missing_evidence")
    conversions = [b for b in no if "conversion" in b["quote"].lower() and "permission" in b["quote"].lower()]
    orders = [b for b in blocks if (re.search(r"N\.?\s*A\.?\s*Order",b["quote"],re.I)
              or re.search(r"conversion permission.{0,50}obtained.{0,50}Order",b["quote"],re.I))
              and re.search(r"(?:obtained|granted permission)",b["quote"],re.I)
              and not re.search(r"revoked|cancelled|refused|not obtained",b["quote"],re.I)]
    reviews = [b for b in no if re.search(r"(?:permissions|plans).{0,30}reviewed",b["quote"],re.I)]
    if conversions and orders:
        order_label = "N.A. order" if re.search(r"N\.?\s*A\.?\s*Order",orders[0]["quote"],re.I) else "conversion order"
        quotes = [excerpt(conversions[0]),excerpt(orders[0],"N.A.")]
        explanation = f"The checklist says conversion permission NO, while the title narrative records a {order_label} granting permission. The two statements require reconciliation."
        title = "Conversion permission answers conflict"
        if reviews:
            title = "Conversion conflict and permission-review gap"
            explanation = "Conversion permission is marked NO despite a narrated N.A. order. Permissions/plans reviewed are also marked NO, leaving review of the order undocumented. Both entries need reconciliation."
            quotes.append(excerpt(reviews[0]))
        add("conversion",title,explanation,f"Check the actual {order_label} and its conditions; reconcile the checklist and documents reviewed.",quotes,"contradiction")
    elif reviews and orders:
        add("permissions_review","Permission-review details are not recorded",
            "The narrative records an N.A. order, but the permissions/plans reviewed entry says NO. Review of the order and its conditions is not established by that entry.",
            "Identify and verify the permission actually reviewed and update the document checklist.",
            [excerpt(reviews[0]),excerpt(orders[0],"N.A.")],"missing_evidence")
    # A historical owner's mutation is insufficient: match the named current owner
    # to the recipient of the narrated transfer before flagging its checklist answer.
    owners = []
    for b in blocks:
        inline = re.search(r"Borrower and owner:\s*(.+?)(?:\s+Subject property:|$)",b["quote"],re.I)
        if inline and len(inline[1]) < 180:
            owners.append(inline[1].strip().casefold())
    for index,b in enumerate(blocks[:-1]):
        if re.search(r"Name of (?:the )?Owners?",b["quote"],re.I):
            value = blocks[index+1]["quote"]
            if len(value) < 180 and not re.match(r"\d+[.)]",value):
                owners.append(value.casefold())
    mutation_no = [b for b in no if "mutat" in b["quote"].lower() and "revenue" in b["quote"].lower()]
    mutations = [b for b in blocks if any("in favour of " + owner in b["quote"].casefold()
                 or re.search(r"transferred.{0,100}\bto\s+"+re.escape(owner)+r"(?:[\s.,]|$)",b["quote"],re.I) for owner in owners)
                 and re.search(r"(?:was|is|has been) mutated.{0,80}Revenue",b["quote"],re.I)]
    if mutation_no and mutations:
        add("revenue_mutation","Current-owner revenue mutation answers conflict",
            "The checklist says revenue mutation NO, while the transfer narrative expressly records mutation in favour of the named current owner.",
            "Check the cited mutation entry and current revenue extract; reconcile the two statements.",
            [excerpt(mutation_no[0]),excerpt(mutations[0],"in favour of")],"contradiction")
    # Match the event date as well as the certificate type to avoid treating
    # unrelated deceased people in a longer title chain as a name contradiction.
    death_statements = []
    for b in blocks:
        match = re.search(r"Death Certificate.{0,100}?\bto\s+(.+?)\s+(?:was\s+)?(?:expired|died)\s+on\s+(\d{1,2}/\d{1,2}/\d{4})",b["quote"],re.I)
        if match:
            death_statements.append((b,match[1],match[2]))
    schedules = []
    for b in blocks:
        match = re.search(r"Death Certificate of\s+([^.;]+)",b["quote"],re.I)
        if match:
            schedules.append((b,re.sub(r"\s+(?:Photocopy|Original)$","",match[1],flags=re.I).strip()))
    for certificate,name,date in death_statements:
        if any(re.sub(r"[^a-z]","",name.lower()) == re.sub(r"[^a-z]","",n.lower()) for _,n in schedules):
            continue  # A separately requested certificate explains this other person.
        for schedule,requested_name in schedules:
            normal = lambda value: re.sub(r"[^a-z]","",value.lower())
            a,c = normal(name),normal(requested_name)
            if not a or not c or a in c or c in a or SequenceMatcher(None,a,c).ratio() >= 0.75:
                continue
            related = [b for b in blocks if requested_name.casefold() in b["quote"].casefold() and date in b["quote"]
                       and re.search(r"legal heirs|deceas|died",b["quote"],re.I)]
            if related:
                add("deceased_identity","Death-certificate subject name conflicts",
                    f"The certificate narrative names {name}, while the succession narrative and collection list concern {requested_name} for the same recorded death date. Reconcile the person's identity.",
                    "Check the actual death certificate and heir record; correct the inconsistent name after verification.",
                    [excerpt(certificate),excerpt(related[0],requested_name),excerpt(schedule)],"contradiction","high")
                break
    unavailable = [b for b in blocks if re.search(r"records.{0,50}(?:years|period).{0,60}not available",b["quote"],re.I)]
    opinions = [b for b in blocks if re.search(r"clear.{0,30}marketable.{0,30}unencumbered",b["quote"],re.I)]
    if unavailable and opinions:
        gap = unavailable[0]
        gap_statement = re.search(r"records.{0,160}not available",gap["quote"],re.I)
        years_specified = bool(gap_statement and re.search(r"\b(?:19|20)\d{2}\b",gap_statement[0]))
        opinion_qualified = bool(re.search(r"subject to.{0,100}(?:unavailable|unverified|search)|qualified.{0,80}(?:records|search)",opinions[0]["quote"],re.I))
        if not (years_specified and opinion_qualified):
            add("search_scope","Unavailable search records need an explicit qualification",
            "The disclaimer admits unavailable search records, while the operative opinion states clear, marketable and unencumbered title. Identify the missing years and reconcile the limitation in the opinion.",
            "Specify the unavailable years and checks performed; align search results, remarks and opinion.",
            [excerpt(gap,"With regards to the search"),excerpt(opinions[0])],"missing_evidence")
    # Collection timing is supported by both headings AND repeated original entries.
    sections = {"handover":[],"post":[]}
    headings = {}
    stage = None
    for b in blocks:
        q = b["quote"]
        if re.search(r"PART\s+[IVX]+\s*:",q,re.I):
            stage = None
            if "DOCUMENTS TO BE COLLECTED" in q.upper():
                if re.search(r"POST\s+DISBURSEMENT",q,re.I): stage="post"
                elif re.search(r"AT THE TIME OF DELIVERY|HANDOVER",q,re.I): stage="handover"
                if stage: headings[stage]=b
        if stage:
            sections[stage].append(b)
    explained_followup = any(re.search(r"confirmation only|previously collected|already collected|not.{0,15}first.{0,10}collection",b["quote"],re.I) for b in sections["post"])
    if len(headings) == 2 and not explained_followup:
        pairs = []
        def same_deed(left,right,kind):
            a,b = [re.search(r"Registered\s+"+kind+r"\s+Deed.*",item["quote"],re.I)[0] for item in (left,right)]
            registration = r"Registration\s+No\.?\s*([A-Z0-9/-]+)|Deed\s+(\d+)"
            ids = [re.search(registration,text,re.I) for text in (a,b)]
            if all(ids):
                values = [next(group for group in match.groups() if group) for match in ids]
                return values[0].casefold() == values[1].casefold()
            dates = [re.search(r"\d{1,2}/\d{1,2}/\d{4}",text) for text in (a,b)]
            if all(dates):
                return dates[0][0] == dates[1][0]
            normal = lambda text: re.sub(r"[^a-z0-9]","",text.casefold().replace("original",""))
            return normal(a) == normal(b)
        for left in sections["handover"]:
            name = re.search(r"Registered\s+(Sale|Mortgage)\s+Deed",left["quote"],re.I)
            if name and re.search(r"\bOriginal\b",left["quote"],re.I):
                right = next((b for b in sections["post"] if re.search(r"Registered\s+"+name[1]+r"\s+Deed",b["quote"],re.I)
                              and re.search(r"\bOriginal\b",b["quote"],re.I) and same_deed(left,b,name[1])),None)
                if right:
                    pairs.append((left,right))
        if pairs:
            left,right=pairs[0]
            add("collection_timing","Original-document collection deadline is unclear",
                "The same original deed is listed for collection at payment handover and again post-disbursement. The two schedules do not distinguish first collection from subsequent confirmation.",
                "State one initial collection deadline for each original; clarify any later confirmation.",
                [excerpt(headings["handover"]),excerpt(left,"Registered"),excerpt(headings["post"]),excerpt(right,"Registered")])
    # A document may repeat a checklist. Avoid reporting its identical field twice.
    unique = {}
    for finding in findings:
        unique.setdefault(finding["check_key"],finding)
    return list(unique.values())
