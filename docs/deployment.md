# Deployment and acceptance tests

## Prerequisites
- Run the original seven-table schema and database/002_publishing.sql in Supabase.
- Set the values listed in .env.example in a local .env file or hosting secret settings. Never commit .env, downloaded OAuth JSON, or token keys.
- Generate a Fernet encryption key once using Python: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())". Keep it stable across web and worker processes.
- For a remote deployment set GOOGLE_REDIRECT_URI to the exact HTTPS origin plus /auth/youtube/callback and register it in Google Auth Platform. Configure Supabase Site URL to the deployed origin and email confirmation accordingly.
- Create or use a test YouTube channel that you control.

## Run
Docker Compose: copy .env.example to .env, fill values locally, then run docker compose up --build. Open http://localhost:8000. Alternatively install backend requirements, launch uvicorn main:app and python worker.py as separate processes from backend, passing the same environment.
For cloud hosting, deploy the same Dockerfile as a web service and an always-on worker with command python worker.py. Both need the same cloud configuration. A sleeping free web service alone cannot guarantee scheduled uploads. Keep the R2 bucket private.

## Acceptance checklist (not yet executed)
1. Register, confirm email if required and log in.
2. Create a product and upload multiple authorized product images.
3. Upload an authorized promotional video and preview it.
4. Connect a test YouTube channel through Google OAuth.
5. Schedule a private upload for a few minutes in the future.
6. Confirm worker claim, processing, YouTube link and final status.
7. Verify a second user cannot view the first user's media or records.
8. Test cancellation, invalid file, and failure behavior.

Scheduling triggers upload at or after the chosen time; queue delay, upload duration, YouTube processing and hosting availability affect actual publication time. External OAuth testing mode may require reconnecting periodically. Do not claim unrestricted public publishing until verified for the actual Google project.
