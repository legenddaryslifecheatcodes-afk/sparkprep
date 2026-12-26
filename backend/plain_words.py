"""Plain English for the owner's pages (owner, 2026-12-26: "I need to be able to see exactly what the issue was,
exactly what was going on ... said to me in plain English, not in Ingram Sparks kind of talk").

Turns the technical records behind "Trouble people hit" (site_insights.py) and "Unsolved cases" (server.py) into:
what happened, whose problem it is, and what to do next. No database and no AI in here: the same record always
gives the same words, and anything unknown says so instead of guessing. The technical record stays next to it.
"""
import re

SITE, LOOK, NORMAL = "site", "look", "normal"
BADGE = {SITE: "Needs fixing", LOOK: "Worth a look", NORMAL: "Nothing is broken"}

# What the person was doing, as the end of "Someone was trying to ...".
DOING = {
    "AI cover designer": "design a cover with the AI", "AI cover art": "have the AI paint a cover picture",
    "AI writing help": "get writing help from the AI", "AI helper": "use one of the AI helpers",
    "Free check: start": "start the free check", "Free check: upload": "upload a file for the free check",
    "Free check: unlock results": "see the results of the free check", "Free check": "use the free check",
    "Audit payment page": "pay for an audit", "Sign up": "make an account", "Log in": "log in",
    "Account": "use their account", "Payment": "pay", "Export / download": "download their finished book",
    "Book upload": "upload a file for their book", "Book editor": "work on their book",
    "Interior Studio": "work on the inside pages of their book", "Author Studio upload": "save a file in their library",
    "Author Studio": "use the members' section", "Printer specs": "look up printer sizes",
    "Email sign-up": "join the email list", "Free ebook check": "check an ebook", "Assistant": "talk to the SparkPrep Assistant",
}


def _doing(where: str) -> str:
    return DOING.get(where) or "use the site"


def _say(title, what, whose, todo):
    return {"title": title, "what": what, "whose": whose, "badge": BADGE[whose], "todo": todo}


_NOTHING = "Nothing to do."


def explain_trouble(where: str, status: int, message: str = "", kinds=()) -> dict:
    """One line of the trouble list, in plain English."""
    msg, low, kinds = (message or "").strip(), (message or "").lower(), set(kinds or ())
    doing = _doing(where)
    ai = where.startswith("AI ")

    # ---- the browser told us, not the server ----
    if "offline" in kinds:
        return _say("Their device couldn't reach SparkPrep",
                    "Someone's phone or computer lost its connection to the site for a moment. That's usually weak internet, "
                    "or it hit during the minute or two when the site was updating.",
                    LOOK, "Nothing to do for one or two. If many people get this in the same hour, the site was down: tell Claude.")
    if "crash" in kinds or "page_error" in kinds or (not status and not where.startswith("Free")):
        if "chunk" in low or "dynamically imported module" in low or "loading css" in low:
            return _say("They had an old copy of the site open",
                        "Someone had SparkPrep open while a new version went live, so a page they clicked was gone. "
                        "Refreshing the page fixes it.", NORMAL, _NOTHING)
        if "resizeobserver" in low or low in ("script error.", "script error") or "extension" in low:
            return _say("A harmless hiccup in their browser",
                        "Their browser or one of its add-ons complained about something. The page kept working.", NORMAL, _NOTHING)
        if "crash" in kinds:
            return _say("A page broke while someone was on it",
                        "The page stopped working and they saw an error instead.", SITE,
                        "Tell Claude. The page and the exact error are in the details below.")
        return _say("Something on a page didn't work right",
                    "A piece of a page failed. The person may not have noticed.", LOOK,
                    "Tell Claude if it shows up more than once.")

    # ---- the server answered with a problem ----
    if ai and status in (502, 503):
        if "done all it can for today" in low:
            return _say("The free AI used up its share for the day",
                        f"Someone was trying to {doing}, but the AI had already done all it can for one day. "
                        "The site told them when it starts again.",
                        LOOK, "If this happens often, that's good news: a lot of people want it. We can talk about giving it more room.")
        return _say("The AI didn't answer",
                    f"Someone was trying to {doing} and the AI wasn't working. They got a message instead of a result.",
                    SITE, "Tell Claude. The AI should always answer.")
    if status == 422 and "couldn't paint" in low:
        return _say("The AI wouldn't paint that picture",
                    "The AI has rules about what it will draw, and this description broke one. The site asked them to say it "
                    "another way.", NORMAL, _NOTHING)
    if status == 401:
        if where == "Log in" or "email or password" in low:
            return _say("Wrong email or password", "Someone typed the wrong email or password when logging in.", NORMAL,
                        "Nothing to do. If a customer writes to you about it, send them to \"Forgot password\".")
        return _say("They weren't logged in",
                    f"Someone was trying to {doing} without being logged in, or their login had run out. The site asked them to log in.",
                    NORMAL, _NOTHING)
    if status == 402:
        return _say("They reached something you have to pay for",
                    f"Someone was trying to {doing} and got to the point where it costs money or credits. The site showed them the price.",
                    NORMAL, "Nothing is broken. These people were interested enough to get that far.")
    if status == 403:
        if "offer" in low or "open house" in low or "results on screen" in low or "first 100" in low or "owner" in low or "admin" in low:
            return _say("Something that isn't open to them",
                        f"Someone was trying to {doing}, but that part is only for some people. The site told them so.", NORMAL, _NOTHING)
        return _say("The site said they aren't allowed",
                    f"Someone was trying to {doing} and the site turned them away. Usually it's a book that belongs to another account.",
                    LOOK, "Nothing to do for one. If a customer writes to you about it, tell Claude.")
    if status == 404:
        return _say("They looked for something that's gone",
                    f"Someone was trying to {doing}, but the file or page isn't there any more. Files are erased when their time is up, "
                    "and old links stop working.", LOOK, "Nothing to do for one. If it keeps coming back on the same page, tell Claude.")
    if status == 409:
        return _say("They had already done that",
                    f"Someone was trying to {doing}, but it was already done or already running. The site told them.", NORMAL, _NOTHING)
    if status == 410:
        return _say("The time for that had run out",
                    f"Someone was trying to {doing}, but the offer or the time for it was over. The site told them.", NORMAL, _NOTHING)
    if status == 413:
        return _say("Their file was too big", "Someone uploaded a file that's bigger than the site takes. The site told them the limit.",
                    NORMAL, "Nothing to do for one. If many people hit this, we should take bigger files.")
    if status == 429:
        return _say("They went too fast",
                    f"Someone was trying to {doing} many times in a short while. The site asked them to wait a little.", NORMAL, _NOTHING)
    if status in (400, 415, 422):
        if "unsupported file type" in low or "can't be stored" in low or "file type" in low:
            return _say("They uploaded the wrong kind of file",
                        "Someone picked a kind of file SparkPrep can't read. The site told them which kinds work.",
                        LOOK, "If the same kind of file keeps showing up, we should learn to read it.")
        if "already registered" in low:
            return _say("They already have an account", "Someone tried to make an account with an email that already has one.",
                        NORMAL, "Nothing to do. They can log in, or use \"Forgot password\".")
        if "couldn't" in low or "could not" in low:
            return _say("SparkPrep couldn't read their file",
                        f"Someone was trying to {doing} and SparkPrep couldn't open or read what they gave it. The file may be damaged, "
                        "or it may be a kind we should learn.", LOOK, "Tell Claude if it happens more than once.")
        return _say("Something was missing or typed wrong",
                    f"Someone was trying to {doing} and left something out or typed something the site couldn't use. The site told them what.",
                    NORMAL, "Nothing to do for one. If many people get stuck in the same spot, that spot is confusing and we should fix it.")
    if status in (502, 504):
        return _say("The site took too long to answer",
                    f"Someone was trying to {doing} and the site was too busy or restarting. Trying again usually works.",
                    LOOK, "Tell Claude if you see more than two of these in a day.")
    if status == 507:
        return _say("SparkPrep's storage was full", f"Someone was trying to {doing}, but there was no room to save the file.",
                    SITE, "Tell Claude right away.")
    if status == 503:
        return _say("That part of the site was busy or off",
                    f"Someone was trying to {doing} and it wasn't available. The site asked them to try again.", SITE, "Tell Claude.")
    if status >= 500:
        if where in ("Payment", "Audit payment page"):
            return _say("A payment didn't go through on our side",
                        "Someone was trying to pay and the payment page didn't work. This one can cost you a sale.", SITE,
                        "Tell Claude right away.")
        return _say("SparkPrep broke",
                    f"Someone was trying to {doing} and the site failed. It wasn't anything they did.", SITE,
                    "Tell Claude. The exact error is in the details below.")
    return _say("Something went wrong", f"Someone was trying to {doing} and the site gave them an error we don't have plain words for yet.",
                LOOK, "Tell Claude, so we can add it here.")


# ---- failures on the server that no visitor saw ----
_STAGES = (
    ("export", "Making a finished book file"), ("autofix", "Fixing a book on its own"), ("auto_fix", "Fixing a book on its own"),
    ("repair", "Fixing a book on its own"), ("scan", "Checking a file"), ("analy", "Checking a file"), ("audit", "Checking a file for the audit"),
    ("template", "Reading a printer's template"), ("interior", "Working on a book's inside pages"), ("cover", "Working on a book's cover"),
    ("email", "Sending an email"), ("payment", "Handling a payment"), ("stripe", "Handling a payment"), ("backup", "Saving the nightly safety copy"),
    ("ebook", "Checking an ebook"), ("unsolved", "Writing down an unsolved case"), ("ai", "Using the AI"),
)


def explain_failure(stage: str, error_type: str = "", message: str = "") -> dict:
    low = (stage or "").lower()
    job = next((words for key, words in _STAGES if key in low), "A job behind the scenes")
    why = f"{error_type} {message}".lower()
    if "timeout" in why or "timed out" in why or "too long" in why:
        cause = "It took too long and was stopped."
    elif "memory" in why:
        cause = "The server ran out of room to work, usually because of a very big file."
    elif "nosuchfile" in why or "filenotfound" in why or "no such file" in why:
        cause = "The file it needed wasn't there any more."
    elif "password" in why or "encrypt" in why:
        cause = "The file was locked with a password."
    elif "pdf" in why or "corrupt" in why or "cannot identify" in why:
        cause = "The file was damaged or made in a way SparkPrep couldn't read."
    elif "connect" in why or "network" in why:
        cause = "Another service SparkPrep needs didn't answer."
    else:
        cause = "It stopped with an error. The exact words are in the details."
    return {"title": f"{job} failed", "what": cause}


# ---- unsolved cases ----
# id -> (what's wrong, why a printer cares, why SparkPrep couldn't fix it by itself, what solves it, who has to act)
YOU, US = "author", "sparkprep"
_ISSUES = {
    "dpi": ("The picture is too small for the size it has to print at.", "It would come out blurry on paper.",
            "Nobody can add detail that isn't in the picture. SparkPrep can only make it bigger, not sharper.",
            "The author sends a bigger copy of the picture.", YOU),
    "colorspace": ("The colors are the kind made for screens, not for printing.", "Printed colors can look duller than on the screen.",
                   "SparkPrep normally changes this by itself, so this one needs a look.", "SparkPrep has to learn what was different about this file.", US),
    "transparency": ("Parts of the picture are see-through.", "Some printers print see-through parts wrong or turn the file down.",
                     "SparkPrep normally flattens this by itself, so this one needs a look.", "SparkPrep has to learn what was different about this file.", US),
    "total_ink_coverage": ("The dark parts use more ink than the printer allows.", "Too much ink smears, stays wet and can get the file turned down.",
                           "SparkPrep normally lowers the ink by itself, but this file still came out over the limit.",
                           "SparkPrep has to bring the ink down further on this kind of file.", US),
    "fonts_not_embedded": ("The file doesn't carry its own lettering inside it.", "The printer would swap in a different font, and words can move or change.",
                           "The font wasn't in the file and SparkPrep didn't have it.",
                           "The author saves the file again with the fonts included, or SparkPrep turns the letters into shapes.", US),
    "font_license_restricted": ("One of the fonts is marked \"not allowed to be put inside a file\" by the company that made it.",
                                "Printers can turn a file down over that.", "Changing the font would change how the author's book looks, so SparkPrep won't do it without asking.",
                                "The author picks a different font.", YOU),
    "icc_profile_missing": ("The file doesn't say how its colors should be read.", "The printer has to guess, so colors can shift.",
                            "SparkPrep normally adds this by itself, so this one needs a look.", "SparkPrep has to learn what was different about this file.", US),
    "pdfx1a_not_declared": ("The file isn't marked as the kind printers ask for.", "Some printers turn it down for that.",
                            "SparkPrep normally makes this kind of file by itself, so this one needs a look.", "SparkPrep has to learn what was different about this file.", US),
    "live_transparency_detected": ("There are still see-through layers in the finished file.", "Some printers print them wrong or turn the file down.",
                                   "SparkPrep normally flattens them by itself, but some were left in this file.", "SparkPrep has to flatten this kind of file better.", US),
    "layers_detected": ("The file has hidden layers in it.", "The printer might print something that was meant to stay hidden.",
                        "SparkPrep normally removes them by itself, but some were left in this file.", "SparkPrep has to learn what was different about this file.", US),
    "rgb_color_in_final": ("Some screen colors were left in the finished file.", "Those spots can print in the wrong color.",
                           "SparkPrep normally changes every color by itself, but missed some here.", "SparkPrep has to catch this kind of color too.", US),
    "pdf_unreadable": ("SparkPrep couldn't open the file.", "If we can't open it, the printer may not be able to either.",
                       "The file is damaged, locked with a password, or made in an unusual way.", "The author saves a fresh copy and uploads it again.", YOU),
    "interior_page_size_mismatch": ("The pages aren't the size the author picked for the book.", "The printer would turn it down, or the pages would print off-center.",
                                    "SparkPrep wasn't sure it could change the page size without cutting something off.",
                                    "The author picks the book size that matches the pages, or SparkPrep resizes the pages safely.", US),
    "interior_safety_margin": ("Words or pictures sit too close to the edge of the page.", "The printer trims the edge, so something could get cut off.",
                               "Moving everything in would make the text smaller or change the pages, so SparkPrep wouldn't do it when it couldn't do it cleanly.",
                               "The margins get made wider, by the author or by SparkPrep.", US),
    "cover_size": ("The cover isn't the right size for this book.", "The printer would turn it down, or the spine would land in the wrong spot.",
                   "Stretching a cover can cut off words or bend the picture, so SparkPrep wouldn't do it when the shape was too different.",
                   "The cover gets made again at the right size. The Cover Studio does that for free.", YOU),
    "cover_safety_margin": ("Words on the cover sit too close to the edge.", "They could get cut off when the book is trimmed.",
                            "The words are part of the picture, so SparkPrep couldn't move them on their own.",
                            "The author moves the words in, or SparkPrep shrinks the art a little.", US),
    "cover_spine_text_forbidden": ("There are words on the spine, but the book is too thin for that.", "The printer doesn't allow words on a spine this thin.",
                                   "The words are part of the picture, so SparkPrep couldn't take them off.", "The author takes the words off the spine.", YOU),
    "cover_spine_text_margin": ("The words on the spine are too close to the folds.", "They could wrap onto the front or back cover.",
                                "The words are part of the picture, so SparkPrep couldn't make just them smaller.",
                                "The spine words get made smaller, by the author or by SparkPrep.", US),
    "cover_template_leftovers": ("Guide lines from the printer's template were left on the cover.", "They'd print on the book.",
                                 "SparkPrep couldn't take them off without touching the art behind them.", "The author hides the template layer and saves again.", YOU),
    "cover_jacket_fold": ("Something important sits right on a fold of the dust jacket.", "It would bend around the edge of the book.",
                          "It's part of the picture, so SparkPrep couldn't move it on its own.", "The author moves it off the fold.", YOU),
    "cover_isbn_mismatch": ("The book number on the cover isn't the same as the one typed in for the book.", "Stores would list the wrong book.",
                            "Only the author knows which number is right.", "The author tells us the right number.", YOU),
    "spine_width_needed": ("SparkPrep needs the spine width from the printer's own cover template.", "For hardcovers the printer sets that number, and a guess can ruin the cover.",
                           "SparkPrep won't guess it.", "The author types in the spine width from the printer's template.", YOU),
}
_ALIASES = {"resolution_too_low": "dpi", "resolution_marginal": "dpi", "wrong_color_space": "colorspace", "unflattened_transparency": "transparency",
            "pdfx1a_missing_output_intent": "icc_profile_missing", "pdf_x1a_export": "pdfx1a_not_declared", "bleed_dimension_mismatch": "cover_size"}
_BY_TITLE = (  # older cases kept a title but no id
    ("resolution", "dpi"), ("dpi", "dpi"), ("ink", "total_ink_coverage"), ("licen", "font_license_restricted"), ("font", "fonts_not_embedded"),
    ("isbn", "cover_isbn_mismatch"), ("spine width", "spine_width_needed"), ("spine text", "cover_spine_text_margin"), ("template", "cover_template_leftovers"),
    ("transparen", "live_transparency_detected"), ("layer", "layers_detected"), ("rgb", "rgb_color_in_final"), ("color space", "colorspace"),
    ("pdf/x", "pdfx1a_not_declared"), ("page size", "interior_page_size_mismatch"), ("margin", "interior_safety_margin"), ("safe", "cover_safety_margin"),
    ("exact size", "cover_size"), ("cover size", "cover_size"), ("couldn't open", "pdf_unreadable"),
)
_PRINTERS = {"kdp": "Amazon KDP", "ingramspark": "IngramSpark", "ingram_spark": "IngramSpark", "lulu": "Lulu", "bn_press": "Barnes & Noble Press",
             "barnes_noble": "Barnes & Noble Press", "bn": "Barnes & Noble Press"}
_BINDINGS = {"paperback": "paperback", "hardcover_case": "hardcover", "hardcover_jacket": "hardcover with a dust jacket"}
_PARTS = {"full_wrap": "the full cover", "case_wrap": "the hard cover", "front_cover": "the front cover", "back_cover": "the back cover",
          "spine": "the spine", "interior": "the inside pages"}


def _issue_id(item: dict) -> str:
    fid = (item.get("id") or "").lower()
    fid = _ALIASES.get(fid, fid)
    if fid in _ISSUES:
        return fid
    title = (item.get("title") or "").lower()
    return next((k for word, k in _BY_TITLE if word in title), "")


def explain_issue(item: dict) -> dict:
    title = (item.get("title") or "").strip()
    pages = re.search(r"pages (\d+)-(\d+) weren't checked", title)
    if pages:
        return {"what": f"Pages {pages.group(1)} to {pages.group(2)} weren't checked.", "matters": "A problem could be hiding there.",
                "stuck": "The book is longer than SparkPrep can check in one go.", "todo": "SparkPrep has to learn to check longer books.", "who": US}
    fid = _issue_id(item)
    if not fid:
        return {"what": title or "A problem SparkPrep doesn't have plain words for yet.", "matters": "", "stuck": "",
                "todo": "Tell Claude, so we can fix it and add it here.", "who": US}
    what, matters, stuck, todo, who = _ISSUES[fid]
    return {"what": what, "matters": matters, "stuck": stuck, "todo": todo, "who": who}


def explain_case(case: dict) -> dict:
    """An unsolved case as the owner reads it."""
    printer = _PRINTERS.get(str(case.get("platform") or "").lower(), case.get("platform") or "a printer")
    binding = _BINDINGS.get(case.get("binding"), str(case.get("binding") or "book").replace("_", " "))
    size = re.sub(r"\s*x\s*", " by ", str(case.get("trim_size") or "").replace("_", "."))
    pages = case.get("page_count")
    book = f"a {size + ' ' if size else ''}{binding}" + (f" with {pages} pages" if pages else "") + f" for {printer}"
    problems, seen = [], set()
    for item in case.get("open") or []:
        said = explain_issue(item)
        if said["what"] in seen:
            continue
        seen.add(said["what"])
        problems.append(said)
    n = len(problems)
    when = "when the author tried to download the finished book" if case.get("source") == "export" else "while SparkPrep was fixing it"
    parts = [_PARTS[s] for s in case.get("slots") or [] if s in _PARTS]
    ours = any(p["who"] == US for p in problems)
    undone = bool(case.get("undone_because"))
    ours = ours or undone          # the repair was made and then taken back: ours to fix, whatever the problem was
    return {
        "headline": f"SparkPrep got stuck on {n} thing{'' if n == 1 else 's'} in {book}.",
        "when": f"It happened {when}." + (f" The file was {' and '.join(parts[:3])}." if case.get("source") != "export" and parts else "")
                + (" SparkPrep tried a repair, but its own second check didn't pass it, so the author's file was put back the way it was."
                   if undone else ""),
        "problems": problems,
        "whose": "sparkprep" if ours else "author",
        "badge": "SparkPrep needs to learn this" if ours else "Needs something from the author",
    }
