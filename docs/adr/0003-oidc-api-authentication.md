# ADR-0003: Firebase Authentication for API identity

- **Status:** Accepted — Firebase Authentication selected for the first authenticated client slice
- **Date:** 2026-12-12
- **Decision owners:** Project maintainers

## Context

The API needs authenticated user profiles and strict project-level authorization before adding seasons, episodes, and production data. The product must support Flutter clients on iOS, Android, desktop, and web. The identity service must be usable without a credit card, paid subscription, or paid phone/SMS verification for the initial development and test workflow.

## Decision

Use **Firebase Authentication on the no-cost Spark plan** for user sign-in and client session lifecycle. Start with email/password and supported no-cost federated sign-in methods. Do not enable phone/SMS authentication because SMS delivery is billed. Do not link a Cloud Billing account or upgrade the Firebase project as part of this milestone.

The Flutter client sends its current Firebase **ID token** (not a provider OAuth access token) as the bearer token to the API. Firebase ID tokens are RS256-signed JWTs with OIDC-compliant identity claims. The API validates the signature against Google's Firebase public JWKS and validates issuer, audience, expiration, issued-at, and subject. The subject is the immutable Firebase UID used to provision the local user profile.

Firebase project-specific API configuration:

- `OIDC_ISSUER=https://securetoken.google.com/<FIREBASE_PROJECT_ID>`
- `OIDC_AUDIENCE=<FIREBASE_PROJECT_ID>`
- `OIDC_JWKS_URL=https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com`

The generic OIDC/JWT verifier remains configurable so a different standards-compatible issuer can be adopted later without changing project authorization rules. The Firebase project ID is configuration, not a secret. Never commit service-account private keys, refresh tokens, or other credentials.

The API provisions a local user profile keyed by the immutable Firebase UID. Project records carry an owner reference, and all project read/write queries are scoped to the authenticated user. Requests without a valid ID token are rejected.

## Session lifecycle

Firebase Auth owns interactive login, ID-token refresh, account recovery, and provider logout. The Flutter Firebase SDK manages the session and refresh-token lifecycle; the API accepts short-lived ID tokens only and never persists refresh tokens. The client must use the SDK's platform-appropriate secure persistence. Server-side immediate token revocation checks and local session administration are deferred pending a dedicated threat-model review.

## Free-tier guardrails

- Keep the Firebase project on the Spark plan.
- Use email/password or no-cost federated providers for the initial sign-in slice.
- Do not use phone/SMS authentication.
- Do not enable paid Google Cloud services or attach a billing account without explicit approval.
- Firebase Auth free usage and the Spark plan's other service limits are separate from costs for API hosting, database hosting, media storage, and AI/media providers.

## Consequences

- Firebase becomes the initial identity provider; the backend continues to validate standards-based JWT claims through its configurable issuer/audience/JWKS boundary.
- Firebase project ID `aidrama-98206` has been supplied and is recorded in the root `.env.example` OIDC issuer/audience values. Platform app registrations and generated Flutter client configuration are still required before authenticated app startup and live API integration can be enabled.
- Local profiles contain only the Firebase UID, email, and display name needed by the product.
- Legacy projects without an owner remain inaccessible through authenticated project endpoints until explicitly assigned or migrated.
- Access-token validation remains restricted to RS256; additional algorithms require an explicit security review and allowlist change.
- Firebase client configuration files are generated for each registered platform and must not be fabricated. The real Firebase project and platform app registrations are required before the Flutter app can initialize Firebase.

## Security requirements

- Never accept unsigned tokens or tokens with an unapproved algorithm.
- Validate issuer and audience on every request; never omit the Firebase project ID audience check.
- Require expiration, issued-at, and non-empty subject claims.
- Never log bearer tokens or raw authorization headers.
- Do not expose project existence across users; inaccessible and missing projects both return 404.
- Do not store provider refresh tokens in this API.
- Never commit service-account private keys or Firebase client secrets.
