# Research loop and human approvals

Step 5 design for review. The [Phase 1 objectives](PHASE1.md#1-what-counts-as-success), [role map](PHASE1.md#3-roles-and-permissions) and [handoff protocol](HANDOFFS.md) define the inputs, responsibilities and outputs used here.

## 1. Freeze the baseline and ground truth

Use one frozen COLMAP-based reconstruction pipeline as the primary comparison for every candidate. The baseline consists of COLMAP poses and stereo depth, an Open3D measurement mesh and the separately scored gsplat render. Save its configuration, outputs and scores once per benchmark capture. Use independent physical distances as the geometry ground truth and held-out video frames as the visual reference. Score the baseline and every candidate against those same references. The COLMAP mesh itself can contain errors or gaps, especially on glass.

1. Draft the pilot capture and evaluation plan. Identify the video split, visible scale reference, endpoint correspondence and repeated physical measurements. Freeze the requested point pairs, geometry coverage rules, visual fidelity criteria and scorer version. Keep reference distances in the scorer. Keep the independent confirmation capture separate from trial feedback.
2. Submit one pilot approval that covers the benchmark version, approved data handling and the local execution envelope. Include allowed inputs, hardware, maximum run duration, run count and overall stop condition. The coordinator can then schedule eligible local trials within that envelope.
3. After approval, verify the environment can produce a dense stereo result and run a small fixture through split, poses, scale, mesh, measurement and rendering. Record what could pass through the pipeline. A fixture failure blocks the vehicle baseline until its cause is resolved. A side-arc vehicle run can diagnose trim, paint and glass while the full walkaround remains the baseline for end-to-end comparison.
4. Run the approved baseline on the pilot. Record camera and stage completion, scale source, output mesh, held-out renders, distance errors and unsupported surfaces. Pin its revision, inputs and results. Reuse those results on repeat trials. On a newly approved capture, run the same frozen recipe once on that input. If only scoring changes, reuse artifacts where compatible and rescore both methods under the same approved benchmark version.

## 2. Run one controlled comparison

|Stage|Owner|Exit condition|
|---|---|---|
|Propose|Opus and Astra|One proposed change with evidence, expected geometry or visual effect, baseline, falsifier and resource estimate.|
|Review|Independent hypothesis reviewer|Approve for implementation, return for revision or evidence, or reject. Approval identifies the exact proposal version.|
|Implement and verify|Lead engineer and independent verifier|The integrated patch matches the proposal and passes relevant offline fixtures. The verifier records the revision and confirms the benchmark remains frozen.|
|Admit|Coordinator|Approved proposal and verified revision match. Dataset, benchmark, configuration and resources fit the approved plan. Any required human decision and cloud reservation are on record.|
|Run|Runner|Execute the pinned revision and inputs once. Record exit status, artifacts and actual resource use. Send an execution failure to diagnosis.|
|Score|Geometry and visual evaluators|Produce separate reports from the same run manifest. Keep endpoint and scoring rules fixed. Record missing checks and identify any unavailable report.|
|Decide|Coordinator, using evaluator and diagnosis records|Record supported, falsified, inconclusive, or invalid. Route a supported candidate to confirmation if warranted. Archive results and reasons regardless of outcome.|

Before a run, link the existing frozen baseline run and pin the candidate revision, dataset and split, scale procedure, benchmark and scoring version, runtime limits and expected result. Hold inputs and settings constant except for the approved intervention and its necessary downstream effects. If the intervention changes pose estimation, resulting poses may differ. Held-out pose localization and scoring must still follow the same procedure. If a change builds on an earlier candidate, show both the comparison to that immediate parent and the comparison to the original COLMAP-based baseline.

### Read results against the predeclared criteria

- Geometry reports signed and absolute errors, the fraction of **all requested checks within 25 mm**, and valid coverage overall and by surface. A missing measurement cannot pass. Flag unsupported endpoints. Report the full denominators so a trial cannot benefit by dropping glass or other hard surfaces.
- Appearance uses matched held-out frames, frozen metrics and detail review. Record visible damage that was missed, distorted or invented. Mark detail unresolved in the source as unassessable.
- A geometry intervention must meet its predicted improvement and the frozen coverage and visual guardrails. An appearance intervention must meet its visual prediction and keep geometry within the approved guardrails. Among geometry-qualified candidates, use the approved visual criteria to compare appearance. Any guardrails and minimum improvements are set in the benchmark or approved trial before outcomes are seen.
- **Supported** means the preregistered prediction and guardrails pass. **Falsified** means a valid run shows the prediction failed. **Inconclusive** means valid evidence is insufficient, such as overlapping expected variation or too few usable checks for the stated claim. **Invalid** means an execution or measurement defect prevents a fair comparison. Keep these outcomes distinct in memory.

## 3. Diagnose and stop

Trace a failure through capture, pose, scale, raw depth, fusion, mesh or appearance. Identify the earliest stage supported by evidence. Link the relevant outputs and record what would disprove the diagnosis.

|Finding|Disposition|
|---|---|
|Reproduced defect with a deterministic fix|The lead supplies a minimal fixture that fails before the fix and passes afterward. The independent verifier checks the causal link and confirms the scientific comparison stays the same. The coordinator may admit one repair run under the existing authorization if it covers the revised code and remaining resources.|
|Scientific explanation remains uncertain|Archive the diagnosis. Send a distinct claim with a control and falsifier through hypothesis review if there is a substantive next test.|
|Valid trial misses its prediction or guardrails|Record the negative result and close the trial. Any new change begins as a separate proposal.|
|Insufficient evidence or unexplained failure|Preserve artifacts and close as inconclusive or invalid, as appropriate. An out-of-budget run, missing logs or timeout alone supplies no evidence for a repair.|

Link a repair to the original trial and preserve both manifests. Count the one repair allowance across the trial lineage, even if the patch or run ID changes. A failed repair closes that lineage. Any extra compute or data access is subject to the same approvals as an initial run. Pause scheduling when the approved envelope is exhausted or a required scoring, access or cost control cannot be verified.

## 4. Human decision points

|Decision|When the coordinator pauses|What the approval record must identify|
|---|---|---|
|Initial capture, benchmark and local pilot|Before running the pilot|Benchmark version, allowed inputs and handling, accepted criteria, local resource and run limits, and stop condition.|
|Benchmark or pilot envelope change|Before changing splits, thresholds, scorer, capture scope or resource limits|What changed and the new version or scope. Compare baseline and candidates on the same approved benchmark version. Preserve previous results.|
|External upload|Before disclosing private footage, frames, reference measurements or other private research inputs to a service outside their approved handling scope|Data, destination and purpose. This includes sending private material to a model provider if the pilot approval did not already cover that data and destination.|
|Paid Modal batch|Before submitting any covered paid job|Named run or bounded batch, maximum approved spend, runtime and scope. The dispatcher also verifies the monthly $30 ceiling and the internal ceiling, reserves the worst-case charge, and reconciles usage.|
|Candidate promotion|After a supported trial is reproduced or confirmed under the approved protocol|Candidate revision, fixed baseline comparison, benchmark version, limitations and any confirmation evidence. A promoted method can become the starting point for later trials. The frozen COLMAP comparator stays in every report. Claims about generalization require the separate untouched capture.|

Within a valid pilot envelope, the coordinator may route independently approved local trials and eligible repairs without asking for approval on each run. A coordinator or reviewer cannot grant a human approval. Record the decision, approver, scope and bounds in shared memory and link it from the run manifest.

## Example disposition

For the proposed glass-match weighting experiment, freeze the baseline camera pipeline and compare it with the weighting change. Check pose health, the fraction of requested glass measurements within 25 mm, coverage for glass and the rest of the vehicle, and held-out appearance. If the trial fails because a fixture verifies that mask coordinates were mapped to the wrong resolution, the lead can fix the mapping and request the one verified repair. If the mask mapping is correct and window coverage still falls, close the trial against its guardrail. A theory about which reflections confuse matching can become a new reviewed experiment.
