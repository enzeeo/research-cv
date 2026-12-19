# Measuring a car from one walkaround

Draft for human review · [Shared memory](../memory/README.md)

## 1. What counts as success

For preliminary vehicle insurance inspection, target at most 25 mm absolute error per tested straight-line distance between any two exterior surface points. This is a [provisional research target](../memory/decisions/001-inspection.md), not a validated insurance standard. Flag unsupported points instead of inventing geometry. Produce a scaled exterior mesh with selectable surface points, uncertainty or missing-surface flags, and a view-dependent render. A convincing reflection is insufficient evidence for a surface location. Treat glass as an exterior boundary and exclude visible cabin points from exterior measurements.

Pilot on one stationary car. Capture a continuous orbit with overlapping views, a visible scale reference and independent physical measurements with photos of the endpoints. Set scale once from a rigid known-length marker beside the car or an independently known dimension with identifiable endpoints in the video. Record the source and exclude that distance from evaluation. Keep check distances hidden from reconstruction and tuning. Repeat physical measurements to estimate reference uncertainty.

|Question|Protocol|
|---|---|
|Can we measure it?|Compare straight-line distances between independently sampled point pairs as well as predefined landmarks on the mesh and the car. Report each signed error, median and maximum absolute error in mm, relative error and valid count over all requested checks. Report the fraction within 25 mm over all requested checks. Missing endpoints count against coverage and cannot pass.|
|Where does it fail?|Separate painted panels, glass and trim. Include local checks across panels and windows as well as wheelbase and overall dimensions. With a registered reference scan add bidirectional surface distances and coverage within tolerance using rigid alignment only. Without one, limit claims to checked distances.|
|Does it look right?|Reserve short contiguous arcs with buffer frames before fitting. Freeze evaluation poses independently of candidate appearance fitting. Compare matched views on fixed car crops using LPIPS, SSIM and PSNR. Show paired frames, silhouettes and error maps for glass and paint. Inspect highlights in motion. Compare close crops of the same car for panel gaps, trim, wheels, lights and visible damage. Record missing, distorted or invented scratches and dents separately so a high overall score cannot hide them. Mark details unresolved in the source as unassessable.|

Freeze minimum coverage and acceptable visual regression with the human before ranking. Prioritize geometry. Reject gains obtained by dropping difficult checks. Compare appearance among geometry-qualified runs. Keep a separate untouched capture for final confirmation before claiming generalization.

## 2. Reference survey

Codex completed the [eight-repository code and license review](../memory/sources/20261219T100435Z-codex-phase1-references.md). The record pins revisions and distinguishes the proposed baseline from approved inspection requirements. No experiments ran.

**Fixed comparison baseline.** Split video before fitting. Estimate training cameras with COLMAP, localize held-out frames against the frozen map and apply one independent scale. Use consistent stereo depths and an open, support-checked Open3D mesh for straight-line measurements. Train native gsplat 1.5.3 separately with fixed cameras for held-out appearance. The local gsplat checkout is 1.6.0. Use an explicit camera adapter and split manifest. Save the baseline once per benchmark capture and reuse it in every trial. Score both baseline and candidate against independent physical distances and held-out video frames.

**First dependency.** The existing environment checks CPU COLMAP and Gaussian rasterization. A CUDA-enabled COLMAP build for dense stereo and an end-to-end fixture check are still needed. After approval, trace trim, glossy door and window endpoints through pose, scale, raw depth, fusion and mesh on one side arc. Count unsupported requests throughout. The benchmark designer should define endpoint correspondence, coverage and visual thresholds before ranking.

## 3. Roles and permissions

The role structure, model preferences and execution limits are approved for Phase 1. A role owns a specific artifact. Sessions can start on demand. Resolve Sol, Astra, Luna, Terra, Opus, Sonnet and Haiku to the model IDs available in the chosen runner before activating a role. Use the stated fallback if supported. Surface unavailable models or effort settings before dispatch and record the actual model ID and effort in each handoff.

Only Codex can search the web or fetch any URL. This includes PDFs, repository clones, dependencies and model weights. The web scout uses public search and fetch tools in a separate session with zero workspace mounts. The coordinator sends a standalone brief as prompt text containing the public research question, keywords and any public URLs needed. The scout has no workspace files, memory access, prior project chat, host shell or credentials. It returns source records and requests to stage selected public artifacts through the fetch broker. The broker hands artifacts to a trusted local importer, which writes to approved staging directories. The coordinator publishes discovery notes to memory. Claude workers receive staged inputs and route missing material to Codex through a memory handoff. The host's model provider connection is separate from worker tools.

Local workers read only staged inputs for their assignment and write only to their assigned output directory under Research. Local worker tools run offline. The coordinator publishes validated handoffs. The trusted dispatcher enforces access and spend. Workers receive neither host credentials nor the Docker socket.

|Owner|Model preference and effort|Owns|Restrictions|
|---|---|---|---|
|Coordinator|Codex Sol, medium|Queue, assignments, eligibility checks and memory index|Cannot self-approve spend, edit findings or alter the benchmark. Only the trusted dispatcher can submit approved cloud jobs.|
|Web scout and acquirer|Codex Luna, medium. Terra, medium fallback.|Public source queue and retrieval requests. Records URLs, provenance and revisions where available.|Standalone prompt only. No workspace access, host shell, private data in queries, downloaded code execution or hypothesis approval.|
|Paper analyst|Claude Sonnet, high|Page-cited evidence notes on staged papers covering methods, assumptions, results and limitations.|Local files only. Request missing text, supplements or citations from Codex. No hypothesis approval or experiment changes.|
|Repository analyst|Claude Sonnet, high|Commit-cited implementation, license and reuse notes from pinned code.|Read-only staged snapshots. No edits or execution of reference code. Route retrieval to Codex.|
|Hypothesis co-authors|Claude Opus, high and Codex Astra, high|Independent drafts, cross-critiques and one submitted proposal. Opus owns the final synthesis.|Local evidence and bounded exchanges only. No code edits, experiment launches, sealed checks or self-approval.|
|Hypothesis reviewer|Codex Sol, high in a fresh session for Opus and Astra proposals. Astra, high is available when Astra had no authoring role.|Independent decision to approve, return or reject a proposal for a local trial.|Reviewer cannot be a co-author or receive the authors' private drafting context. Cannot rewrite proposal, authorize spend or change scoring. Route literature gaps to scout.|
|Benchmark designer|Codex Sol, high|Capture protocol, splits, scorer and acceptance rules.|Write a separate benchmark revision for human approval. No retroactive changes to a scored trial or candidate implementation edits in the same trial.|
|Capture and reference owner|Human|Car footage, scale reference, physical measurements, endpoint photos and measurement uncertainty.|Stage reference answers for the scorer only. Keep them out of candidate inputs.|
|Lead engineer|Codex Sol, high. Claude Opus, high is the local-only alternative.|Implementation plan, delegated tasks, integration, tests and final patch.|Candidate code and tests only. Use staged dependencies and public fixtures. No edits to scorer, splits or labels, sealed answers, web access or cloud dispatch.|
|Coding worker|Codex Terra, low for routine edits or Luna, medium for substantial changes. Claude Haiku, low or Sonnet, medium for a Claude lead.|One scoped patch and relevant offline test results.|Own isolated writable paths only. No further delegation, web access, shared branch merges, sealed answers or cloud dispatch.|
|Implementation verifier|Claude Sonnet, high|Independent findings on the patch and on causal fixes for retries.|Read staged diff, spec and fixture results. May run permitted offline tests. Independent of the lead and workers. No candidate edits, scoring changes or retry dispatch.|
|Runner|Deterministic script|Approved revision and configuration, raw artifacts, run manifest and exit status.|Use staged inputs and configured resource limits. No tuning, downloads or automatic retries. Modal submission goes through the trusted dispatch path.|
|Geometry evaluator|Frozen scorer with Codex Luna, medium for interpretation|25 mm pass rate, coverage, errors by surface and invalid measurement flags.|Only the scoring environment receives sealed reference distances. No scorer edits during a trial or disclosure of sealed answers.|
|Visual evaluator|Claude Sonnet, high with staged image inputs, if enabled|Matched-frame inspection of appearance, missing detail and visible damage. A frozen scorer produces image metrics.|Use approved local frames and renders. No URL images, shared split changes, metric edits or candidate changes. Escalate ambiguous damage for human review.|
|Diagnostician|Codex Sol, high|Causal report across poses, scale, raw depth, fusion, mesh and appearance.|Read staged outputs and run bounded offline checks on permitted fixtures. No candidate edits, sealed answers or unilateral retries.|
|Approval owner|Human|Approval of benchmark changes, paid work, external uploads and candidate promotion.|Record approval scope and any limits in memory before dispatch.|

### Session boundaries

For literature discovery, use the [paper scout](LIVE_WORKERS.md#verify-the-providers-and-search). Search arXiv and Hugging Face Papers by default. Specify CVPR, ICCV or WACV and a year for CVF Open Access proceedings. Keep the source type with each result. A preprint or listing alone does not establish peer review. Do not broaden failed searches to unrestricted web results. This discovery policy does not authorize downloads.

- Keep the web scout separate from every workspace role. The local acquisition record links the public URL and staged file. The analyst links its evidence notes to that record. Paper and repository analysis may share one offline Sonnet session for a small pilot, with distinct records.
- Give synthesis, hypothesis review, engineering, verification and evaluation fresh contexts for each trial. Hypothesis review can read the proposal and linked evidence. Engineering gets the approved spec and public fixtures. Evaluation gets frozen settings and outputs, with candidate labels hidden where practical and sealed checks restricted to scoring. Keep hypothesis review independent from authorship and implementation verification independent from engineering.
- Let the geometry and visual evaluators work from the same run manifest with separate outputs. The diagnostician reads both reports after scoring and can run bounded diagnostic checks on permitted fixtures. The engineer owns any candidate patch proposed as a result.
- The coordinator starts the next task when the required artifacts exist. A literature question routes back to scouting. A known defect routes through engineer, verifier and runner. A changed research claim goes through hypothesis review again.

### Bounded co-author discussion

1. The coordinator gives Opus and Astra the same staged evidence and a single research question. Each writes one independent draft with a mechanism, prediction, baseline comparison and falsifier.
2. The coordinator exchanges the drafts. Each author writes one critique with objections and suggested improvements.
3. Astra submits a final recommendation. Opus uses both drafts, both critiques and that recommendation to submit one proposal. Record unresolved disagreements and link all six artifacts. The independent reviewer can request evidence, return the proposal, approve it or close it.

The coordinator sets a 30–60 minute wall-clock limit per proposal before dispatch, with 45 minutes as the default. The discussion ends after submission, six author responses, or expiry of the time limit, whichever comes first. The coordinator owns the turn order. Authors cannot reopen the exchange or trigger each other directly. If the cap is hit before synthesis, publish the partial work with its blocker. A revision begins only from a new, bounded assignment from the coordinator.

### Bounded implementation delegation

One lead owns the patch and can request coding workers through the dispatcher. Use one delegation level, at most two workers concurrently, at most three total per patch and a 30-minute delegation window. Each task includes an approved scope, file list, fixture and expected patch or test output. Only parallelize edits with disjoint ownership. Give each worker an isolated copy or worktree with scoped write access and no network. Worker slots count at dispatch, including failed slots.

The lead reviews the returned diffs, resolves integration issues, runs the relevant offline tests and submits one changeset with worker IDs and test results. At the cap, the lead integrates usable work and records any unfinished tasks. The independent verifier checks the combined patch. Use direct implementation for small changes. Confirm model availability and relative usage cost in the actual runner before selecting a worker tier.

Use `sources/` for discovery queues and evidence notes, `hypotheses/` for proposals, `reviews/` for independent decisions, `runs/` for manifests, `evaluations/` for geometry, visual and causal reports, and `decisions/` for human approvals. Link every artifact to its input records and next owner.

## 4. Communication and expected outputs

The [handoff protocol](HANDOFFS.md) defines assignment and return records, inputs and outputs for each role, Herdr session routing and coordinator stop rules. Agents use the [shared record template](../memory/template.md). The [side-window walkthrough](examples/side-window-handoff.md) traces a mock proposal from the isolated scout through analysis, synthesis and independent review. Runtime isolation and routing still need verification when the dispatcher is wired.

## 5. Research loop and approvals

The [research loop](RESEARCH_LOOP.md) defines how to establish a fixed baseline, run controlled comparisons, classify outcomes and admit a single verified repair. It also defines approval scope for the initial pilot, changes to the benchmark or local limits, external uploads, paid Modal batches and candidate promotion. The first proposed candidate downweights inconsistent window matches during pose estimation. Its novelty and feasibility still need independent review.

## 6. Isolation and cost

Keep Research persistent on the host. Existing [Compose](compose.yaml) runs non-root, offline with no mounts and all GPUs exposed. Proposed workers get only staged read-only inputs and a fresh writable output directory under Research. Drop capabilities, deny privilege escalation, use a read-only root with temporary scratch and expose no host home, Docker socket or credentials. Validate paths and reject escaping links. Test denied reads, writes and network access before enabling automation.

### Local compute budget

Limit research jobs to at most 80% of host logical CPUs and usable physical RAM in aggregate. Round CPU slots down to whole threads and RAM down to whole MiB. Use the lower limit if the Docker engine exposes fewer resources or the approved pilot calls for tighter limits. Keep the proposed one heavy local run at a time and 15-minute pilot run limit. Any concurrent helpers must fit within the remaining budget. These are workload limits. Docker Desktop and Windows have their own overhead.

|Resource|Measured host capacity|Planned limit and enforcement|
|---|---|---|
|CPU|12 logical CPUs|9 logical CPUs. Set a Docker CPU quota, restrict CPU affinity within the engine and cap the numerical libraries and pipeline tools' thread pools.|
|System RAM|15.92 GiB usable|13,037 MiB total across research workers, about 12.73 GiB. Set hard container memory limits and prevent added container swap allowance.|
|GPU|One NVIDIA GeForce RTX 2070 with 8,192 MiB VRAM|Expose only the selected device to one approved GPU worker. Leave other workers without GPU access. Aim to keep total device VRAM usage at or below 6,553 MiB, about 6.4 GiB, and sustained GPU utilization around or below 80%.|

Docker enforces CPU and RAM limits and selects GPU devices. It has no standard Compose setting for an instantaneous 80% GPU utilization cap or a whole-device VRAM quota. The GPU targets are operating limits to verify on real stages. Start with small workloads, measure host GPU usage, and use chunking and pacing where the workload supports it. Use a rolling utilization average and leave headroom for other applications and driver allocations before dispatch. For gsplat, configure a PyTorch allocator limit below the available GPU budget. That limit covers PyTorch's allocations and does not cover all CUDA allocations or COLMAP. If a workload cannot meet the targets reliably, record the limitation and use a smaller or CPU-only stage where feasible. A strict instantaneous GPU ceiling would require a separately verified enforcement mechanism.

The [synthetic smoke probes](README.md#local-sandbox-smoke-test) passed using a dedicated Docker launch profile. They verified the effective CPU, affinity, memory and swap limits, local container isolation, and single-GPU access for gsplat. Before a vehicle pilot, apply the same profile to the experiment dispatcher and profile GPU usage on actual reconstruction stages. Keep the runner's resource report with each run.

References for implementation are [Docker resource constraints](https://docs.docker.com/engine/containers/resource_constraints/), [Compose GPU device selection](https://docs.docker.com/compose/how-tos/gpu-support/) and [PyTorch allocator limits](https://docs.pytorch.org/docs/stable/generated/torch.cuda.memory.set_per_process_memory_fraction.html).

Run local agent tools inside these boundaries and block their network access. Broker model calls separately from the Codex web scout's public search and retrieval tools. Verify that the scout cannot read workspace files, memory, prior chat, or credentials, including through tool configuration. Treat downloaded content as untrusted. The host coordinator validates outputs and requests approved cloud execution through the trusted dispatcher.

Modal disabled by default. Require a verified $30 [Workspace budget](https://modal.com/docs/guide/budgets) before credits and a stricter $25 internal ceiling. Track both calendar month and billing cycle. Include other workspace activity. Before dispatch atomically reserve the worst-case charge including startup, CPU, GPU, memory, storage and transfers. Deny unknown bounds, stale billing, concurrent jobs or any projected overrun. Reconcile actual usage before releasing reservations. Record job ID, rates, times, reservation, actual and remaining balance in a coordinator-only ledger. Stop if charges cannot be bounded. No agent may raise limits.

