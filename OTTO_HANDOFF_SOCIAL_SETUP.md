# Otto handoff: connect Facebook Page and Instagram to SparkPrep

Last updated: 18 December 2026
Owner: Legenddary Spark Force (the LSF Department)

## Goal

Make SparkPrep post to the **Legenddary SparkPrep** Facebook Page and its Instagram account.
We use **Upload-Post** for this. Upload-Post has its own Meta app, so the owner skips the Meta developer form.

## What is done

- Upload-Post support is live in SparkPrep.
- Dashboard panel: `https://107-173-86-88.sslip.io/api/second-brain/dashboard` → **LSF Social** → **Post to Facebook & Instagram without a Meta app (Upload-Post)**.
- The panel has: key field, **Save & check**, **Refresh connection**, **Disconnect**, and status.
- The selected Meta direct connection is still there as an option. It is collapsed and not needed.

## What is missing

1. The Instagram account is not a Business account yet.
2. The Instagram account is not linked to the Page yet.
3. Upload-Post is not set up: no API key saved in SparkPrep. No Facebook or Instagram account connected in Upload-Post.

Until all three are done, SparkPrep shows **Upload-Post not set**, **Facebook Page not connected**, **Instagram not connected**.
SparkPrep will not post to Facebook or Instagram.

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
| Plan | Free: 10 posts a month, 2 profiles, no card |
| SparkPrep dashboard | `https://107-173-86-88.sslip.io/api/second-brain/dashboard` |

## Safety rules for Otto

- Never ask for or type the owner's Instagram, Facebook or Zoho password in chat. The owner must log in.
- Never show or paste the Upload-Post API key in chat, a file, a log or a screenshot. The owner pastes it into the dashboard key field only.
- Never share a login code or magic link in chat. The owner opens the email.
- Do not send a post to the Page or Instagram unless the owner asks. After setup, one safe test post is allowed only if the owner asks for it.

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
9. Check that both accounts show as connected in Upload-Post.

## Step D: Save the key in SparkPrep

1. Open `https://107-173-86-88.sslip.io/api/second-brain/dashboard`. Log in as admin if it asks.
2. Go to **LSF Social**. Open the **Upload-Post** panel.
3. Paste the API key into **Upload-Post API key**. Click **Save & check**.
   - SparkPrep finds the Page and the Instagram account automatically.
4. The status must show: **Upload-Post key saved**, **Facebook Page connected**, **Instagram connected**, the Page name and the Instagram username.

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
- `upload_post.last_error` and `upload_post.token_error` empty

If the owner asks for a test post, use one short brand-safe post, then confirm it shows on the Page and Instagram.

## Common errors and fixes

| Message or problem | Fix |
| --- | --- |
| Instagram is already linked to another Facebook Page | Instagram → **Edit profile** → **Page** → **Disconnect**. Then do Step B again. |
| Meta says the Instagram account and Page need the same business portfolio | Open `https://business.facebook.com/settings` → **Accounts** → **Instagram accounts**. Add the Instagram account to the portfolio that holds the Page. |
| The Page is not in the list | Log in to Facebook as the account that owns the Page (Joshua Davis), not another account. |
| After connecting in Upload-Post, SparkPrep still says not connected | In SparkPrep, click **Refresh connection**. If it still fails, check the accounts are connected at `https://app.upload-post.com/manage-users`. |
| `last_error` mentions the key is not valid | Make a new key at `https://app.upload-post.com/api-keys` and save it again. |
| Instagram not visible in Upload-Post | The Instagram account must be Business or Creator and linked to the Page before Upload-Post can find it. |

## Notes

- A private Instagram account becomes public when it switches to Business.
- The Page still has no profile picture, cover photo or bio. This is optional and does not block posting.
- Direct Meta connection in SparkPrep is not needed. Keep it collapsed.
- If in doubt, read the live status in the dashboard first. It shows the true state.
