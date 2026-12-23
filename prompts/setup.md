# Setup: connect your apps

Instructions for a coding agent helping someone set up Review desk on their own computer.

1. Ask which apps to add, or find them: App Store ids with
   `https://itunes.apple.com/lookup?id=DEVELOPER_ID&entity=software`, package names from the Play Console or the code.
2. For each app, ask for or look up: the GitHub repo for issues, a community link (Discord, forum) if there is one, and a
   README or help page to use as `facts`. Check that a community link still works before adding it.
3. Create `~/.review-desk` with permissions 700 and copy `config.example.json` there as `config.json`, permissions 600.
   Never put this folder or any key inside the repository.
4. App Store access: an App Store Connect API key with the Customer Support role
   (App Store Connect, Users and Access, Integrations). Put `key_id` and `issuer_id` in the config.
5. Google Play access: a service account invited in Play Console with "View app information" and "Reply to reviews",
   with the Google Play Android Developer API turned on in its Google Cloud project. For reviews older than 7 days it
   also needs "View app information and download bulk reports", and `reports_bucket` in the config: in Play Console,
   Download reports, Reviews, Copy Cloud Storage URI.
6. For each key use `{"file": "/path/outside/the/repo"}` or, better, `{"command": "..."}` that prints it from a password
   manager, such as `op read "op://Private/App Store key/notesPlain"`. Never print a key in the conversation.
7. Run `python3 desk.py doctor` and fix what fails. Then `python3 desk.py sync`.
8. Start the page with `python3 server.py` and keep it running with the example in `launchd/` (macOS) or a systemd user
   service (Linux).
9. Ask which language the person reads and save it as `read_in`. Then do the "Translations" part of `prompts/daily.md`.
10. Ask how replies should sound and save the answer as `voice`. Show two example replies to real reviews before anything
   is posted.
11. Offer the daily automation from `prompts/daily.md`. Create it only after the person agrees that replies and issues
    may be posted without asking each time.
