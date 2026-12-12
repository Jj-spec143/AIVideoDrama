# Offline sync implementation spike

## Current scope

The M0.5 spike has a server-side change feed and a native-client durable outbox.

### Server

- Project metadata has a monotonic version.
- Create, update, and archive mutations append owner-scoped change events.
- Clients can page the change feed using an integer cursor.
- Client operations use stable UUID operation IDs.
- Replays with the same operation ID and payload return the original result.
- Reusing an operation ID with a different payload returns HTTP 409.
- A stale base version returns HTTP 409 with the current version.
- Empty-feed cursors are scoped to the authenticated owner.

### Flutter native client

- SQLite stores cached project metadata, pending operations, and per-account cursors.
- A metadata edit updates the local project and appends its outbox operation in one transaction.
- Consecutive offline edits chain their expected server versions; acknowledgements advance the cached server version.
- Pending operations are ordered by creation time.
- Operation IDs are idempotent locally; payload reuse is rejected.
- Acknowledged operations are deleted.
- Failed operations retain retry count and last error.
- Cursors are monotonic and isolated by account.
- The authenticated change-feed transport requests bounded pages using the persisted owner cursor.
- Change-feed entries are validated and applied to the local project cache in the same SQLite transaction that advances the cursor.
- A failed page, invalid event, uncached prerequisite project, or concurrent cursor change rolls back both cache mutations and cursor advancement.
- Incoming remote fields do not overwrite fields with pending local outbox edits; the server version still advances so the stale local operation is surfaced as a version conflict on push.
- The replay runner sends operations through an HTTP transport with an injected access-token provider.
- The token provider is queried for every request, allowing the application auth layer to supply a refreshed token without caching credentials in the sync transport.
- Missing or blank tokens fail closed before a network request is sent.
- A conflict blocks later queued operations for that project, preserving edit order until a resolution UI exists.

The database adapter currently supports iOS, Android, macOS, Windows, and Linux. Web uses a fail-closed stub; durable browser storage (for example, IndexedDB or a validated SQLite/WASM adapter) remains future work.

## Conflict recovery implementation update (2026-12-12)

- Added `ProjectConflictRepository` to fetch a fresh authenticated server snapshot for each user resolution and delegate the atomic rebase/discard operation to `OutboxStore`.
- Snapshot retrieval failures (including missing authentication and project-not-found responses) propagate without changing queued operations.
- Added owner/project identity validation before applying a fetched snapshot.
- Hardened the store to reject conflict resolution when the local project cache row is missing, preventing a successful-looking resolution that updates zero cached rows.
- Added repository tests for keep-local rebasing, keep-server behavior, repeated conflicts with a newer server version, authentication failure without queue mutation, and mismatched snapshot ownership.
- Added a reusable conflict-resolution panel with separate “Keep my local changes” and “Use server version” actions, in-progress disabling, and retryable error display; widget tests cover both choices, error recovery, and duplicate-action prevention.
- The panel is a reusable presentation component and still needs to be wired into a project/sync screen with a concrete repository callback.

## Explicitly not complete

- No identity provider has been selected or configured.
- Provider-specific sign-in, token refresh, secure token persistence, session restoration, and logout lifecycle are not implemented; the access-token provider is an integration seam only.
- No connectivity observer or background retry scheduler is wired.
- The home screen is not yet connected to the outbox.
- Change-feed application currently requires the project-created event (or an existing cached snapshot) to establish the local record; a missing snapshot blocks the page and leaves its cursor unchanged.
- Conflict resolution UI and manual retry controls remain open.
- Browser persistence is not implemented.
- End-to-end tests against a live authenticated API and real SQLite database remain open.
- The sync runner is not yet wired to application lifecycle, connectivity events, or a user-visible refresh action.

## Validation

Run from `apps/mobile`:

```sh
flutter pub get
flutter analyze
flutter test
```

The SQLite tests use an in-memory database for repository behavior and a temporary file-backed database to verify persistence after close/reopen. CI results are the source of truth for acceptance. The access-token provider tests use a mock HTTP client to verify per-request token retrieval and fail-closed behavior.
