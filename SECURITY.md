# Security

Only run trusted adapters. They receive prompts and run with the caller's permissions. Set network timeouts inside each adapter. The library does not isolate code. Use non-sensitive provider names.

Keep the SQLite database in a private local directory. It holds hashes of keys and bodies and delivery states. Hashes still allow correlation and guesses about predictable content. Use private backups and limit access. Never attach a production database to a report.

For a suspected defect, contact the maintainer privately, using GitHub private vulnerability reporting if enabled. Include the version and a synthetic reproducer. Never post prompts, credentials, customer records, or logs publicly.
