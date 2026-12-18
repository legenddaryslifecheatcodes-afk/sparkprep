# Otto handoff: connect LSF social channels to SparkPrep

Last updated: 18 December 2026
Owner: Legenddary Spark Force (the LSF Department)

## Goal

Make SparkPrep publish posts to the **Legenddary SparkPrep** social accounts: Facebook Page, Instagram, TikTok, X, YouTube and LinkedIn.
We use **Upload-Post** for this. Upload-Post has its own approved apps, so the owner skips Meta and other developer forms.

The owner signs up for new accounts. After that, the LSF Department posts to them from SparkPrep with no extra setup.

## What is done

- Upload-Post support is live in SparkPrep for all six channels.
- Dashboard panel: `https://107-173-86-88.sslip.io/api/second-brain/dashboard` → **LSF Social** → **Post to Facebook, Instagram, TikTok, X, YouTube & LinkedIn without developer apps (Upload-Post)**.
- The panel has: key field, **Save & check**, **Refresh connection**, **Disconnect**, and one status pill per channel.
- Posting rules:
  - Text posts: Facebook, X, LinkedIn.
  - Photo posts: Facebook, Instagram, TikTok, X, LinkedIn.
  - Video posts: Facebook, Instagram, TikTok, X, YouTube, LinkedIn.
  - YouTube needs a public video URL.
  - Instagram and TikTok need a public image or video URL.
- The selected Meta direct connection is still there for Facebook and Instagram. It is collapsed and not needed.

## What is missing

1. The Instagram account is not a Business account yet.
2. The Instagram account is not linked to the Page yet.
3. Upload-Post is not set up: no API key saved in SparkPrep. No account connected in Upload-Post.
4. TikTok, X, YouTube and LinkedIn accounts are not connected yet. The owner must sign up for them first if they do not exist.

Until the key is saved and accounts are connected, SparkPrep shows **Upload-Post not set** and **not connected** for each channel.
SparkPrep will not post to any channel.

## Facts Otto needs

| Item | Value |
| --- | --- |
| Facebook Page | Legenddary SparkPrep |
| Page ID | `61597659213820` |
| Page website | `https://sparkprep.legenddary.com` |
| Page owner (Facebook account) | Joshua Davis (`61597822256773`) |
| Upload-Post login email | `owner@legenddary.com` |
| Zoho mail (for the magic link) | `https://mail.zoho.com` |
| Upload-Post login page | `https://app.upload-post.com/login` |
| Upload-Post API keys page | `https://app.upload-post.com/api-keys` |
| Upload-Post accounts page | `https://app.upload-post.com/manage-users` |
| Plan | Free: 10 posts a month across all connected platforms, 2 profiles, no card. TikTok posting needs a paid plan (Basic from $24/month, or $16/month billed yearly). |
| SparkPrep dashboard | `https://107-173-86-88.sslip.io/api/second-brain/dashboard` |

## Safety rules for Otto

- Never ask for or type the owner's passwords in chat. The owner must log in.
- Never show or paste the Upload-Post API key in chat, a file, a log or a screenshot. The owner pastes it into the dashboard key field only.
- Never share a login code or magic link in chat. The owner opens the email.
- Do not send a post unless the owner asks. After setup, one safe test post is allowed only if the owner asks for it.

## Step A: Make Instagram a Business account

Do this on a phone in the Instagram app. On a laptop, use `https://www.instagram.com` and the same menu names with clicks instead of taps.

1. Log in to the Instagram account that will belong to the Page.
2. Tap the profile picture at the bottom right.
3. Tap the menu (three lines) at the top right. **Settings and activity** opens.
4. Scroll to **For professionals**. Tap **Account type and tools**.
5. Tap **Switch to professional account**.
6. Tap a category (for example **Software** or **Business**).
7. Tap **Switch to professional account** again (or **Next**).
8. Tap **Business**. Tap **Next**.
9. Tap **Don't use my contact info** (or add an email and tap **Next**).
10. Tap **Log in to Facebook**. Log in as the Page owner if it asks.
11. If Instagram asks, tap **Continue**.
12. Find **Legenddary SparkPrep**. Tap it. Tap **Connect** or **Continue**.

If the account is already a Creator account:
**Settings and activity** → **Account type and tools** → **Account type** → **Switch account type** → **Switch to Business account** → **Next**. Then do steps 10 to 12 above.

Result: the Instagram profile shows a professional dashboard.

## Step B: Link Instagram to the Page

If the Page was already linked in Step A, skip this step.

1. Open the Instagram profile. Tap **profile picture** → **Edit profile**.
2. Scroll to **Public business information**. Tap **Page**.
3. Tap **Connect or create**. Tap **Continue**.
4. Tap **Log in to Facebook**. Log in as the Page owner if it asks.
5. Tap **Legenddary SparkPrep**. Tap **Connect**.
6. Check: **Edit profile** → **Public business information** shows **Legenddary SparkPrep** next to **Page**.

## Step C: Set up Upload-Post

1. Open `https://app.upload-post.com/login`.
2. Type `owner@legenddary.com`. Click **Send magic link**.
3. Open Zoho mail at `https://mail.zoho.com`. Open the new email from Upload-Post. Click the sign-in link.
4. Open `https://app.upload-post.com/api-keys`. Click **Generate New API Key**. Copy the key.
5. Open `https://app.upload-post.com/manage-users`.
6. Find **Facebook** and click **Connect**. Log in as the Page owner and allow access.
7. Pick the **Legenddary SparkPrep** Page and confirm.
8. Find **Instagram** and click **Connect**. Log in to the Instagram account and click **Allow**.
9. Connect the other accounts the owner has signed up for: **TikTok**, **X**, **YouTube**, **LinkedIn**.
   - For **LinkedIn**, also pin the **Legenddary SparkPrep** company Page in the LinkedIn card. If no Page is pinned, SparkPrep picks the Page whose name contains SparkPrep or Legenddary, so posts go to the Page and not the personal profile.
   - TikTok posting needs an Upload-Post paid plan. Connecting TikTok on the free plan will not allow posts.
10. Check that the accounts show as connected in Upload-Post.

## Step D: Save the key in SparkPrep

1. Open `https://107-173-86-88.sslip.io/api/second-brain/dashboard`. Log in as admin if it asks.
2. Go to **LSF Social**. Open the **Upload-Post** panel.
3. Paste the API key into **Upload-Post API key**. Click **Save & check**.
   - SparkPrep finds the Page, Instagram, TikTok, X, YouTube and LinkedIn accounts automatically.
4. The status must show **Upload-Post key saved** and **connected** for each channel that is connected. It also shows the account names.
   - If a channel is not connected in Upload-Post, its pill shows **not connected**. Connect it in Upload-Post, then click **Refresh connection**.

Command equivalent (for Otto, with the owner's admin session):
- Save key: `POST /api/second-brain/social/uploadpost/config` with body `{"api_key": "<key>"}`.
- Refresh later: same route with body `{}`.
- Read status: `GET /api/second-brain/social` → section `upload_post`.
- Disconnect: `POST /api/second-brain/social/uploadpost/disconnect`.

The key is stored encrypted and is never shown again.

## Step E: Verify

`GET /api/second-brain/social` must show:

- `upload_post.configured` = `true`
- `upload_post.facebook_connected` = `true`
- `upload_post.page_id` = `61597659213820`
- `upload_post.page_name` = `Legenddary SparkPrep`
- `upload_post.instagram_connected` = `true`
- `upload_post.ig_username` = your Instagram handle
- `upload_post.connected_channels` = the channels connected in Upload-Post, for example `["facebook", "instagram", "tiktok", "x", "youtube", "linkedin"]`
- `upload_post.accounts` = account names for each connected channel
- `upload_post.linkedin_page_id` and `upload_post.linkedin_page_name` = the SparkPrep LinkedIn Page, when LinkedIn is connected
- `upload_post.last_error` and `upload_post.token_error` empty

If the owner asks for a test post, use one short brand-safe post, then confirm it shows on the chosen channel.

## Common errors and fixes

| Message or problem | Fix |
| --- | --- |
| Instagram is already linked to another Facebook Page | Instagram → **Edit profile** → **Page** → **Disconnect**. Then do Step B again. |
| Meta says the Instagram account and Page need the same business portfolio | Open `https://business.facebook.com/settings` → **Accounts** → **Instagram accounts**. Add the Instagram account to the portfolio that holds the Page. |
| The Page is not in the list | Log in to Facebook as the account that owns the Page (Joshua Davis), not another account. |
| After connecting in Upload-Post, SparkPrep still says not connected | In SparkPrep, click **Refresh connection**. If it still fails, check the accounts are connected at `https://app.upload-post.com/manage-users`. |
| `last_error` mentions the key is not valid | Make a new key at `https://app.upload-post.com/api-keys` and save it again. |
| Instagram not visible in Upload-Post | The Instagram account must be Business or Creator and linked to the Page before Upload-Post can find it. |
| LinkedIn is connected, but no LinkedIn Page matched SparkPrep | In Upload-Post **Manage Users** → **LinkedIn**, pin the **Legenddary SparkPrep** company Page, then click **Refresh connection** in SparkPrep. Without a Page pin, SparkPrep uses the Page named SparkPrep or Legenddary, or posts to the member profile. |
| TikTok returns "needs a paid plan" | The Upload-Post free plan does not include TikTok posting. Upgrade to Basic ($24/month, or $16/month billed yearly) or post to another connected channel. |
| Post says "needs a public image or video URL" | Add a media link in the Promotions item before publishing. Instagram and TikTok need an image or video URL. YouTube needs a video URL (.mp4, .mov, .m4v or .webm). |
| Free plan reached 10 posts for the month | Wait for the next month or upgrade the Upload-Post plan. |

## Notes

- A private Instagram account becomes public when it switches to Business.
- The Page still has no profile picture, cover photo or bio. This is optional and does not block posting.
- Direct Meta connection in SparkPrep is not needed. Keep it collapsed.
- If in doubt, read the live status in the dashboard first. It shows the true state.
