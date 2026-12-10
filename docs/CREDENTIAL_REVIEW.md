# Credential and source-upload review

This is a source review and regression check, not a result from the Alignerr upload scanner. That scanner was not run here.

## Findings

The initial README, seed implementation, browser fixture and API guide shared a fixed development password. The browser-delivered login JavaScript also exposed that password even though account hints were hidden outside development mode. Those were usable credentials for the seeded fictitious accounts, not production service tokens. The password literals and published hint were removed.

The database URL in the environment template, configuration default and Alembic configuration also supplied a fixed username/password pair. The template now uses explicit placeholders, DATABASE_URL is required at runtime, and Alembic reads that configuration instead of embedding credentials. Valid test account passwords are generated in memory.

No cloud/API token, private key, client/customer record or private company material was identified in tracked source. Demo organizations, names, addresses and email domains are fictitious. The media fixture is the existing synthetic fixture, retained with its license and checksum. Password-like matches in vendored Swagger UI are label-rendering expressions, not stored credentials; those verified assets were not modified. Local .env/runtime/database files remain ignored and were not deleted or copied into the source handoff.

These are forward corrections: older commits retain the former development values because history is preserved. Existing local demo users retain their current passwords until explicitly rotated. The code update does not silently change a populated development database.

## Local development passwords

Choose the value using the hidden prompt in README and export STAGEPASS_DEMO_PASSWORD locally. It must contain 12–256 characters without surrounding whitespace. It has no built-in value and is never printed. Fictitious account email addresses remain documented; obtain the assigned password from your own local password manager/operator, not repository documentation.

```bash
python -m app.seed
# Optional deliberate rotation of existing demo users and session revocation:
python -m app.seed --reset-demo-passwords
```

Both seed functions enforce APP_ENV=development. Normal repeat seeding changes nothing. Explicit rotation targets only the nine demo identities, revokes their sessions and preserves events, orders, tickets and other business data. Do not run this against production. Unset the password environment value when finished. The browser test suite supplies its own generated value and never needs a committed demo password.

## Verification

Checks used fresh, separately named PostgreSQL audit databases. Missing-password seeding failed before user creation; first/repeat seed, explicit rotation and new-password API authentication passed, with unchanged business order counts. The full non-browser suite passed 56 tests with 96% application statement coverage; 9 browser tests were deselected. Two targeted installed-Chrome tests then passed (customer purchase/QR/video and organizer sign-in/event publication); the other 7 browser tests were not rerun. Ruff, changed-file formatting, JavaScript syntax, compilation and Alembic schema checks also passed. No existing development database was reset or rotated. The earlier Linux/mirror and strict browser-network limitations remain documented in ALIGNERR_LINUX_READINESS.md.

## Fresh source-only archive

After fetching the corrected main branch, use Git's committed tree rather than copying the workspace:

```powershell
git -C 'D:\Projects\event-ticketing-streaming' archive --format=zip --output="$env:USERPROFILE\Downloads\event-ticketing-streaming-clean.zip" main
```

A commit archive contains no Git history or ignored local configuration, database clusters, runtimes, logs or browser output. Replace any older ZIP and submit the newly generated archive to Alignerr for a fresh determination. Acceptance is not established by this review.
