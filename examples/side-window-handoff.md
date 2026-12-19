# Side-window hypothesis handoff walkthrough

All IDs, findings and decisions below are mock records for checking the design. No web fetch, agent session, code change or experiment was run for this walkthrough.

## Scout assignment

The coordinator tracks the internal work ID `mock-window` and sends only this prompt text to the isolated Codex scout.

> Find public papers or open-source implementations that address unreliable feature correspondences on vehicle windows or other transparent surfaces in handheld multi-view reconstruction. Focus on methods applicable during camera pose estimation and report whether they assume glass labels, known cameras or special hardware. Return up to five sources with public URLs, relevance and recommended material to stage.

The scout returns a structured source queue. In this walkthrough, `mock-source-01` denotes a placeholder public paper and `mock-source-02` a placeholder code snapshot. Live intake would require real public URLs and staged artifacts before analysis. Neither placeholder is eligible for live dispatch.

## Evidence to proposal

|Assignment|Simulated output|Coordinator's next action|
|---|---|---|
| `mock-paper` · Sonnet | `mock-paper-note` records that the example method assumes an available glass mask. It flags mask quality and transfer to handheld car footage as unverified. | Stage the note for both authors. |
| `mock-repo` · Sonnet | `mock-repo-note` identifies a hypothetical interface for weighting image matches before pose estimation. It records that no mask generator has been verified. | Stage the note for both authors. |
| `mock-opus-draft` and `mock-astra-draft` | Opus proposes downweighting inconsistent window matches. Astra proposes testing whether the pose improvement comes from suppressing window matches specifically or from filtering outliers anywhere. | Exchange the drafts after both arrive. |
| `mock-opus-critique` and `mock-astra-critique` | Opus asks to keep the global filter as a possible later comparison. Astra flags uncertain mask inputs and possible loss of pose coverage beside windows. | Send the two critiques to Astra for a recommendation. |
| `mock-astra-recommendation` | Hold the baseline fixed. Compare one window-weighting change and predeclare pose support and window coverage checks. Document the mask source before review. | Send the recommendation to Opus for synthesis. |
| `mock-opus-synthesis` | Final proposal compares the pinned baseline with the same pipeline plus downweighted inconsistent window matches. Predict fewer window measurement failures without reduced coverage. Record the unresolved mask source and preserve the global filtering alternative for separate review. | End author exchange at response six. Send the proposal and staged evidence to a fresh Sol reviewer. |

## Reviewer return and blocked route

This sample return shows a completed review that sends the work back for evidence.

```markdown
---
id: mock-window-review
work_id: mock-window
assignment_id: mock-review
utc: 2000-01-01T00:00:00Z
author: mock-codex/sol/mock-review-session
effort: high
role: hypothesis_reviewer
kind: hypothesis_review
status: complete
decision: needs_evidence
next_owner: coordinator
---

# Review of mock-opus-synthesis

Inputs are mock-opus-synthesis, mock-paper-note and mock-repo-note.

The comparison isolates one change. The proposed mask source is still unspecified,
so the trial cannot be reproduced with staged inputs.

Request a repository analysis that identifies a usable mask interface and a public
fixture. Route any necessary URL fetch through a new brief to the Codex scout.
```

The coordinator records the missing input and routes a scoped repository question. Engineering stays ineligible until a revised proposal is reviewed and local prerequisites are satisfied. A timed-out synthesis would instead produce an incomplete handoff with the finished drafts attached. A second copy of the same review would reference the original accepted record and would not enqueue another repository assignment.
