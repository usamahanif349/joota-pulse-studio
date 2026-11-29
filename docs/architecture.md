# Joota Pulse Studio

Project 4 — Big Data Analytics, UMT. Extends the Pakistani footwear marketing intelligence series.

## Architecture
Next.js frontend → FastAPI authenticated API → Supabase PostgreSQL (RLS) and private Cloudflare R2. A separate persistent worker claims scheduled jobs and uploads to YouTube via OAuth 2.0. Media generation occurs externally, as required by the course brief.

Core brands: Borjan, Servis, Ndure. Additional brands: Stylo, Metro, Hush Puppies, Insignia, ECS, Starlet, Walkeaze, Unze London.

## Security
Never commit credentials. Verify user identity on every API request and scope every database operation to that user. Encrypt OAuth tokens using a server-only key. Use short-lived signed R2 URLs. Validate file types, sizes and ownership. Use atomic job claims; ambiguous upload outcomes require reconciliation before retries to avoid duplicates. Store timestamps in UTC and display in the user's timezone.

## Delivery gates
1. Authentication, products and media upload/preview.
2. OAuth channel connection and encrypted token storage.
3. Persistent scheduling, worker, publishing and status tracking.
4. End-to-end test with an authorized test channel.
5. LMS submission with evidence and limitations.
6. Commercial enhancements: campaign calendar, metadata recommendations, prior-project evidence integration.

## Current status
Infrastructure provisioned by owner; seven tables and RLS enabled, 11 brands seeded. Cloud connectivity, authorization, worker deployment and real publishing not yet tested. This branch establishes project structure only.
