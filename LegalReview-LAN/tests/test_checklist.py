from portal.review import rule_findings, prefer_explicit_checks


def page(*blocks):
    return [{"page":1,"text":"\n\n".join(blocks),"ocr":False}]


def keys(pages):
    return {f.get("check_key") for f in rule_findings(pages)}


def test_explicit_gaps_do_not_assert_nonpayment_or_nonmutation():
    findings = rule_findings(page("Whether property tax has been paid?","Not Provided",
                                 "Whether property is mutated in Municipal records?","Not Provided"))
    assert {f["check_key"] for f in findings} == {"tax_evidence","municipal_mutation"}
    assert all(f["category"] == "missing_evidence" for f in findings)
    assert "does not establish unpaid dues" in findings[0]["explanation"]
    assert not keys(page("Tax receipts were previously Not Provided but have now been verified."))


def test_conversion_order_and_permissions_review_reconciled_together():
    source = page("Whether permission for conversion is obtained?","NO",
                  "N.A. Order obtained from Collector granted permission for residential use.",
                  "Details of Sanction / Permissions / Plans Reviewed","NO")
    f = rule_findings(source)[0]
    assert f["check_key"] == "conversion" and len(f["evidence"]) == 3
    assert "review" in f["explanation"].lower()
    assert "conversion" not in keys(page("Whether permission for conversion is obtained? NO",
        "N.A. Order was cancelled; permission was not obtained."))


def test_revenue_mutation_requires_the_current_owner_not_a_previous_owner():
    base = ["Name of the Owners:","Example Builders", "Whether property is mutated in Revenue records?", "NO"]
    previous = "The sale was in favour of Previous Owner and this was mutated in the Record of Revenue."
    current = "The sale was in favour of Example Builders and this was mutated in the Record of Revenue."
    assert "revenue_mutation" not in keys(page(*base,previous))
    assert "revenue_mutation" in keys(page(*base,current))


def test_deceased_identity_compares_names_for_same_event_not_certificate_dates():
    succession = "Pedhinama of legal heirs of Decease Anil Kumar who expired on 05/04/2010."
    requested = "Death Certificate of Anil Kumar. Photocopy"
    mismatched = "Death Certificate issued by Health Department to Ramesh Shah was expired on 05/04/2010 and certificate issued on 15/02/2023."
    assert "deceased_identity" in keys(page(succession,requested,mismatched))
    assert "deceased_identity" not in keys(page(succession,requested,mismatched.replace("Ramesh Shah","Anil Kumar")))
    assert "deceased_identity" not in keys(page(succession,requested,mismatched.replace("05/04/2010","02/02/2009")))
    assert "deceased_identity" not in keys(page(succession,requested,mismatched,"Death Certificate of Ramesh Shah. Photocopy"))


def test_search_gap_already_specified_and_qualified_is_not_flagged():
    assert "search_scope" in keys(page("The records of some years were not available and could not be verified.",
                                      "The owner has clear, marketable and unencumbered title."))
    assert "search_scope" not in keys(page("The records for years 2014 and 2015 were not available.",
        "The owner has clear, marketable and unencumbered title subject to the unavailable search records for 2014 and 2015."))


def test_original_collection_timing_requires_two_headings_and_originals():
    source = ["PART IX: DOCUMENTS TO BE COLLECTED AT PAYMENT HANDOVER:",
              "Registered Sale Deed 777", "Original", "PART X: DOCUMENTS TO BE COLLECTED POST DISBURSEMENT:",
              "Registered Sale Deed 777", "Original"]
    assert "collection_timing" in keys(page(*source))
    assert "collection_timing" not in keys(page(*(s.replace("Original","Photocopy") for s in source)))
    assert "collection_timing" not in keys(page(*source,"Post-disbursement confirmation only of originals already collected."))
    other_deed = source.copy()
    other_deed[4] = "Registered Sale Deed 888"
    assert "collection_timing" not in keys(page(*other_deed))


def test_template_values_are_not_bound_to_a_specific_client():
    for owner in ("North Star Projects","Blue River Estates"):
        source = page("Name of the Owners:",owner,"Whether property is mutated in Revenue records? NO",
                      f"Registered sale in favour of {owner} and this was mutated in Revenue records by entry 55.")
        finding = next(f for f in rule_findings(source) if f["check_key"] == "revenue_mutation")
        assert owner in finding["evidence"][1]["quote"]


def test_precise_check_replaces_duplicate_ai_paraphrase_but_not_other_subjects():
    rules = rule_findings(page("Whether property tax has been paid? Not Provided"))
    duplicate = rules[0] | {"source":"local_ai","title":"Tax payment evidence missing"}
    unrelated = rules[0] | {"source":"local_ai","title":"Conflicting registration numbers"}
    kept,replaced = prefer_explicit_checks(rules+[duplicate,unrelated])
    assert len(kept) == 2 and len(replaced) == 1 and unrelated in kept


def test_positive_fact_does_not_prove_missing_evidence():
    from portal.review import screen_findings,validate_finding
    source = page("The property measures 2 hectares (20,000 square metres).")
    raw = {"title":"Area notation","explanation":"The units differ so verification might be needed.",
           "action":"Verify the area.","severity":"low","category":"missing_evidence",
           "evidence":[{"page":1,"quote":source[0]["text"]}]}
    candidate = validate_finding(raw,source)
    def should_not_need_model(payload):
        raise AssertionError("An unsupported evidence-gap inference should be rejected directly")
    kept,removed,warnings = screen_findings(source,[candidate],{},transport=should_not_need_model)
    assert not kept and len(removed)==1 and not warnings


def test_collapsed_checklist_rows_and_inline_owner_are_read_correctly():
    source = page("Borrower and owner: Blue River Estates Subject property: Plot 55.",
        "CHECKLIST Has residential conversion permission been obtained? NO Is the current owner in the revenue mutation record? NO Are current tax payment receipts available? Not Provided",
        "Residential conversion permission was obtained by Collector Order 900 for this property.",
        "The deed transferred this property to Blue River Estates. The current owner's name was mutated in the revenue records.")
    assert {"conversion","revenue_mutation","tax_evidence"} <= keys(source)
