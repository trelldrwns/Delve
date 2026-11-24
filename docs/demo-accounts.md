# Demo accounts

Every synthetic account uses the `@delve.example.org` domain and the same password: `SEED_PASSWORD` in `.env`. Synthetic accounts sit in the same tables as real ones, with `is_synthetic = true`. `make synth` deletes them and creates them again from seed 42. Accounts you sign up yourself are real, so `make synth` keeps them.

After every `make synth`, run `make jobs`. Synth leaves the member interest vectors empty. Until `make jobs` fills them, recommendations fall back to "Popular at Chanakya".

| Account | What it is | What to try |
|---|---|---|
| `student@delve.example.org` | Active student (engineering, 64 saves, follows 5) | Home "For you", the Library "For you" rail, "also saved" on a paper page, and "People you may know" on your own profile |
| `kavyakaur@delve.example.org` | Researcher (natural sciences, 61 saves, follows 14) | The same screens. Check that the recommendations change with the field |
| `ishaanraman@delve.example.org` | Faculty member (4 saves) | Recommendations with few saves: they still lean on topic popularity |
| `newstudent@delve.example.org` | Cold-start student (not onboarded, 0 saves) | Sign in and you land on onboarding. Pick a school and topics, check the follow suggestions, then open the Library "For you" rail |
| `admin@delve.example.org`, `admin2@delve.example.org` | Admins | Admin dashboard (phase 9) |
| Spam accounts | 8 accounts, listed in `ground_truth/spam_accounts.csv`, e.g. `snehajoshi` (link spam), `gurpreetnaidu` (vote ring) | Look at their posts and votes; phase 7 flags them |

For any other member, sign in with `<handle>@delve.example.org`. The handle is on the member's profile.

The save and follow counts above are from the dev database on 24-11-2026. They change when `make synth` runs on a different corpus.
