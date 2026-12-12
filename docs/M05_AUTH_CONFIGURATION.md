# M0.5 Firebase client configuration

The Flutter client now has a Firebase Authentication adapter, but it must not
be enabled with guessed or placeholder values. Register the Android, iOS, and
Web applications in Firebase project `aidrama-98206`, then supply the public
client configuration for the target platform at build time.

## Required build defines

| Define | Source |
|---|---|
| `FIREBASE_API_KEY` | Firebase app configuration |
| `FIREBASE_APP_ID` | The app ID for the target platform |
| `FIREBASE_MESSAGING_SENDER_ID` | Firebase project configuration |
| `FIREBASE_PROJECT_ID` | Must be `aidrama-98206` |
| `FIREBASE_AUTH_DOMAIN` | Required for Web; use the value from Firebase configuration |
| `FIREBASE_STORAGE_BUCKET` | Optional for the current authentication slice |

Example invocation (replace every placeholder with the genuine value from
Firebase; do not commit these values in scripts):

```sh
flutter build web --release \
  --dart-define=FIREBASE_API_KEY=<firebase-web-api-key> \
  --dart-define=FIREBASE_APP_ID=<firebase-web-app-id> \
  --dart-define=FIREBASE_MESSAGING_SENDER_ID=<sender-id> \
  --dart-define=FIREBASE_PROJECT_ID=aidrama-98206 \
  --dart-define=FIREBASE_AUTH_DOMAIN=<firebase-auth-domain>
```

Use the Android app ID `com.aidrama.aivideodrama` and iOS bundle ID
`com.aidrama.aivideodrama` when registering native apps. The app ID define
must match the platform being built. These values are public client
configuration, not server credentials. Never add a service-account JSON,
private key, or Admin SDK credential to the Flutter app or repository.

## API endpoint configuration

The authenticated workspace also requires the deployed API origin at build time:

```sh
--dart-define=API_BASE_URL=https://<your-api-host>
```

Use the HTTPS origin for deployed environments. The app validates that this
value is an HTTP(S) URI before constructing the authenticated project
repository and sync coordinator. Without it, the user can sign in but sees a
clear setup screen rather than an unusable or unauthenticated workspace.

## Session and API behavior

- Firebase SDK owns persisted session state and refresh-token handling.
- `FirebaseSession.getAccessToken()` is called by the existing
  `AccessTokenProvider` contract for each API request; it returns a current
  Firebase ID token or null when signed out.
- The existing HTTP sync transport rejects null/blank tokens before making a
  protected request.
- The Firebase UID is the owner partition key. Never accept a caller-provided
  owner ID as a substitute for the authenticated UID.
- Email/password and Google sign-in are exposed by the session adapter.
- Phone/SMS authentication is intentionally not part of this product scope.

## Remaining M0.5 acceptance work

This adapter is not a claim that Issue #8 or #9 is complete. Before acceptance:
1. Register all three platform apps and verify each configuration against the
   Firebase Console.
2. Add deterministic auth lifecycle tests and Firebase Auth Emulator coverage.
3. Verify Android/iOS/Web sign-in, restart restoration, token refresh, logout,
   and account switching.
4. Add real-browser IndexedDB reload and offline-sync tests, including two
   emulator accounts, interrupted connectivity, and conflict recovery.
5. Record platform/browser versions and evidence in the issues.

Browser storage may be cleared or evicted by the user, browser policy, or
private-browsing mode. The application must describe this as local cache
behavior, not permanent storage.

## Browser reload acceptance harness

The dedicated Playwright job builds `tool/browser_e2e/main.dart` as a separate
test-only Flutter Web entry point and serves it on a stable local origin. The
browser test writes an offline edit through the production `OutboxStore`,
reloads the actual page, verifies the edit and single queued operation remain,
and switches between two owner partitions to verify cached project, outbox,
and cursor isolation.

This is a storage-boundary acceptance test. It does **not** simulate Firebase
sign-in, prove Firebase account-switch lifecycle, contact the authenticated
API, or claim server acknowledgement/conflict recovery. Those remain open
acceptance work for Issues #8 and #9 and require Firebase Auth Emulator plus
an authenticated API integration environment.
