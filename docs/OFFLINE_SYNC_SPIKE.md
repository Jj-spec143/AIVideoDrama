# Offline sync implementation spike

## Current implementation

The M0.5 spike has an owner-scoped server change feed, a durable SQLite client outbox/cache, a Flutter project workspace, and a browser SQLite adapter. This is an integrated foundation slice, not yet a complete authenticated offline-to-online product flow.

### Server

- Project metadata has a monotonic version.
- Create, update, and archive mutations append owner-scoped change events.
- Clients page the change feed using an integer cursor.
- Client operations use stable UUID operation IDs.
- Replays with the same operation ID and payload return the original result.
- Reusing an operation ID with a different payload returns HTTP 409.
- A stale base version returns HTTP 409 with the current version.
- Empty-feed cursors are scoped to the authenticated owner.

### Flutter client and local database

- SQLite stores cached project metadata, pending operations, and per-account cursors.
- A metadata edit updates the local project and appends its outbox operation in one transaction.
- Consecutive offline edits chain their expected server versions; acknowledgements advance the cached server version.
- Operation IDs are idempotent locally; payload reuse is rejected.
- Acknowledged operations are deleted; failed operations retain retry count and last error.
- Cursors are monotonic and isolated by account.
- Authenticated project-list and project-snapshot transports support repository reads and conflict recovery.
- The project repository seeds only missing cache rows, falls back to cached projects when offline, and preserves optimistic local edits.
- The project workspace supports offline title edits, manual refresh, pull-before-push sync, sync status, and explicit keep-local/use-server conflict choices.
- The replay runner resolves an access token for every request and fails closed when no usable token is supplied. The provider-specific session lifecycle is not yet connected.

### Platform storage

- iOS, Android, macOS, Windows, and Linux use the platform SQLite database adapter.
- Web uses `sqflite_common_ffi_web`: SQLite runs through WebAssembly in a shared worker and persists its database image in IndexedDB.
- The Web database is named `ai_drama_sync.sqlite` and is scoped to the browser origin. Browser clearing, eviction, and private-browsing restrictions still apply.
- CI runs `dart run sqflite_common_ffi_web:setup` before the release Web build.
- The Web adapter is implemented and the Web build passes; real-browser persistence across reloads and account-isolation behavior still need browser-level acceptance tests.

## Explicitly not complete

- Firebase Authentication has been selected and project ID `aidrama-98206` is now known; the API OIDC issuer/audience template is configured. Platform app registrations and generated Flutter client configuration are still outstanding.
- Provider-specific sign-in, token refresh, secure token persistence, app-start session restoration, and logout lifecycle are not implemented.
- The project workspace is an injected authenticated-session integration seam; the default app launch does not yet create a real signed-in session.
- No live authenticated offline-edit-to-sync round trip has been demonstrated against the configured identity provider and API.
- Automatic connectivity/lifecycle triggers and background retry scheduling are not wired.
- Real-browser reload persistence and browser account-isolation tests remain open.
- Asset caching/download and offline asset availability are not implemented.
- A missing project snapshot can block change-feed application; the page transaction rolls back and the cursor does not advance.

## Validation

Run from `apps/mobile`:

```sh
flutter pub get
dart run sqflite_common_ffi_web:setup
flutter analyze
flutter test
flutter build web --release
```

Flutter CI has passed analysis, tests, and Android, Web, Linux, Windows, macOS, and iOS build jobs on PR #7 head `4831a8c`. These checks prove compilation and automated test success; they do not replace real-browser persistence tests or a live authenticated end-to-end sync test.

The native SQLite tests use in-memory databases for repository behavior and a temporary file-backed database to verify persistence after close/reopen. Access-token-provider tests use a mock HTTP client to verify per-request token retrieval and fail-closed behavior.

## Next acceptance gates

1. Register the Android, iOS, and Web apps (as applicable) in Firebase project `aidrama-98206` and obtain the generated Flutter client configuration; do not add service-account keys or enable Cloud Billing.
2. Add FlutterFire initialization and Firebase sign-in, secure session restoration, ID-token refresh, and logout.
3. Add browser-level tests that prove IndexedDB/SQLite data survives a real page reload and is isolated between signed-in accounts.
4. Demonstrate an authenticated offline edit, reconnect, pull-before-push cycle, server acknowledgement, and conflict recovery.
5. Add lifecycle/connectivity-driven retries and verify interrupted-network recovery.
