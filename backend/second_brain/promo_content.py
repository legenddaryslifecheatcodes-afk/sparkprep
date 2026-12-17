"""Ready-to-publish public content for the Promotions team.

Used as the rules-engine fallback when no AI model is available. The same shape
is requested from the free Groq model: real post text, video scripts, poster
briefs, forum posts and engagement replies for the public channels.
"""
from __future__ import annotations

PROMO_CHECK_LINK = "https://sparkprep.legenddary.com/audit"
PROMO_SITE_LINK = "https://sparkprep.legenddary.com"


def _item(channel, fmt, title, when, hook, body, cta, hashtags, asset, engagement):
    return {
        "channel": channel, "format": fmt, "title": title, "when": when, "hook": hook,
        "body": body, "cta": cta, "hashtags": hashtags, "asset": asset,
        "engagement": engagement, "status": "draft_ready",
    }


def promo_calendar() -> list[dict]:
    return [
        {"day": "Day 1", "channel": "tiktok", "deliverable": "30-second KDP cover rejection video", "goal": "Reach authors before they upload."},
        {"day": "Day 2", "channel": "facebook", "deliverable": "Free book check offer post", "goal": "Start conversations and free check signups."},
        {"day": "Day 3", "channel": "instagram", "deliverable": "Carousel: 5 reasons a cover fails", "goal": "Save and share the checklist."},
        {"day": "Day 4", "channel": "x", "deliverable": "Short offer post", "goal": "Reach authors posting about rejections."},
        {"day": "Day 5", "channel": "linkedin", "deliverable": "Post about the cost of a rejected launch", "goal": "Reach serious self-publishers."},
        {"day": "Day 6", "channel": "forum", "deliverable": "Helpful pre-upload checklist post", "goal": "Earn trust in author communities."},
        {"day": "Day 7", "channel": "youtube", "deliverable": "YouTube Shorts script and poster", "goal": "Expand reach with searchable video."},
    ]


def promo_public_content(agent_id: str) -> list[dict]:
    link = PROMO_CHECK_LINK
    if agent_id == "prm-1":
        return [
            _item(
                "tiktok", "video_script", "TikTok: Your KDP cover got rejected? Do this first",
                "Day 1, 7:00 PM local",
                "Your KDP cover got rejected? It is usually one of four things.",
                "0-3s: Show a blurred KDP rejection email and say: 'Your cover got rejected? It is usually one of four things.'\n"
                "3-15s: Show the cover. Point to bleed, spine width, trim size and image resolution.\n"
                "15-35s: Say: 'SparkPrep checks your cover and interior against the real KDP and IngramSpark rules. It shows the exact problem and how to fix it.'\n"
                "35-50s: Show a real SparkPrep check result and the fixed file export.\n"
                "50-55s: Say: 'Free KDP and IngramSpark book check before December 31, 2026. Link in bio.'\n"
                "55-60s: End card: SparkPrep logo and free check link.",
                f"Start the free book check: {link}",
                ["#selfpublishing", "#KDP", "#IngramSpark", "#bookcover", "#indieauthor"],
                "9:16 vertical video, captions on, real SparkPrep screen recording, blur all personal details. End card: dark navy background, gold SparkPrep logo, link in bio.",
                "Reply to every comment for the first hour. Ask: 'Which printer rejected your file?' Send the free check link to authors who describe a rejection.",
            ),
            _item(
                "youtube", "video_script", "YouTube Shorts: 4 reasons KDP rejects a book cover",
                "Day 7, 12:00 PM local",
                "Before you upload your book, check these four cover rules.",
                "0-2s: Headline on screen: '4 reasons KDP rejects a cover'.\n"
                "2-10s: Shot 1: bleed area on a cover mock-up. Voiceover: 'Missing bleed is a common reject.'\n"
                "10-18s: Shot 2: spine width calculator. Voiceover: 'A spine that is too wide or too narrow fails the printer check.'\n"
                "18-27s: Shot 3: low-resolution image zoom. Voiceover: 'Low DPI makes the cover fail.'\n"
                "27-36s: Shot 4: RGB vs CMYK. Voiceover: 'RGB files fail print checks. Use CMYK.'\n"
                "36-45s: Show SparkPrep dashboard and say: 'SparkPrep checks your cover and interior against KDP and IngramSpark rules and shows the exact fix. Free check before December 31, 2026. Link in the description.'",
                f"Free check: {link}",
                ["#Shorts", "#selfpublishing", "#KDP", "#IngramSpark", "#bookdesign"],
                "9:16 or 16:9 short video. Shot list: rejection headline, cover mock-up with bleed marks, spine width screen, DPI zoom, RGB/CMYK split screen, SparkPrep result screen, end card. Bold captions.",
                "Pin a comment with the free check link. Reply to questions with the exact printer rule and invite them to run the free check.",
            ),
            _item(
                "multi-channel", "poster", "Poster: Free KDP & IngramSpark book check",
                "Use on Facebook, Instagram, Pinterest and print flyers",
                "Find out what will fail before you upload.",
                "FREE KDP & INGRAMSPARK BOOK CHECK\n\n"
                "Before you upload, find out what will fail.\n"
                "SparkPrep checks your cover and interior against KDP and IngramSpark rules and shows exactly what to fix.\n\n"
                "Free before December 31, 2026.\nEmail only. No account.\n\n"
                f"Start at {link}",
                f"Scan the QR code or go to {link}",
                ["#selfpublishing", "#KDP", "#IngramSpark", "#indieauthor"],
                "Layout: dark navy background, large gold headline at top, SparkPrep logo, split image of a book cover with red error markers and a green fixed cover, three short fix labels, large gold CTA button and QR code to the free check link. Export 1080x1080, 1080x1350 and A3 print size.",
                "Pin the poster on the page. In comments, ask authors which printer they use and send the free check link.",
            ),
        ]
    if agent_id == "prm-2":
        return [
            _item(
                "facebook", "post", "Facebook: Free KDP & IngramSpark book check",
                "Day 2, 10:00 AM local",
                "Your book cover can be rejected before anyone sees your story.",
                "Your book cover can be rejected before anyone sees your story.\n\n"
                "Amazon KDP and IngramSpark reject files for technical reasons: wrong bleed, wrong spine width, low image resolution, RGB color instead of CMYK, or fonts that are not embedded.\n\n"
                "SparkPrep checks your cover and interior against the real printer rules and shows you the exact problem and how to fix it.\n\n"
                "The KDP & IngramSpark book check is free before December 31, 2026. Email only. No account needed.\n\n"
                f"Start here: {link}",
                f"Start the free check: {link}",
                ["#selfpublishing", "#KDP", "#IngramSpark", "#indieauthor", "#bookpublishing"],
                "Link preview image: the SparkPrep poster (1080x1080) with the headline 'Free KDP & IngramSpark book check'.",
                "Pin the post to the page. Reply to every comment. Ask: 'Which printer rejected your file?' Send the free check link.",
            ),
            _item(
                "instagram", "post", "Instagram carousel: 5 reasons a cover fails",
                "Day 3, 11:00 AM local",
                "Rejected cover? It is usually one of these five things.",
                "Rejected cover? It is usually one of these five things.\n\n"
                "1. Wrong bleed\n2. Wrong spine width\n3. Low image DPI\n4. RGB instead of CMYK\n5. Fonts not embedded\n\n"
                "SparkPrep checks your cover and interior against KDP and IngramSpark rules and shows what to fix.\n\n"
                "Free KDP & IngramSpark book check before December 31, 2026. Link in bio.",
                f"Tap the link in bio or go to {link}",
                ["#selfpublishing", "#KDP", "#IngramSpark", "#bookcover", "#indieauthor", "#writersofinstagram"],
                "Carousel: 5 slides at 1080x1350. Slide 1: rejected cover with red X and headline. Slides 2-4: one error per slide with a simple fix. Slide 5: free check CTA, link and SparkPrep logo. Use gold and dark navy brand colors.",
                "Reply to every comment with the free check link. Use the question sticker: 'What did your printer reject?'",
            ),
            _item(
                "x", "post", "X: Short KDP rejection post",
                "Day 4, 9:00 AM local",
                "KDP or IngramSpark rejected your book?",
                "KDP or IngramSpark rejected your book? Most rejects are bleed, spine width, DPI, RGB/CMYK or missing embedded fonts. SparkPrep checks your cover and interior against the real rules and shows the exact fix. Free check before Dec 31, 2026: " + link,
                f"Run the free check: {link}",
                ["#selfpublishing", "#KDP", "#IngramSpark"],
                "Attach the 1080x1080 poster graphic.",
                "Search posts about KDP and IngramSpark rejections. Reply with one useful tip and the free check link. Do not spam.",
            ),
            _item(
                "linkedin", "post", "LinkedIn: The real cost of a rejected book file",
                "Day 5, 8:30 AM local",
                "A rejected book file can cost an author weeks and a launch date.",
                "A rejected book file can cost an author weeks and a launch date.\n\n"
                "Self-published authors upload a cover and interior that look right on screen, then the printer rejects the file for bleed, spine width, resolution, color mode or embedded fonts.\n\n"
                "SparkPrep checks the files against Amazon KDP, IngramSpark, Barnes & Noble Press and Lulu requirements, shows the exact rule and region, and gives step-by-step fixes before upload.\n\n"
                "The KDP & IngramSpark book check is free before December 31, 2026. Email only, no account.\n\n"
                f"Try it here: {link}",
                f"Start the free check: {link}",
                ["#selfpublishing", "#publishing", "#indieauthors", "#bookproduction"],
                "Document post with the poster image and a short text card: 'Check before you upload.'",
                "Reply to comments with the printer rule and ask which stage of publishing they are in. Invite them to the free check.",
            ),
        ]
    if agent_id == "prm-3":
        return [
            _item(
                "forum", "forum_post", "Forum post: 5 pre-upload checks before KDP or IngramSpark",
                "Day 6, morning local time",
                "Before you upload your book, check these five things.",
                "I keep seeing authors get rejected right before launch. Before you upload, check these five things:\n\n"
                "1. Cover bleed: make sure the cover has the full bleed area.\n"
                "2. Spine width: match it to your page count and paper type.\n"
                "3. Image resolution: use 300 DPI images at final print size.\n"
                "4. Color mode: send print files in CMYK when the printer requires it.\n"
                "5. Embedded fonts: check that every font is embedded in the PDF.\n\n"
                "If you want a second look before you submit, SparkPrep has a free KDP & IngramSpark book check before December 31, 2026 (email only, no account): " + link + "\n\n"
                "Mods, please remove if this is not allowed.",
                f"Free check: {link}",
                ["#selfpublishing", "#KDP", "#IngramSpark"],
                "Text post. No image needed. Follow each forum's self-promotion rules and post only where a free tool is allowed.",
                "Answer every reply with a specific tip. Do not argue with negative comments. Ask which printer and which error message they have.",
            ),
            _item(
                "forum", "forum_post", "Forum reply: IngramSpark cover rejected? Start with these 3 checks",
                "Ongoing, reply when an author asks for help",
                "IngramSpark cover rejected? Start with these three checks.",
                "A few things to check first when IngramSpark rejects a cover:\n\n"
                "1. Trim size and cover size: the cover must match the exact trim size and page count.\n"
                "2. Spine width: use IngramSpark's own spine calculator for the paper type.\n"
                "3. Bleed and margins: check the template and keep text away from the cut line.\n\n"
                "If you share the exact error text, the community can help you narrow it down. SparkPrep also has a free check before December 31, 2026: " + link,
                f"Free check: {link}",
                ["#IngramSpark", "#selfpublishing", "#bookcover"],
                "Helpful text reply. Only include the SparkPrep link when the author asks for a tool or the community allows links.",
                "Follow up with the author. Ask if the fix worked. Do not send private messages without an invitation.",
            ),
            _item(
                "facebook", "engagement_reply", "Facebook engagement reply: Does this work for IngramSpark?",
                "Reply within 1 hour of comments",
                "Yes, the free check covers IngramSpark too.",
                "Yes, it checks your cover and interior against IngramSpark rules as well as KDP. It is free before December 31, 2026 and only needs your email. Start here: " + link + ". If you paste the exact error message, I can tell you what to check first.",
                f"Free check: {link}",
                ["#IngramSpark", "#selfpublishing"],
                "Reply as the SparkPrep page. Add the poster image only when the commenter asks what the check looks like.",
                "Ask which printer and which error they have. Reply again when they share the result.",
            ),
            _item(
                "instagram", "engagement_reply", "Instagram comment and DM reply",
                "Reply to comments and DMs daily",
                "Which printer are you using?",
                "Which printer are you using (KDP, IngramSpark, Barnes & Noble Press or Lulu)? SparkPrep checks your cover and interior against the printer's rules and shows the exact fix. Free check before December 31, 2026. Link in bio or here: " + link,
                f"Free check: {link}",
                ["#selfpublishing", "#KDP", "#IngramSpark"],
                "Reply in the comments. In the caption, pin a comment with the link.",
                "Use the question sticker. Reply to every new comment with a helpful answer, not a copied ad.",
            ),
            _item(
                "tiktok", "engagement_reply", "TikTok comment reply",
                "Reply to comments and video replies daily",
                "Try the free check before you upload.",
                "Short answer: check the bleed, spine width and DPI first. SparkPrep checks your cover and interior against KDP and IngramSpark rules and shows the exact fix. Free check before Dec 31, 2026. Link in bio.",
                f"Free check: {link}",
                ["#KDP", "#IngramSpark", "#selfpublishing"],
                "Record a 10-second video reply to good questions and show the SparkPrep result screen.",
                "Ask 'What error did you get?' and reply with one concrete fix.",
            ),
            _item(
                "x", "engagement_reply", "X reply when an author posts a KDP rejection",
                "Reply daily to relevant author posts",
                "That error is often a simple file rule.",
                "That error is often a simple file rule (bleed, spine width, DPI or color mode). If you want to see the exact problem before you upload, SparkPrep checks cover and interior against KDP and IngramSpark rules. Free check before Dec 31, 2026: " + link,
                f"Free check: {link}",
                ["#KDP", "#selfpublishing"],
                "Text reply. No image unless asked.",
                "Reply only to real author questions. Do not post the same link under unrelated posts.",
            ),
            _item(
                "youtube", "engagement_reply", "YouTube comment reply",
                "Pin and reply within 24 hours",
                "The exact fix depends on the error.",
                "Thanks for asking. The exact fix depends on the rule the printer failed: bleed, spine width, DPI, color mode or embedded fonts. SparkPrep checks your file against KDP and IngramSpark rules and shows the rule and the fix. Free check before December 31, 2026: " + link,
                f"Free check: {link}",
                ["#Shorts", "#selfpublishing"],
                "Pin the free check link in the top comment and reply to questions there.",
                "Ask commenters to share the exact error text. Reply with one concrete next step.",
            ),
            _item(
                "linkedin", "engagement_reply", "LinkedIn comment reply",
                "Reply within 2 hours on publishing days",
                "Start with the printer rule, then fix one item at a time.",
                "Start with the printer rule, then fix one item at a time. SparkPrep checks the cover and interior against KDP and IngramSpark requirements and shows exactly what to change. The KDP & IngramSpark book check is free before December 31, 2026: " + link,
                f"Free check: {link}",
                ["#selfpublishing", "#publishing"],
                "Reply as the SparkPrep page. Keep the tone professional and helpful.",
                "Ask which publishing stage the author is in. Offer the free check only when it fits the question.",
            ),
        ]
    return []
