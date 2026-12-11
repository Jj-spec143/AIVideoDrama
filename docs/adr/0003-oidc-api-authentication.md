# ADR-0003: OIDC-backed API authentication

- **Status:** Accepted for the first authenticated API slice
- **Date:** 2026-12-11
- **Decision owners:** Project maintainers

## Context

The API needs authenticated user profiles and strict project-level authorization before adding seasons, episodes, and production data. The project must support mobile, desktop, and web clients without coupling its backend to a single identity vendor.

## Decision

Use an OpenID Connect (OIDC)-compatible identity provider as the system of record for sign-in and token lifecycle. The client obtains an access token from the provider and sends it as a bearer token. The API validates RS256 signatures against the configured JWKS endpoint and validates issuer, audience, expiration, issued-at, and subject claims.

The API provisions a local user profile keyed by the immutable OIDC subject. Project records carry an owner reference, and all project read/write queries are scoped to the authenticated user. Requests without a valid access token are rejected.

Required backend configuration:

- `OIDC_ISSUER`
- `OIDC_AUDIENCE`
- `OIDC_JWKS_URL`

The provider remains configurable; no vendor-specific SDK or provider is selected in this ADR.

## Session lifecycle

The identity provider owns interactive login, refresh-token rotation, account recovery, and provider logout. The API accepts short-lived access tokens only and does not persist refresh tokens. Client applications must use the provider's supported secure token storage and refresh flow. Server-side immediate token revocation and local session administration are deferred until a provider-specific threat model requires them.

## Consequences

- The backend remains provider-neutral and can serve all Flutter targets.
- OIDC configuration must be present before authenticated API routes can be used.
- Local profiles contain only the OIDC subject, email, and display name needed by the product.
- Legacy projects without an owner remain inaccessible through authenticated project endpoints until explicitly assigned or migrated.
- Access-token validation is currently restricted to RS256; additional algorithms require an explicit security review and allowlist change.

## Security requirements

- Never accept unsigned tokens or tokens with an unapproved algorithm.
- Validate issuer and audience on every request.
- Never log bearer tokens or raw authorization headers.
- Do not expose project existence across users; inaccessible and missing projects both return 404.
- Do not store provider refresh tokens in this API.
