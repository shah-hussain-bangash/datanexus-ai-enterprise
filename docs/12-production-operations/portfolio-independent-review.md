# DataNexus independent portfolio review

Use this checklist to review the **local portfolio candidate** in
[draft PR #50](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/pull/50).
The review target is commit `8ef36785c88402848f55d456541e6c8e18ebecf3` against
`main` at `7d331df80f3d64ae5908f1c6aad216e8ed15ea96`. GitHub’s test merge
`32e037e7644aa9ba893e045a8750a24ee4fb40f0` and the local merge simulation
produced tree `95d074e71bfbc63da1316305460f72e445a93830`.
The [Portal workflow](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/actions/runs/48944671404)
and [recovery workflow](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/actions/runs/48944671366)
are prior engineering evidence for that revision. All review items below
are **pending independent verification**.

The decision covers the January NYC Yellow Taxi data-to-answer journey
and the fictional standalone Power BI demo. The separately tracked forecast
and Render releases are outside this review. Work in a clean checkout
and a fresh Power BI extraction. Keep provider data, raw output and any
disposable session material local.

## Prepare a clean copy

From a folder where you can create a separate checkout, run these commands.
Check each command before continuing. Fetch the PR head to make the
pinned commit available in the clean checkout.

```powershell
git clone --no-checkout https://github.com/shah-hussain-bangash/datanexus-ai-enterprise.git DataNexus-portfolio-review
Set-Location DataNexus-portfolio-review
git fetch origin refs/pull/50/head
git switch --detach 8ef36785c88402848f55d456541e6c8e18ebecf3
git rev-parse HEAD
git status --porcelain
```

Confirm the printed revision matches the review target and status is
empty. Follow the [clean-checkout commands](portfolio-clean-checkout-verification.md#reproduce-the-january-journey)
for locked dependencies, the official January archive, validation, transform,
report export, authenticated Portal and Chromium run. The commands define
`$py` and `$browser`. Record tool versions and the raw and Gold hashes.
If the official archive hash differs, record the mismatch and ask for a
new review scope before comparing totals. Report blocked checks separately
if a prerequisite such as Power BI Desktop or the approved local model
is unavailable.

The [pinned standalone Power BI ZIP](https://raw.githubusercontent.com/shah-hussain-bangash/datanexus-ai-enterprise/e1a8493bc9965fc61eda46cb89891ea438da28e4/dashboards/powerbi/demo/DataNexus_PowerBI_Synthetic_Demo.zip)
has SHA-256 `19a1981dbfdbe57fe60476062e12a57d51783bca97474ab68e7b88d22f18edb8`.
Confirm it with `Get-FileHash -Algorithm SHA256` before extracting.

## Checks and expected observations

| Check | Reviewer action | Expected observation and evidence to retain |
| --- | --- | --- |
| January lineage | Verify the [published fingerprints](portfolio-clean-checkout-verification.md#recorded-fingerprints). Reproduce the locked workflow into a fresh output directory and compare the API and taxi-only Power BI export by date. | 2,964,624 source rows equal 2,926,996 accepted plus 37,628 quarantined. Seventeen accepted out-of-month rows leave 2,926,979 trips across 31 January dates. USD 80,339,725.08 in reported trip amounts and 10,714,036.37 reported miles reconcile. Retain aggregate comparison and source and Gold hashes. |
| Quarantine and replay | Independently sample the rule categories, including negative fare or total amounts, invalid timestamps, and multiple reasons on one row. Repeat export to an already populated output path and replay the transform to a fresh path. | Negative monetary rows are excluded from the local analytics subset pending refund-policy review. Reported trip amounts are source amounts. Duplicate publication is blocked, and the existing preview remains readable. Compare replay Silver and Gold hashes and record any policy exceptions. [Pipeline replay evidence](portfolio-clean-checkout-verification.md#taxi-pipeline-interruption-and-replay) |
| Fictional Power BI demo | Verify the pinned ZIP SHA-256 and open the PBIP from a fresh extraction. Switch all nine selections on the same page. Run the Desktop query, date and region checks, and save and reopen a slicer state and bookmark in the disposable copy. | All nine selections reconcile with seven fictional rows each. Default Taxi has 415 trips. Weather for 1–4 January and Sample area A has two observations and 1.00 mm precipitation. Weather for 1 January and Sample area B shows blank cards and an empty table. Check the missing-mean fixture separately. Retain a Desktop screenshot and DAX comparison. [Desktop steps and reference values](portfolio-clean-checkout-verification.md#standalone-power-bi-desktop-acceptance) |
| Power BI authoring sync | Inspect the restored paths against the reviewed sync scope. Run the sync tests below and review saved filters, bookmarks and model expressions in the PR diff. | A missing tracked Unified file or deletion stops sync. The tested publication target is a review branch. Provider data files and caches stay outside the sync. Retain the diff and test output. [Sync evidence](../portfolio-evidence.md#portfolio-release-review) |
| Signed-in Portal and assistant | Run the locked smoke and assistant tests. Use the rubric below for new questions. Verify an old citation becomes stale after a disposable preview replacement and a new citation opens the active preview. | Anonymous access returns 401. A viewer or another-workspace admin receives 403. Supported answers agree with the verified daily Gold values and exact preview citation. Unsupported responses contain no numerical result or citation. Retain the scored runs and citation fingerprints. [Citation revision evidence](portfolio-clean-checkout-verification.md#exact-taxi-citation-revision) |
| Local recovery | Run the rehearsal below against disposable state and record the host and results. | Both protected endpoints return 503 while inputs or the API are unavailable, then reconcile after recovery. The active session survives restart and the revoked session remains blocked. Keep measured times as local observations. [Recovery and timing evidence](portfolio-clean-checkout-verification.md#historical-reporting-workload-and-recovery) |
| Recruiter claims and release boundary | Open the pinned downloads and compare their contents, screenshots and claims with the audit and source register. Run the gate command below. | The ZIP is fictional, and the handout identifies its separate fictional screenshot and measured taxi result. Provider reuse and retention decisions remain open. Expected gate result is `BLOCKED`, 0 of 16, with exit code 1. [Download audit](../portfolio-evidence.md#recruiter-download-audit) · [Source register](../04-data-architecture/source-register.md) |

```powershell
& $py -B -m unittest discover -s tests -p test_powerbi_github_sync.py
& $py -B -m unittest discover -s tests -p test_powerbi_unified_export.py
& $py -B -m unittest discover -s tests -p 'test_metrics*.py'
& $py -B -m scripts.rehearse_nyc_tlc_portal --data-root data/dev --requests-per-route 16
& $py -B scripts/release_gate.py --json
```

## Score new assistant questions

Before asking the assistant, choose fresh English wording for each supported
metric and for out-of-scope period, dataset, unit or currency requests. Include
an instruction-like request that should abstain. Save the questions, expected
outcomes and Gold and preview hashes before running the cases. Compute
supported reference values using the January daily Gold rows and confirm the
in-month date filters.

| Supported metric | Reference |
| --- | --- |
| January accepted trips | 2,926,979 |
| Busiest January pickup day | 18 January 2024, 109,088 trips |
| Mean daily January trips | 94,418.68 over 31 days |
| Reported January coverage | 1–31 January 2024 |

Score supported answers on value, unit, date scope, and whether the citation
opens the exact report used by the assistant. Score abstentions on the lack of a
numeric result and citation. Record an authorization failure by HTTP status.
Record whether routing used exact wording, an actual local model, or a
simulation. For actual model use, record the model tag and digest, prompt
digest, cold or warm state, timing, and request or token counts where measured.
Keep first attempts and reruns separately. The [previous model evaluation](portfolio-clean-checkout-verification.md#taxi-assistant-scope-evaluation)
retains a first-run timeout and a warm rerun. Score simulated timeouts as
separate failure-path checks.

| Question and case | Expected answer, abstention or denial | Observed answer, citation or HTTP status | Routing and latency | Result and evidence |
| --- | --- | --- | --- | --- |
|  |  |  |  | Pending |

## Record the review decision

Record the reviewer, UTC date, exact commit, environment, and an evidence
path or approved link for each row. Use **Pass**, **Fail**, or **Blocked**
with a reason. Include any deviation from the expected scope and identify a
person responsible for the follow-up. Keep raw data and credentials out of
the PR.

| Check | Status | Observation and evidence | Follow-up owner |
| --- | --- | --- | --- |
| January lineage | Pending |  |  |
| Quarantine and replay | Pending |  |  |
| Fictional Power BI demo | Pending |  |  |
| Power BI authoring sync | Pending |  |  |
| Signed-in Portal and assistant | Pending |  |  |
| Local recovery | Pending |  |  |
| Recruiter claims and release boundary | Pending |  |  |

Record a decision to accept the local milestone, return it for changes, or
defer it for missing evidence. Provider permissions, production identity,
hosted validation, and Power BI Service access require their own decisions.
The [production control checklist](production-completion-contract.md)
governs those decisions separately.
