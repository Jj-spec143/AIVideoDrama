# Firebase Authentication setup (M0.5)

This guide covers the Firebase ID-token trust configuration required by the existing backend OIDC validator. It does not replace the Flutter client/session implementation tracked in [issue #8](https://github.com/Jj-spec143/AIVideoDrama/issues/8).

## Firebase project and app registrations

Use Firebase project ID `aidrama-98206`.

Register these client applications:

| Platform | Application identifier |
| --- | --- |
| Android | `com.aidrama.aivideodrama` |
| iOS | `com.aidrama.aivideodrama` |
| Web | Register a Web app in the same Firebase project |

The Android and iOS identifiers were confirmed for this project. Register only these exact identifiers. Configure the required platform signing fingerprints for Android Google sign-in if that provider is enabled.

Enable Email/Password authentication. Add a federated provider only after its provider-specific setup and redirect/deep-link handling are implemented and tested. Do not enable phone/SMS authentication for this no-billing milestone.

## Flutter client configuration

1. Install/use the FlutterFire CLI in the development environment.
2. Run `flutterfire configure --project=aidrama-98206` and select the registered Android, iOS, and Web apps.
3. Commit the generated public client configuration (including `firebase_options.dart`) after reviewing it for secrets. Firebase client API keys and app IDs are public application configuration; never add service-account JSON, private keys, or server credentials.
4. Ensure the generated native platform projects use the exact identifiers above. CI currently generates platform folders ephemerally, so the identifiers must be explicitly supplied/verified in the generation workflow or checked-in platform project before Firebase registration can be considered reproducible.
5. Initialize Firebase before constructing the app's authentication/session layer.

Do not use placeholder Firebase options to make builds pass. A build without genuine configuration is not evidence that authentication works.

## Backend OIDC settings

The backend's existing `app.core.auth` validator supports RS256 OIDC tokens and reads these environment variables through `app.core.config.Settings`:

```dotenv
OIDC_ISSUER=https://securetoken.google.com/aidrama-98206
OIDC_AUDIENCE=aidrama-98206
OIDC_JWKS_URL=https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com
```

These values express Firebase Secure Token's issuer, project-ID audience, and public signing-key endpoint. Configure them in the backend runtime's secret/environment configuration, not in the Flutter client. The JWKS endpoint contains public signing keys and is not a credential.

Before enabling this in a deployed environment, add automated tests that:
- accept a correctly signed Firebase ID token for this project;
- reject a token with a different issuer or audience;
- reject expired tokens, malformed tokens, and invalid signatures;
- reject requests with no bearer token;
- verify user identity is scoped by the Firebase token `sub` (UID), not by a client-supplied user ID.

The current backend already requires `exp`, `iat`, and `sub`, verifies RS256 signatures through JWKS, and enforces configured issuer/audience. Do not weaken these checks. Review whether the product requires an explicit `email_verified` policy before relying on email claims.

## Session and account isolation requirements

- Use Firebase Auth's platform session persistence; do not copy raw ID or refresh tokens into ordinary preferences or logs.
- Ask Firebase Auth for a fresh ID token when creating each authenticated API request; force refresh only when required by the SDK/session state or after an authorization failure.
- On sign-out/account change, stop in-flight account-scoped sync work and ensure cache, outbox, and cursors remain partitioned by Firebase UID.
- Keep protected API calls fail-closed when no valid ID token is available.
- Never treat a successful compile as proof of sign-in, token refresh, browser persistence, or cross-account isolation.

## Verification boundary

A Firebase Console registration and generated client configuration are external prerequisites. This repository guide does not claim those steps have been completed. Record Android/iOS/Web sign-in smoke-test evidence and browser reload/account-isolation evidence in issues #8 and #9 before closing either issue.

No Cloud Billing enablement or service-account key is needed for the planned Firebase client ID-token flow.
