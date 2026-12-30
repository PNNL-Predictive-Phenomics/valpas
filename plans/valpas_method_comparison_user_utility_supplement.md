# VaLPAS method comparison supplement: useful cross-omics evidence

## Current scope clarification — step 0

**Updated 2026-11-21. This clarification overrides compatibility, migration and release-language requirements elsewhere in this supplement**, including sections 3, 10 and S3 and the old-bundle test item. The comparison workspace is **one unreleased feature**. This supplement defines development scope only; it is not a second product/release, a backward-compatibility promise, or evidence of validated biological utility. Current persistence accepts **result schema 4 only** and **session/shortlist schema 2 only**; older result/session versions are rejected, with no migration or legacy payload projection. Input/manifest and profile schemas remain 1. Explicit lossless report-scope rebinding is not schema migration.

**Step 0 is implemented as integrated contracts, not S1–S3 completion.** It adds [`PresentationRoles`](../src/valpas/comparison/contracts.py:31), [`ProfileProvenance`](../src/valpas/comparison/contracts.py:53), [`PairDiagnosticPlan`](../src/valpas/comparison/contracts.py:91), [`BiologicalContext`](../src/valpas/comparison/contracts.py:176) and [`DecisionNotes`](../src/valpas/comparison/contracts.py:164), with binding validation, current-only persistence, bounded payload transport/metadata omission and scientific/content/scope identities. Pair plans persist explicit [`not_computed`](../src/valpas/comparison/report.py:173) status; no supplemental diagnostic execution is implied. S1 evidence-card composition, S2 omission/within-group/specificity/fidelity calculations, and S3 process summaries/revised captions and export workflow **remain pending**. Existing B1/B2 behavior is not evidence that these supplemental deliverables are complete.

See the [authoritative current API/schema contracts](../docs/COMPARISON_SCHEMA_V1.md#step-0-integrated-evidence-workspace-foundation), [saved-data workflow](../docs/COMPARISON_RELEASE_A.md) and [implementation status](METHOD_COMPARISON_IMPLEMENTATION_PLAN.md). This documentation update makes no fresh full-suite, browser, packaging or documentation-build validation claim; the parent integration task records validation separately. Historical handoffs and research evidence below remain historical, not acceptance evidence for step 0 or S1–S3. Paper-repository analysis links below are retained as external-checkout provenance and are not standalone-package files.

**Original handoff date:** 2026-11-20. The remaining text records supplemental development requirements, subject to the overriding clarification above.

**Parent:** [Within-dataset method comparison plan](valpas_method_comparison_development.md). The user reports that the parent workflow is now implemented in standalone VaLPAS. This supplement accepts that implementation as the starting point; it does not claim a fresh source-code audit. Work in the [standalone package](../../valpas/README.md), not the paper repository's vendored library.

## 1. Purpose and boundary

Separate two goals:

1. **Method research:** determine whether an AE can improve cross-omics association recovery over observed-profile baselines.
2. **User utility:** help a user inspect evidence, identify candidate proteins or processes worth following up, understand fragility, and record an informed decision—including abstention.

The second goal must not depend on achieving the first. The deliverable is an extension of the existing comparison workspace, not another ranking method or a replacement AE architecture.

A successful user workflow answers: **What is nominated? What observations support it? What changes under a transparent sensitivity check? What biological interpretation is warranted? What would resolve the remaining uncertainty?**

This document authorizes planning only. It does not request package implementation, training, inference, annotation downloads, or further paper analyses. Its acceptance criteria establish software behavior, not validated biological utility.

## 2. Evidence motivating the supplement

### E. coli

| Approach | Pathway Hit@10 across seeds | Implication for users |
| --- | --- | --- |
| Pearson | 62% | Strongest observed recovery in this comparison; not a calibrated probability for a pair. |
| Original AE latent | 22–49% | Zero cross-seed top-10 overlap; only 14–15 distinct nominated proteins across 114 queries. |
| Contrastive-off AE latent | 21–49% | Removing contrastive loss alone was insufficient. |
| Strict feature-only AE latent | 31–36% | Reconstruction and query specificity improved, but candidate stability remained weak. |
| Strict feature-only AE decoded | 36–41% | Cross-seed top-10 overlap improved to approximately 20–23%; still below Pearson in recovery. |
| Observed proteins × decoded metabolites | 41–44% | Overlap improved to approximately 50–52%, without restoring reference recovery. |
| Decoded proteins × observed metabolites | 42–46% | Modest recovery gains, not a demonstrated repair. |

Reference recovery uses 100 accepted compounds; stability and specificity use 114 queries. The latest decoded lists nominate 598–626 distinct proteins, with none universal. This repairs the extreme common-shortlist behavior, not the remaining association-utility deficit. Fixing one modality observed removes its seed variation mechanically; one-sided substitutions do not isolate a unique training cause or justify deployment of a hybrid method.

Sources: [original E. coli findings](../analysis/35_ecoli_multiomics_comparison/FINDINGS.md), [feature-only results](../analysis/52_ecoli_feature_only/hpc_return_20261120T214439Z/run/comparison/RESULTS.md), and [substitution results](../analysis/54_ecoli_profile_substitutions/results/RESULTS.md).

### Other cross-omics evidence

- In Y3K, improved reconstruction increased decoded ranking stability without consistently improving reference recovery. A direction-preserving auxiliary objective also failed its prespecified development criterion: [decoded results](../analysis/43_y3k_decoded_profiles/comparison/RESULTS.md), [directional intervention](../analysis/48_y3k_directional_reconstruction/comparison/RESULTS.md).
- In Yarrowia, Pearson Hit@10 was 7.1%, decoded AE 1.8–5.4%, and latent AE 0%; incomplete reference coverage and experimental structure further limit strong nomination claims: [results and limitations](../analysis/49_yarrowia_comparison/hpc_return_20261120T175921Z/comparison/RESULTS.md).

These datasets have different references and denominators; do not combine their percentages into a performance scale. A pathway hit means at least one supported nomination, not that every nominated pair is correct. Even E. coli Pearson's pathway-supported fraction was only 15.5%; unsupported pairs are nevertheless not established negatives. Pathway support and KO-inferred reaction support are not independent confirmation or direct-interaction truth.

**Design consequence:** expose measurement evidence, specificity, stability, and biological context as separate dimensions. Do not turn any one of them into a correctness score.

## 3. Delta from the implemented parent workflow

Do not rebuild functionality already specified and implemented. At development start, inspect only the relevant existing interfaces and extend them.

| Existing parent capability | Supplemental change |
| --- | --- |
| Method/configuration/run identities; native and common ranks | Add explicit baseline and exploratory output roles for presentation, without changing ranking or comparison cohorts. |
| Candidate union, observed profiles, masks, metadata overlays | Compose a candidate evidence card; distinguish zero replacement and saved reconstruction layers where available. |
| Covariance influence and selected-point omission preview | Add explicit single-observation and whole-group omission summaries for requested pairs only. |
| Per-feature between-group variation summaries | Add an optional pair-level within-group descriptive view with explicit estimand and eligibility. |
| Run recurrence and coverage | Surface recurrence next to candidates; add query-specificity summaries and optional saved-profile fidelity diagnostics. |
| Source-separated reference evidence | Add descriptive process-level context and chemical-identification provenance; no automatic enrichment tests. |
| Warnings, shortlist, notes, session export | Add structured evidence statuses and follow-up/abstention reasons without an aggregate confidence grade. |

All parent identity, completeness, pool, tie, mask, safety, offline-export, and nonmutation requirements remain in force unless explicitly extended below. Existing manifests and bundles must remain usable.

## 4. Baseline-first presentation, not automatic method selection

Add an explicit user-selected **baseline output** and optional **exploratory output roles**. Recommend an existing Pearson output as the initial observed-profile view for cross-omics examples, with Spearman as a sensitivity view when supplied. This is a documented starting convention, not a claim that Pearson is universally optimal.

- The core comparison union remains neutrally ordered as in the parent plan. Add a labeled baseline-ranked tab; never silently turn the union into an ensemble.
- Baseline role does not override score direction, native/common pool, completeness, preprocessing differences, or compatibility requirements.
- A missing baseline must be shown as absent. Do not calculate a full Pearson matrix as a side effect of loading the report, nor prevent inspection of otherwise valid saved outputs.
- Permit manual selection among multiple Pearson configurations; do not choose by reference recovery. Different preprocessing remains visible.
- Preserve signed values and declare absolute-value ranking where used. A negative association is not inhibition.
- Keep AE latent and decoded outputs separate because their score semantics differ. Identify seed and configuration; no best-seed choice or score averaging.
- Spearman agreement is sensitivity evidence, not independent validation. Method disagreement is not evidence of complementary biology by itself.

Retain the parent comparison entry point's minimum-input contract. This supplement does not require a new single-output reporting API. It also does not require multi-seed training merely to produce a report: if recurrence cannot be assessed from supplied outputs, report that fact.

## 5. Candidate evidence card

For each inspected query–candidate pair, combine existing information into one exportable view:

1. **Nomination:** native and active-pool rank, signed score and semantics, method/configuration/run, requested depth and pool size, score/rank availability.
2. **Measurements:** aligned observed profiles and paired scatterplot, units/transforms, joint observed count, missingness and measurement-status provenance.
3. **Experimental context:** available condition, strain, batch, subject/block, and perturbation-target metadata; absent or unknown metadata stays explicit.
4. **Sensitivity:** profile influence/omission summaries and method agreement, separately from AE run recurrence.
5. **Biological context:** source-specific pathway/reaction annotations, mapping ambiguity and chemical-identification evidence.
6. **Decision:** user-selected investigate, retain alternative, or abstain; rationale, outstanding uncertainty and proposed follow-up.

### Measurement and reconstruction layers

Extend the existing layer contract to distinguish raw, transformed, imputed, zero-replaced, and model-reconstructed values where that provenance is supplied. A numeric zero alone does not establish replacement, non-detection, or biological absence. If the original masks are unavailable, state that measurement status is unknown.

Saved reconstructed profiles may be supplied as optional layers bound to a specific output/configuration/run and exact observation/feature axes. Label whether they are fitted-condition, masked-cell, or genuinely held-out predictions; unknown prediction context remains unknown. No checkpoint loading or new inference is permitted.

Overlay observed and reconstructed profiles only with compatible units/transforms or an explicit display normalization applied to both and recorded. Never imply that unlike units are directly comparable. Preserve the original values in exports. For AE nominations, reconstructed profiles must not replace the observed-data panel; if observed values are unavailable, explain the limitation.

Optional fidelity summaries: signed profile cosine, centered profile correlation, and RMSE where scales permit it. Compute on the declared paired finite/observed cohort, with counts and exclusions. Zero norms, constant profiles, or incompatible units produce unavailable values with reasons. These are profile-retention diagnostics, not association validation, AE attribution, or held-out performance unless their supplied provenance supports that interpretation.

## 6. Bounded, experimental-design-aware sensitivity

### 6.1 Explicit extension of the no-scoring rule

The parent already allows observed-profile covariance/correlation diagnostics. This supplement extends that allowance to **pair-local descriptive recomputation under declared omissions or grouping**. It does not allow new full association matrices, updated candidate rankings, AE refits, AE attribution, or changes to saved scores.

Compute only for inspected/pinned pairs or an explicitly requested export set. Record selection scope and settings. Do not scan every pair or select favorable omission schemes. Interactive highlighting alone must not trigger a hidden analytical change.

### 6.2 Omission units and output

Offer two explicit modes:

- **Single-observation omission:** remove each eligible observation in turn. State that this is point influence, not independent-unit robustness when observations are correlated.
- **Whole-group omission:** remove all observations belonging to each selected experimental unit/group in turn. Require a user-selected metadata field and explain its role. A treatment, subject, and batch answer different questions; never infer exchangeability from their names.

Start from the jointly observed finite cohort. For grouping, use observations with known membership and report excluded unknown memberships; show the baseline correlation on that exact eligible cohort as well as its count. Recenter and recompute Pearson for each retained cohort. Require at least three paired observations and nonzero variance for a reported correlation, matching the parent omission rule; this is a numerical convention, not a sufficiency guarantee.

Export per omission: omitted unit, omitted/retained counts, baseline and retained correlation, change, sign transition, and status/reason. Define sign reversal as opposite nonzero signs; zero and undefined cases are separate. Summarize maximum absolute change, retained-correlation range, sign reversals, and evaluable/attempted omissions. Retain all attempted omissions, including undefined results.

No p-values, confidence intervals, recurrence probabilities, or automatic robustness pass thresholds are introduced. Pair-local changes do not establish rank stability; no rank is recomputed. For a nonlinear AE nomination they describe observed-profile sensitivity, not which observations caused its score.

### 6.3 Between- and within-group descriptions

Retain the parent's per-feature between-group variation summary. Optionally add a **pooled within-group correlation** by subtracting each feature's group mean on the joint observed cohort and correlating the residuals. Use only groups with at least two joint observations; report group counts, exclusions and the number of residual degrees of freedom. Require at least three eligible observations, at least two residual degrees of freedom, and nonzero residual variation; otherwise report unavailable.

This is an exploratory within-group association, not a fitted confounder-adjusted effect, causal estimate, or substitute for the saved score. Weight observations equally and state this policy; unequal group sizes consequently have unequal influence. Do not automatically remove treatment effects, since those may be the signal of interest. Provide the unadjusted eligible-cohort comparison alongside it.

Examples: E. coli users may inspect leave-one-knockdown influence; Yarrowia users may inspect treatment-group separation and within-treatment behavior. These examples motivate available views, not universal default grouping choices. Confounded or unknown designs may not permit a meaningful within-group interpretation.

## 7. Specificity and algorithmic variability

### Query-specificity summaries

For each output, pool and requested depth, report:

- Evaluable and excluded queries and actual list sizes.
- Number of distinct nominated candidates.
- Per-candidate nomination count, number of evaluable queries for which it was eligible/scorable, and resulting nomination fraction.
- Eligibility coverage across the query cohort, so a candidate eligible for one query cannot appear equivalent to a universally nominated candidate.

Call a candidate **universal** only if it is eligible/scorable and nominated for every query in the declared evaluable cohort. Keep requested and effective depths visible. Apply the parent's completeness rules; an uncertified truncated list cannot supply an invented top list. Differing per-query pools must remain visible.

Show these summaries alongside run recurrence, not combined with it. The same protein recurring across queries can reflect genuine broad biology, annotation popularity, or model collapse; frequency alone cannot distinguish these. Do not label an output collapsed solely from a new arbitrary threshold.

### Diagnostic statuses

Reuse existing recurrence denominators, expected runs, configuration grouping and unavailable reasons. Do not pool seeds from different configurations or describe a one-run result as stable. A deterministic Pearson output has no seed variability to assess, not perfect biological robustness.

Display optional saved fidelity diagnostics separately from recurrence and query specificity. Reconstruction accuracy, candidate diversity and seed recurrence cannot individually certify a useful association. Three seeds are descriptive algorithmic evidence, not biological replicates.

## 8. Biological and process context

Accept local annotations and retain evidence source/version, identifiers, direct versus inferred status, and mapping ambiguity. Do not acquire annotations remotely as part of report generation.

Add a descriptive process panel for an explicitly identified output's shortlist or the labeled display union:

- List pathways/processes represented by candidates, with supporting candidate IDs and counts.
- Disclose selected list, depth, pool, annotation coverage and whether the panel describes a single output or a union.
- Count a candidate once per process; do not multiply counts by duplicate evidence records, runs, aliases or peaks.
- Preserve source-specific links and distinguish shared pathway membership from direct curated reaction evidence and KO-inferred reaction support.
- Avoid labeling raw counts as enrichment, significance or corroboration from independent sources. Formal enrichment is deferred; a future implementation needs an appropriate measured/eligible background, identifier handling and multiple-testing policy.

For metabolite features, retain available identification provenance: measured feature identifier, proposed chemical identifier(s), mapping relationship, and supplied spectral/standard/retention-time evidence. Do not infer identification level from naming conventions. Ambiguous mappings remain alternatives, not multiple independent discoveries.

For unknown metabolites, use **functional-context hypothesis** language. Associated proteins or pathways do not identify a chemical structure. Suggest orthogonal follow-up—such as spectral or standard-based confirmation—only as a user-facing interpretation aid, not an automated validation claim.

## 9. Evidence status and abstention

Use independent, explainable statuses rather than an overall confidence number or traffic-light truth label:

| Dimension | Required representation |
| --- | --- |
| Measurement adequacy | Observed counts, missingness/mask availability, undefined/constant cases, optional user policy with recorded threshold. |
| Influence | Continuous omission metrics and evaluated units; not assessed or undefined where appropriate. |
| Method agreement | Existing ranks and overlaps with comparison pools; no vote-based endorsement. |
| AE recurrence | Nominations/evaluable/expected runs and configuration identity; not assessed when unavailable. |
| Reconstruction | Layer-specific fidelity and prediction context; unavailable values with reasons. |
| Biological context | Assessed support, unsupported, unassessed, unreachable or ambiguous, separately by evidence source. |
| User decision | Investigate, retain alternative, abstain, or not reviewed; distinguish user choice from computed validity flags. |

Block undefined numerical operations rather than fabricating ranks. Otherwise retain valid exploratory results even when evidence is weak. Clearly distinguish **cannot compute**, **not assessed**, and **user chose not to recommend**.

Permit a query-level decision of **no adequately supported recommendation**, with optional candidate-specific reasons. Lack of annotation alone must not force abstention or hide unannotated candidates. If users adopt operational filters, record their thresholds and excluded counts, retain unfiltered results, and never describe the filters as validated biological-confidence boundaries.

Extend shortlist notes with optional structured fields for the hypothesis, limiting evidence, plausible alternative explanation, and proposed follow-up. Examples include testing whether a response persists in an independent experiment or distinguishing shared treatment response from direct biochemical linkage. Do not generate claims of validated discovery from these notes.

## 10. Integration and export

Extend the existing comparison result, manifest, bundle, HTML and figure exports; do not create a parallel reporting framework. Settle names and versioning against the implemented package's conventions. Incompatible changes bump the single current schema version; older versions are rejected, not migrated (see the scope clarification above). Never silently reinterpret old fields or ignore unknown substantive settings.

Add optional contract sections for:

- Baseline/exploratory presentation roles and selection provenance.
- Reconstruction-layer bindings, prediction context, transforms and status masks.
- Grouping/omission settings, eligible cohorts, scope and computation-policy version.
- Specificity, fidelity, pair-local sensitivity and process-context tables.
- Evidence statuses and expanded decision notes.

New table keys must retain comparison, query/candidate, output/configuration/run where applicable, layer, pool, depth and diagnostic context. Export statuses/reasons and denominators alongside values. Numerical outputs must be reproducible from saved measurements and resolved settings without original checkpoints.

Preserve the existing offline report, complete machine-readable export, display-subset disclosure, safe escaping, privacy controls, session persistence and non-overwrite behavior. Store profiles once per layer, not once per pair. Report-size limits and tables-only export remain available. Metadata omission for sharing must disclose which diagnostic context is no longer included rather than silently relabeling it.

## 11. Minimal implementation sequence and acceptance

### S1. Compose the evidence workspace

Reuse existing ranks, profiles, references, recurrence and notes. Add presentation roles, the evidence card, measurement-status distinctions and explicit abstention states. Optional missing inputs must not break score-only comparisons.

**Accepted when:** a user can inspect a candidate and save investigate/alternative/abstain decisions with scope and rationale; neither presentation role nor annotation filtering changes rankings; a missing Pearson output is reported without triggering scoring.

### S2. Add bounded diagnostics

Add local omission/group descriptions, query specificity and optional saved-reconstruction fidelity. Reuse existing calculations where definitions match. No AE fitting, inference, checkpoints or full association rescoring.

**Accepted when:** hand-calculated fixtures match; undefined cases are explained; group/observation omissions have explicit cohorts; saved scores/ranks remain unchanged; single-run recurrence remains not assessed.

### S3. Add context and finish the export

Add descriptive process panels, chemical-identity provenance, revised captions, current-schema updates and portable exports. Include one small synthetic example covering a distributed association, a condition-dominated pair, seed-sensitive AE nominations, missing evidence and abstention. Do not claim these synthetic cases demonstrate biological utility.

**Accepted when:** the report and tables agree; evidence sources remain distinct; process counts do not masquerade as enrichment; unknown-feature context is not presented as chemical identification; current-schema bundles round-trip and older schema versions are rejected without migration.

### Focused test budget

Extend existing focused tests, rather than creating a separate review framework. Essential cases:

- Baseline role absent or explicitly selected; no ranking mutation or reference-based method selection.
- Reordered/missing axes; original versus imputed/zero-replaced masks; reconstructed layer with incompatible units or unknown prediction context.
- Exact single-point and group omissions, missing group labels, insufficient remaining observations, constant profiles, sign reversals and unchanged saved scores.
- Within-group residual calculation, singleton exclusions, unequal group counts and insufficient residual variation.
- Candidate concentration under unequal eligibility, small pools and incomplete lists; a one-query eligible candidate is not universal.
- Recurrence unavailable for one run; different configurations not merged.
- Duplicate annotations, ambiguous chemical mappings, unassessed versus unsupported evidence and union-versus-single-output process counts.
- Decision/session round-trip, safe rendering, rejection of older bundle/session schema versions and no training/inference/network/full-scoring calls.

One integrated synthetic report and one brief offline browser check are sufficient initially. Reuse the parent's performance infrastructure; do not add training benchmarks, parameter sweeps, repeated preflight checks or broad repository reviews. Rerun affected tests when fixing failures. Report unverified claims explicitly.

## 12. What remains deferred

- New AE objectives, architectures, fits or score-selection experiments.
- Full-matrix sensitivity scoring, automatic reranking, bootstrapped rank probabilities and leave-group-out AE retraining.
- Automatic confounder adjustment, significance testing and formal pathway enrichment.
- Ensembles, best-seed/method selection, confidence calibration or candidate correctness probabilities.
- Chemical identification, causal inference, automatic validation or claims of direct interaction from association.
- Mandatory multi-seed runs and repeated validation work for ordinary report generation.

After this supplement is implemented, a separate, bounded evaluation can test whether reports help users choose reproducible, testable candidates/processes and recognize when to abstain. Retrospectively selected examples illustrate behavior but do not establish prospective utility. AE-specific incremental value remains a separate research question.

**Final success criterion:** the user receives an inspectable evidence package, can distinguish observed association from model behavior and annotation context, can identify the limits of a nomination, and can export a reproducible follow-up or abstention decision without being led to believe that a ranking is a validated biological result.
