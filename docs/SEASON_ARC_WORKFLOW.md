# Durable Season Arc Generation

## API

Start a job with an explicitly selected immutable Series Bible version:

`POST /api/v1/projects/{project_id}/generation/season-arc`

```json
{
  "request_id": "client-generated-uuid",
  "version": 1,
  "season_number": 1,
  "series_bible_version": 1
}
```

Query job progress with:

`GET /api/v1/projects/{project_id}/generation/season-arc/{request_id}`

Retrieve the immutable plan through the existing story-document listing endpoint:

`GET /api/v1/projects/{project_id}/story-documents?document_type=season_arc_plan&season_id={season_id}`

Both endpoints require an authenticated project owner. Unknown and non-owned projects return the same 404 response. The start endpoint also verifies that the selected Series Bible version exists before scheduling work.

## Idempotency and persistence

The Temporal workflow ID is stable for the project and client request UUID. A duplicate UUID with the same command fingerprint returns `already_started`; reusing it with a different season, document version, or Series Bible version returns HTTP 409.

The workflow loads the requested Series Bible document, reconstructs the generation brief from validated bible fields, and invokes the existing provider-neutral `StoryGenerationService.generate_season_arc_plan`. The `SeasonArcPlan` schema enforces complete coverage of episodes 1–120 without gaps or overlaps.

Validated plans are stored as immutable `StoryDocument` records using scope key `season:{season.id}` with the matching `season_id` foreign key, type `season_arc_plan`, and the requested version. Canonical sorted JSON is hashed with SHA-256. Replaying identical content is idempotent; attempting to write different content to an existing project/scope/type/version fails explicitly.

## Workflow operations

The worker registers the workflow and its activities only when a text-generation provider is injected. Generation and persistence activities have bounded retries (three attempts) and the workflow exposes queryable queued, generating, persisting, completed, and failed states.

CI uses the deterministic mock provider. No live Hugging Face request, production model selection, or provider spend is required.

## Database

Migration `0007_season_arc_plan_document` expands the allowed `story_documents.document_type` check constraint. A downgrade restores the previous constraint and therefore must only be used before any `season_arc_plan` rows have been written.

## Scope exclusions

This workflow does not generate episode outlines or scripts. Firebase Auth and browser persistence/sync issues #8 and #9 remain deferred.
