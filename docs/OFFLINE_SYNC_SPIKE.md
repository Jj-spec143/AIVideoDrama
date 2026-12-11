# Offline sync implementation spike

## Current scope

The M0.5 spike now has a server-side change feed and a native-client durable outbox.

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
- The replay runner sends operations through an authenticated HTTP transport.
- A conflict blocks later queued operations for that project, preserving edit order until a resolution UI exists.

The database adapter currently supports iOS, Android, macOS, Windows, and Linux. Web uses a fail-closed stub; durable browser storage (for example, IndexedDB or a validated SQLite/WASM adapter) remains future work.

## Explicitly not complete

- No connectivity observer or background retry scheduler is wired.
- The home screen is not yet connected to the outbox.
- Authentication/token lifecycle is not integrated with the transport.
- Server change-feed events are not yet applied to a local project cache; therefore the client must not advance its pull cursor merely because it fetched a page.
- Conflict resolution UI and manual retry controls remain open.
- Browser persistence is not implemented.
- End-to-end tests against a live API and real SQLite database remain open.

## Validation

Run from `apps/mobile`:

```sh
flutter pub get
flutter analyze
flutter test
```

The SQLite tests use an in-memory database for repository behavior and a temporary file-backed database to verify persistence after close/reopen. CI results are the source of truth for acceptance.
