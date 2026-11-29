# Joota Pulse Studio

Project 4 of [Big Data Analytics](https://github.com/usamahanif349/big-data-analytics-course), UMT Lahore.

Product content management and automated YouTube publishing for Pakistani footwear brands. Extends the existing [Joota Pulse](https://github.com/usamahanif349/joota-pulse) marketing intelligence ecosystem.

## Features
- Supabase-backed registration and login
- Product management for 11 seeded brands
- Private Cloudflare R2 image and video storage and signed previews
- YouTube OAuth with encrypted credentials
- Persistent scheduling, publishing worker, status and activity logs

## Run
See [deployment instructions](docs/deployment.md) and [architecture](docs/architecture.md). Use the environment template; never commit secrets.

## Status
Core implementation is in development. Automated tests cover selected API behavior; live deployment and end-to-end publishing are not yet verified. Video generation is external to the platform. Uploads start at the scheduled time subject to worker availability and YouTube processing.

Independent educational project, not affiliated with the brands.
