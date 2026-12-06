# make-verified-social-posting

**Saves:** Meta's developer-app setup, app review and business verification (needed before an app of your own may publish for accounts that are not its own testers), LinkedIn's Community Management API application, and the monthly fee of a "managed OAuth" or social-API service. No paid provider needed.
**Insight:** Make.com's built-in apps for Instagram for Business, Facebook Pages, LinkedIn and YouTube are already reviewed and verified by those platforms, and they work on Make's free plan. Put them behind ONE webhook with a router and you have your own posting API: an agent sends JSON, Make posts through its verified connection. A webhook trigger runs instantly (the free plan's 15-minute interval only applies to schedules), and one scenario with many routes stays inside the free plan's two-active-scenario limit.

## Goal

An agent or script posts text, images, video, reels and link posts to your LinkedIn company page, Facebook Page and Instagram business account (YouTube as a draft route) from one content queue, by calling one URL that you own.

## What works where (checked 2026-12-06)

| Platform | Make app (verified connection) | Routes in this pack | Status |
|---|---|---|---|
| LinkedIn company page | LinkedIn | text, article/link, image, video, delete | proven: module settings exported from a scenario that posts in production |
| Facebook Page | Facebook Pages | text, photos, video, reel | proven, same way |
| Instagram business account | Instagram for Business (Facebook login) | photo, reel | **draft**: module names exist in Make's catalogue; not imported by us yet |
| YouTube | YouTube | upload video | **draft**, separate file; free plan caps a file at 5 MB, so only tiny clips fit without a paid plan |
| X | none | none | Make retired its native X app in 2025. X needs your own developer app and API plan; not in this pack |
| TikTok | only "TikTok Campaign Management" (ads) | none | no posting module; needs TikTok's own Content Posting API approval; not in this pack |

Requirements on the platform side (theirs, not Make's): the Instagram account must be a Business account linked to a Facebook Page you manage (Creator accounts are not supported by this Make app); you must be an admin of the LinkedIn page and the Facebook Page.

## Make's free plan, honestly

- 1,000 credits a month, 2 active scenarios, 15-minute minimum interval for **scheduled** scenarios, 5 MB maximum file size. Source: make.com/en/pricing (check it; plans change).
- One post through this scenario costs about 3 credits (webhook trigger, the app module, the webhook response; the router and its filters are not billed). So roughly **330 posts a month** on the free plan.
- Beyond the limit Make pauses the scenario until the next month or until you upgrade (Core plan, about USD 9 to 11 a month at the time of writing). `social_post.py` keeps its own credit count and refuses to pass 1,000 a month unless you raise `MAKE_SOCIAL_MONTHLY_CREDITS`.
- Media is passed **by URL**: host the image or video at a public https URL first.

## Routes (free first)

1. `make-free` (free tier): import `blueprints/all-in-one.json` into your Make account, connect your accounts in Make's own sign-in windows, post with `code/social_post.py`.

## Steps

1. Create a free account at make.com. Create a scenario, open the `...` menu, **Import blueprint**, choose `blueprints/all-in-one.json` (or `linkedin-facebook.json` for only the proven routes).
   Fill your ids in first if you like: `python3 code/make_blueprints.py --token <long random> --linkedin-org <id> --facebook-page <id> --out mine/`, then `python3 code/validate_blueprint.py mine/all-in-one.json --online --strict`.
2. Click the webhook module, **Add** a webhook, copy its URL. Click each app module once and pick (or create) the connection: Make opens LinkedIn's / Facebook's own sign-in. Pick your page / account where a field shows `REPLACE_...`.
3. In the scenario settings switch it **on** ("Immediately as data arrives").
4. Keep the URL and token out of chat and files: `export MAKE_SOCIAL_HOOK=...` and `export MAKE_SOCIAL_TOKEN=...` (or your secrets manager).
5. Dry run: `python3 code/social_post.py post linkedin.text --text "Hello"` prints what would be sent. Add `--live` to post.
6. Queue: fill `queue.csv` (see `outcome/fixtures/queue.csv`), run `python3 code/social_post.py queue queue.csv` (dry), then `--live`. Put that line in cron for scheduled posting; rows with a future `scheduled_at` wait.
7. `python3 code/social_post.py budget` shows credits used and posts left this month.

## Actions

`linkedin.text`, `linkedin.article` (link + title), `linkedin.image`, `linkedin.video`, `linkedin.delete`, `facebook.text`, `facebook.photos` (several URLs separated by `|`), `facebook.video`, `facebook.reel`, `instagram.photo`, `instagram.reel`, `youtube.video`.
JSON fields: `action`, `token`, `text`, `image_url`, `video_url`, `title`, `link`, `link_title`, `link_description`, `alt_text`, `post_id`, `privacy`.

## Edge cases

- The answer is the plain word `Accepted`: no route ran. The scenario is off, the token is wrong, or the action name matched no route.
- A draft route fails to import or shows an empty field: delete that module, add the same module from Make's app list (2 minutes), map `image_url` / `video_url` and `text`. Tell us what the real field names were.
- Instagram needs JPEG images at a public URL and an aspect ratio between 4:5 and 1.91:1; reels need MP4/H.264. The platform rejects others with an error you will see in the scenario's run log.
- Platform limits still apply (for example Instagram's API limit of posts per 24 hours per account, LinkedIn's daily limits). Keep the queue human-paced.
- Caption limits enforced by the client: LinkedIn 3,000, Instagram 2,200 characters.

## Don'ts

- Don't share one Make account's connections with other people or resell them; each business connects its own accounts in its own Make account.
- Don't open several free Make accounts to multiply the free credits.
- Don't post for an account you do not manage, and don't use this for spam: the platforms' rules and rate limits apply to every post.
- Don't publish the webhook URL. Anyone who has it and the token can post as you. Rotate both if they leak (new webhook, new token).

## Evidence

See `examples/live-2026-12-06.md`: a production scenario built from the proven blueprint answered a read-only call today; module names verified against Make's catalogue; the client ran end to end against the local stand-in. Importing the all-in-one file into a Make account and a real post were not run for this version.
