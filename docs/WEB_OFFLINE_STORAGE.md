# Web offline storage

The Flutter Web client now uses the same SQLite outbox/cache API as native
clients through `sqflite_common_ffi_web`. SQLite is compiled to WebAssembly
and its database image is persisted in browser IndexedDB. A shared worker
serializes access to the database across tabs.

## Build setup

From `apps/mobile`:

```sh
flutter pub get
dart run sqflite_common_ffi_web:setup
flutter build web --release
```

The setup command creates the SQLite WebAssembly runtime and worker files in
`web/`. CI runs this setup before building the Web target, so generated
runtime binaries do not need to be committed.

## Storage behavior and limitations

- The database name is `ai_drama_sync.sqlite`; browser storage is scoped to
  the exact origin (scheme, host, and port).
- The existing owner-scoped tables, outbox operations, and sync cursors are
  shared with Web through the sqflite API.
- Browser storage can be cleared by the user or evicted by the browser. Private
  browsing modes may restrict persistence. The UI must not promise that local
  browser data is permanent or backed up.
- The Web SQLite implementation is experimental. Keep one database factory
  and one open connection per database; do not open the same database through
  multiple independent factories.
- This adapter does not provide authenticated session restoration, background
  sync, asset caching, or a live API round trip. Those remain separate M0.5
  acceptance items.

## Validation gate

Flutter CI runs analysis, unit/widget tests, generates the Web SQLite runtime,
and compiles a release Web build. A real-browser persistence/reload test and
an authenticated offline-edit-to-sync test are still required before marking
Web offline persistence or M0.5 complete.
