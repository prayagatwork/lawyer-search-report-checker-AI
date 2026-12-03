LEGAL REVIEW LAN - WINDOWS HANDOFF
Version 0.1.3 | Updated 19 September 2026

FIRST TIME ON THE WINDOWS HOST

1. Copy the ZIP from your pen drive to the Windows PC. Right-click > Extract All.
   Keep the extracted LegalReview-LAN folder on the PC, not on the pen drive.
   Example location: Documents\LegalReview-LAN.

2. Double-click Setup_LegalReview.exe (or SETUP_WINDOWS.cmd).
   Leave internet connected. Setup installs the bundled Python/PDF components,
   checks English OCR, and downloads Ollama plus Qwen3.5 4B (about 5 GB total).
   The download can take a while. Re-running setup resumes the model download.
   No API key, model subscription, Python install, or database is required.

3. During setup choose a reports folder, then create an office password.
   You can select an existing LAN share such as \\SERVER\LegalReports.
   A folder on this same PC is preferable for speed and reliability; it can
   then be shared with staff. Do not share the application folder itself.

4. Double-click ENABLE_LAN_ACCESS.cmd once. Windows asks for administrator
   permission to allow the portal through the firewall on the office network.
   The rule permits local-subnet access on Private/Domain networks only.

5. If your report folder is not already shared, optionally run
   SHARE_REPORT_FOLDER.cmd. It creates a read-only share for the Windows
   user/group you choose. Staff can read PDFs directly in File Explorer.
   This requires authorized Windows credentials; it does not enable guests.

6. Double-click START_PORTAL.cmd (or the new desktop shortcut).
   Keep the window open. Open http://localhost:8765 on the host PC.
   Staff open the LAN address printed in that window, for example:
   http://192.168.1.50:8765
   Staff enter their name and the office password, then upload the PDF.

EVERYDAY USE

- Start the portal when the host starts. This version runs while the current
  Windows user stays signed in; it is not an unattended Windows service.
- The host must remain awake and connected to the LAN. Ctrl+C stops the portal.
- Other employees need only their browser. Nothing is installed on their PCs.
- English digital and scanned PDF reports are supported. Maximum 30 MB,
  80 pages, and 250,000 extracted characters. Password PDFs must be unlocked.
- One local AI review runs at a time. A separate preparation worker reads
  other uploaded PDFs and publishes preliminary document checks in parallel.
  Open a queued/reviewing case to see or download its preliminary findings.
  Scanned PDFs require OCR first. Preliminary findings do not complete AI review.
  The combined waiting/preparation/AI workload is bounded to 40 active jobs.
- Close the portal before running STOP_LOCAL_AI.cmd to release AI memory.
- Each upload gets a separate folder, even if its filename/reference is reused.
- Download the one-page summary or the full report from the portal. Both are
  saved automatically in the shared reports folder.
- The summary shows as many top-priority findings as fit; the full report
  and findings.json preserve all accepted findings and coverage notes.
- A missing/unavailable AI model is not reported as a successful clean review.
- No issues flagged means only that the system found none. An advocate must
  still verify the underlying records and authorize legal sign-off.

PC REQUIREMENTS

- Intel/AMD 64-bit Windows 10 22H2 or Windows 11. ARM Windows is not packaged.
- 8 GB RAM configuration; close memory-heavy apps during reviews.
- Keep at least 20 GB disk space free for download, extraction, and model.
- Internet for first setup only. Local AI endpoint is 127.0.0.1:11435.
- CPU-only inference is supported, but speed depends on the processor.
  Actual timing and memory use must be measured on the target PC.

MODEL

Default: qwen3.5:4b (Q4_K_M quantization, about 3.4 GB model download).
This is a free local candidate for the stated 8 GB host; it is not a claim
that this model alone is reliable enough to find every legal-report error.
The model alone fully covered only 3 of 9 reference checks in the sample.
The combined checker covered all 9 using eight explicit source-backed checks,
with no unsupported final findings in the independent OpenAI comparison.
All eight final sample findings came from the explicit document checks.
See VALIDATION.md and validation\coverage-summary.json for the actual results.

The default is a slower reasoning review (16,384-token context), combined
with explicit checks for checklist answers, missing evidence, identity,
search limitations and document-collection timing. Selected source blocks
are matched to original PDF pages. A precise field check replaces an AI
paraphrase of the same issue; unsupported evidence-gap guesses are excluded.
The model can propose additional issues, which receive a further local check.
Processing completion does not mean every real discrepancy was found. Reports
larger than the small-model full-document budget are flagged incomplete for
cross-section comparisons, even when every section has been processed.

Version 0.1.3 publishes the existing explicit document checks before AI runs.
In the Vinayak development sample, these produce the same eight findings
covering nine known reference checks. New discrepancies can still require AI
and human review. The separate preliminary PDF is labelled AI REVIEW PENDING;
it is not a final clearance. Full reports appear only after all AI work finishes.
PDF preparation can proceed during another report's AI review, while inference
stays serial to avoid competing model contexts on the 8 GB host. The full
reasoning prompts, model, context size and evidence screening are preserved.
This improves time to preliminary findings; it does not accelerate the model's
generation or establish 11-30 complete reviews within an eight-hour day.

The source-analysis call on the seven-page development report took about
8 minutes 41 seconds on an 8 GB Apple M2 Mac. Windows CPU-only operation can
be slower, and additional interpretation checks add time. Keep the host awake.
The user's i5-4570S Windows host actually generated about 2.6 tokens/second.
A pass near 9,000 output tokens can take roughly an hour on that processor,
with additional time for evidence checks. Available RAM is not a speed rating.
Version 0.1.2 receives output continuously and updates the review's message
about every 15 seconds while output arrives. Preparing the input can still
take several minutes before the first output. Partial model output is not accepted.
The default inactivity timeout is 10 minutes between network output, with
a two-hour per-call runtime limit checked as stream events arrive. This allows
an active slow pass to exceed the old non-streaming one-hour timeout. It does
not accelerate inference or change the model, prompts, context or output budget.
The final checker was evaluated using this recorded source analysis plus its
current rules/filters; the full AI call was not repeated for that comparison.
100% refers only to the nine verified checks in this development sample.
It is not a guarantee for future reports or unseen legal-report formats.

If the host runs out of memory, close other applications and retry. A smaller
qwen3.5:2b option is supported, with a possible quality trade-off. For model
changes: stop the portal, edit only the model value in config.local.json,
then re-run SETUP_WINDOWS.cmd and keep the existing settings. A 9B option
is supported for a future RAM upgrade; it is not recommended on this 8 GB PC.

SHARED FOLDER CONTENTS

<review ID>\original.pdf          Uploaded PDF, preserved as received
<review ID>\review.json           Staff name, reference, timestamps and status
<review ID>\extracted_text.json   Page-by-page text and OCR indicators
<review ID>\preliminary_report.pdf One-page preliminary document checks
<review ID>\preliminary_details.pdf All preliminary evidence and actions
<review ID>\preliminary_findings.json Preliminary result; AI still pending
<review ID>\findings.json         All accepted findings, evidence and coverage
<review ID>\discrepancy_report.pdf One-page summary
<review ID>\detailed_report.pdf   All findings with full quotations
<review ID>\history\             Reports from earlier retry attempts

The portal lists case references alongside IDs. Staff names are self-declared
using a shared office password; this is not individual identity verification
or an approval/audit system. No automatic final sign-off is performed.

IF SOMETHING DOES NOT WORK

- For a review that appears stuck, keep it running and run CHECK_RUNNING_REVIEW.cmd.
  It reads the current job stages, loaded AI model, five seconds of AI process
  CPU activity, available RAM and recent logs. Read logs\running-review-check.txt.
  It does not restart the host or run another inference. CPU activity is evidence
  of process work, not proof of token progress or a completion-time estimate.
- For access-denied errors on a NAS report file, run CHECK_REPORT_FOLDER.cmd
  under the same Windows account used to start the portal. It creates a separate
  test folder, checks creation/reopening/replacement/deletion and concurrent
  status updates, then reads up to 50 recent existing status files. Existing
  reviews are not changed. The result is saved in logs\storage-check.txt.
  This version coordinates status reads and writes and retries brief Windows
  sharing/access blocks. Persistent NAS permissions still need correction on
  the NAS for the account used by the host, including files and subfolders.
- Run CHECK_SETUP.cmd; it checks packages, real OCR, folder access and actually
  loads the model for a small local inference test.
- Read logs\portal.log and logs\ollama.log on the host.
- Keep the Windows network profile Private. Do not forward these ports on a
  router or expose the portal to the internet; it is for a trusted office LAN.
- Check the staff device is on the same LAN and the host address has not changed.
- For UNC shares, the Windows user running the portal must have write access.
- If the host restarted during a review, open that review and click Retry.
- Keep original PDFs and generated reports backed up using your office process.
- Only one host may operate on a report folder at a time.
- If Windows blocks a script downloaded in the ZIP, open the ZIP's Properties,
  choose Unblock if offered, and extract again. The scripts are unsigned.
  The launcher sets PowerShell policy for its process only, not system-wide.

TECHNICAL HANDOFF

The ZIP contains application source, prebuilt Windows Python/packages, English
OCR data, setup scripts and tests. The setup downloads a checksum-pinned
Ollama Windows release and its model. It is an executable CMD/PowerShell setup
package with a native Windows x64 Setup_LegalReview.exe launcher. The launcher
starts the included setup script; its C source and Windows manifest are included.
The EXE and scripts are unsigned. Python.exe is supplied within the package.
Windows installation, firewall and SMB sharing still require a run on the
actual Windows host; Mac tests cannot prove those platform-specific actions.

Optional tools\benchmark.py is for developer validation only. It uses OpenAI
only if explicitly run with --provider openai and an environment API key.
The office portal and Windows setup never read or require an OpenAI key.
No key or real client PDF is included in this handoff.

Component sources and licenses are described in THIRD_PARTY.md.
