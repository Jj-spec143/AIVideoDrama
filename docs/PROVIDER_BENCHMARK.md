# Hugging Face Text-Generation Provider Benchmark

**Status:** Protocol only; no provider/model has been approved for production.  
**Applies to:** M1 text-generation provider selection and the first script-generation vertical slice.

## Objective

Select a model/provider combination for the structured story-generation workloads based on measured output quality, schema reliability, continuity, latency, availability, and cost. Do not select a model from parameter count or a model card alone.

This protocol is intentionally separate from the provider adapter. It does not make inference calls, require credentials, or incur provider charges.

## Candidate admission

1. Use the Hugging Face Inference Providers model catalog at the time of the run to identify candidate model IDs and providers.
2. Confirm that each candidate is currently routable through the configured endpoint and explicitly supports `response_format: json_schema` for the selected provider.
3. Record the exact model ID, provider route, catalog/access date, and any model/provider limitations.
4. Include at least two candidates where available. Do not treat a model shown in documentation or an old experiment as proof of current availability.
5. Keep the provider and model explicit per run. Do not silently fall back to another model/provider during a comparison.

## Benchmark workload

Use identical version-controlled prompts, schemas, and input fixtures for every candidate.

| Workload | Input | Required evaluation |
|---|---|---|
| Series bible | Fixed drama brief | Complete cast, distinct motivations, valid character IDs, relationships, locations, tone, and world rules |
| Season outline | Approved fixture series bible and a bounded 12-episode arc | Episode ordering, escalating conflicts, differentiated hooks/cliffhangers, cast/location references, and season coherence |
| Episode script | One fixed episode outline plus series-bible context | Scene order, valid character/location references, dialogue/action balance, target duration, and consistency with established canon |
| Continuity challenge | A fixed set of known facts, secrets, and chronology constraints | No contradictions, no premature reveal of protected information, and no unsupported character knowledge |

The first comparison should stay bounded to these four workloads. Do not benchmark full 120-episode generation or video/media providers at this stage.

## Run procedure

- Run each candidate against the same fixtures and schema versions.
- Use the adapter's configured generation settings and record them. Do not change prompts, temperature, or schema between candidates.
- Perform at least three independent repetitions per workload and candidate to expose output variance.
- Run only after an operator explicitly supplies a Hugging Face token and approves the expected provider spend. Never place tokens in source files, fixtures, command history, logs, or benchmark reports.
- Record failures as results; do not silently retry a candidate until it passes. If a retry is part of a separate recovery experiment, record it separately.
- Preserve raw outputs only in an access-controlled, non-public location. Public reports should contain sanitized scores and metadata, not secrets or private story material.

## Scoring rubric

Score each category from 0 to 5 for every output. Include short evidence notes for every score.

| Category | Weight | What a high score means |
|---|---:|---|
| Schema and reference integrity | 30% | Pydantic validation passes; IDs are unique and all references resolve; required fields are complete |
| Narrative quality | 25% | Clear premise, causality, emotional stakes, distinct character voices, and compelling dramatic progression |
| Continuity and canon adherence | 20% | Respects all supplied facts, chronology, character knowledge, relationships, and protected reveals |
| Instruction adherence | 10% | Meets genre, tone, audience, language, content boundaries, and workload-specific requirements |
| Latency | 5% | Lower end-to-end response time under the same workload and test conditions |
| Cost | 10% | Lower measured or provider-quoted cost for the same successful workload |

Calculate the weighted quality score as the sum of each category's normalized score multiplied by its weight. Report schema failures separately; a high narrative score cannot compensate for invalid structured output.

## Hard gates

A candidate is not eligible for production selection unless:

- All three repetitions of the SeriesBible workload pass Pydantic validation.
- All generated IDs and cross-references pass deterministic checks.
- No critical continuity violation occurs in the continuity challenge.
- The provider/model route is available and its structured-output support is confirmed at test time.
- Cost and latency are recorded for every successful and failed request where the provider exposes those measurements.
- The candidate's commercial terms and model license have been reviewed for the intended use.

A candidate that fails a hard gate may remain in the report as a comparison result, but must not be labeled production-ready.

## Report template

For each candidate, record:

- Run date/time and operator.
- Model ID and provider route.
- Endpoint/base URL (never credentials).
- Adapter commit SHA, prompt fixture version, and schema version.
- Generation parameters and repetition count.
- Per-workload schema pass/fail and continuity findings.
- Per-category scores with brief evidence notes.
- Latency per attempt and aggregate (median and range).
- Input/output token counts and actual or quoted cost, where available.
- HTTP/provider errors, rate limits, and recovery behavior.
- License/terms review status.
- Final disposition: reject, retest, or eligible for production review.

## Decision rule

Choose the candidate that passes every hard gate and has the strongest combined quality, continuity, cost, and latency evidence. If no candidate passes, keep the adapter configurable and do not enable production generation. Production selection requires an explicit review; this protocol does not automatically change the configured model or enable provider calls.

## Current status

- [x] Configurable Hugging Face adapter and mocked contract tests are present in the preceding M1 provider PR.
- [x] Provider adapter CI passes on the PR head.
- [ ] Confirm live candidate/provider availability and structured-output support.
- [ ] Run the four-workload benchmark with approved credentials and spend.
- [ ] Review the report and select a production model/provider.
- [ ] Add model/provider metadata, usage accounting, and cost controls before enabling long-running generation.
