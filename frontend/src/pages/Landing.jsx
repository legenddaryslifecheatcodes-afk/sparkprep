import { Link } from "react-router-dom";
import Nav from "@/components/Nav";
import SeasonBanner from "@/components/SeasonBanner";
import { LogoMark, LogoLockup } from "@/components/Logo";
import BrandWatermark from "@/components/BrandWatermark";
import { CheckCircle2, Zap, FileCheck2, Palette, Ruler, Layers, Flame, ArrowRight } from "lucide-react";

export default function Landing() {
  return (
    <div className="marketing min-h-screen noise-overlay">
      <SeasonBanner />
      <Nav dark />

      {/* Hero */}
      <section className="relative overflow-hidden">
        <BrandWatermark variant="dark" position="hero-left" scale={0.62} maxPx={780} />

        <div className="relative max-w-7xl mx-auto px-6 pt-20 pb-28 grid md:grid-cols-12 gap-10 items-center">
          <div className="md:col-span-7">
            <div className="flex items-center gap-3">
              <LogoMark size={32} />
              <span className="font-mono-spec text-[10px] tracking-[0.28em] uppercase text-[#D4AF37]">
                Publish · Automate · Elevate
              </span>
            </div>

            <span className="mt-8 inline-flex items-center gap-2 font-mono-spec text-xs tracking-widest uppercase text-[#D4AF37] border border-[#D4AF37]/50 bg-[#D4AF37]/10 px-3 py-1.5" data-testid="hero-tag">
              Amazon KDP · IngramSpark · Barnes &amp; Noble Press · Lulu
            </span>

            <h1 className="font-display font-black text-5xl md:text-7xl lg:text-8xl tracking-tighter mt-8 leading-[0.9]" data-testid="hero-title">
              Ship a book<br />
              without<br />
              <span className="text-[#D4AF37]" style={{ background: "linear-gradient(180deg, #E5C158, #D4AF37 55%, #B8933E)", WebkitBackgroundClip: "text", WebkitTextFillColor: "transparent" }}>prepress</span><br />
              headaches.
            </h1>

            <p className="mt-8 text-lg text-neutral-400 max-w-xl leading-relaxed">
              Drop your book cover or interior into <span className="text-white font-semibold">SparkPrep</span> — it checks and fixes every technical requirement your printer needs, then hands you a file ready to submit. No rejections. No guessing. Works with <Link to="/library/pick-the-right-printer" className="text-[#D4AF37] underline decoration-[#D4AF37]/40 hover:decoration-[#D4AF37]">Amazon KDP</Link>, <Link to="/library/pick-the-right-printer" className="text-[#D4AF37] underline decoration-[#D4AF37]/40 hover:decoration-[#D4AF37]">IngramSpark</Link>, Barnes &amp; Noble Press, and Lulu.
            </p>

            <div className="mt-10 flex flex-wrap gap-3">
              <Link to="/register" className="btn-gold px-7 py-4 font-mono-spec text-xs tracking-widest uppercase flex items-center gap-2 btn-industrial" data-testid="hero-cta-primary">
                Prep My First Book <ArrowRight className="w-4 h-4" />
              </Link>
              <Link to="/audit" className="btn-spark px-7 py-4 font-mono-spec text-xs tracking-widest uppercase text-white flex items-center gap-2 btn-industrial" data-testid="hero-cta-audit">
                <Flame className="w-3.5 h-3.5" /> Try the 99¢ Audit
              </Link>
              <Link to="/pricing" className="border border-neutral-700 text-white px-7 py-4 font-mono-spec text-xs tracking-widest uppercase hover:border-[#D4AF37] hover:text-[#D4AF37] btn-industrial" data-testid="hero-cta-secondary">
                See Pricing
              </Link>
            </div>

            <div className="mt-10 flex flex-wrap gap-6 text-xs font-mono-spec tracking-widest text-neutral-500 uppercase">
              <span className="flex items-center gap-1.5"><CheckCircle2 className="w-3.5 h-3.5 text-[#D4AF37]" /> IngramSpark</span>
              <span className="flex items-center gap-1.5"><CheckCircle2 className="w-3.5 h-3.5 text-[#D4AF37]" /> Amazon KDP</span>
              <span className="flex items-center gap-1.5"><CheckCircle2 className="w-3.5 h-3.5 text-[#D4AF37]" /> Barnes & Noble</span>
              <span className="flex items-center gap-1.5"><CheckCircle2 className="w-3.5 h-3.5 text-[#D4AF37]" /> Lulu</span>
            </div>
          </div>

          {/* Editor mock */}
          <div className="md:col-span-5">
            <div className="marketing-surface border-[#D4AF37]/20 p-4 relative">
              <div className="flex items-center justify-between text-xs font-mono-spec text-neutral-500 mb-3 uppercase tracking-widest">
                <span>Cover · 6" × 9"</span>
                <span className="text-emerald-400 flex items-center gap-1"><CheckCircle2 className="w-3 h-3" /> PASS</span>
              </div>
              <div className="aspect-[3/4] bg-neutral-950 relative overflow-hidden">
                <div className="absolute inset-2 book-mockup bg-gradient-to-br from-[#3A2A0A] via-[#0A0A0A] to-[#0A0A0A] flex flex-col justify-between p-6 border-l-2 border-[#D4AF37]">
                  <div>
                    <p className="font-mono-spec text-[10px] tracking-widest uppercase text-[#D4AF37]">Novel</p>
                    <h3 className="font-display font-black text-2xl text-white mt-1 tracking-tight">The Long Print</h3>
                  </div>
                  <p className="font-mono-spec text-[10px] text-[#D4AF37]/80 tracking-widest">M. J. HANLON</p>
                </div>
                <div className="absolute inset-4 overlay-bleed pointer-events-none opacity-70" />
                <div className="absolute inset-6 overlay-trim pointer-events-none opacity-70" />
                <div className="absolute inset-8 overlay-safe pointer-events-none opacity-70" />
              </div>
              <div className="grid grid-cols-3 gap-2 mt-3 text-[10px] font-mono-spec tracking-widest">
                <div className="border border-neutral-800 p-2">
                  <div className="text-neutral-500">DPI</div>
                  <div className="text-emerald-400">312</div>
                </div>
                <div className="border border-neutral-800 p-2">
                  <div className="text-neutral-500">COLOR</div>
                  <div className="text-emerald-400">CMYK</div>
                </div>
                <div className="border border-[#D4AF37]/40 bg-[#D4AF37]/5 p-2">
                  <div className="text-neutral-500">SPINE</div>
                  <div className="text-[#D4AF37]">0.451"</div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Founder Story */}
      <section className="border-t border-neutral-900 bg-neutral-950">
        <div className="max-w-4xl mx-auto px-6 py-20">
          <span className="font-mono-spec text-xs tracking-widest uppercase text-[#D4AF37]">[ The Story Behind SparkPrep ]</span>
          <div className="mt-10 grid md:grid-cols-12 gap-8 items-start">
            <div className="md:col-span-1 hidden md:flex justify-center pt-2">
              <div className="w-px h-40 bg-gradient-to-b from-[#D4AF37] to-transparent" />
            </div>
            <div className="md:col-span-11">
              <blockquote className="text-2xl md:text-3xl font-display font-bold text-white leading-tight tracking-tight">
                "18 failed attempts. No fix in sight."
              </blockquote>
              <p className="mt-6 text-lg text-neutral-300 leading-relaxed">
                SparkPrep was built by Joshua Davis — an author himself. He went through the same thing thousands of first-time self-publishers face every year: submitting his book, getting rejected, trying again, getting rejected again. Eighteen times.
              </p>
              <p className="mt-4 text-lg text-neutral-400 leading-relaxed">
                The error messages were vague. The fixes didn't hold. <Link to="/library/pick-the-right-printer" className="text-[#D4AF37] underline decoration-[#D4AF37]/40 hover:decoration-[#D4AF37]">Amazon KDP</Link> and <Link to="/library/pick-the-right-printer" className="text-[#D4AF37] underline decoration-[#D4AF37]/40 hover:decoration-[#D4AF37]">IngramSpark</Link> were speaking a technical language he'd never needed to know — and nobody was translating it.
              </p>
              <p className="mt-4 text-lg text-neutral-300 leading-relaxed">
                So he built the tool he wished had existed. And when he realized thousands of other self-publishing authors were stuck in that exact same loop, he made it available to everyone.
              </p>
              <p className="mt-8 font-mono-spec text-sm tracking-widest text-[#D4AF37] uppercase">— Joshua Davis, Founder · Legenddary</p>
            </div>
          </div>
        </div>
      </section>

      {/* First-Time Publisher Article */}
      <section className="border-t border-neutral-900">
        <div className="max-w-4xl mx-auto px-6 py-20">
          <span className="font-mono-spec text-xs tracking-widest uppercase text-[#D4AF37]">[ For First-Time Self-Publishers ]</span>
          <h2 className="font-display font-black text-4xl md:text-5xl tracking-tighter mt-4 max-w-3xl">
            Why you need a preflight engine<br />before you hit <span className="text-[#D4AF37]">publish</span>.
          </h2>

          <div className="mt-12 space-y-12 text-neutral-300 leading-relaxed text-lg">
            <div>
              <h3 className="font-display font-bold text-2xl text-white tracking-tight mb-3">What is a preflight engine?</h3>
              <p>
                A preflight engine checks your book files — your cover and interior — against the exact technical requirements of your printer before you submit. <Link to="/library/pick-the-right-printer" className="text-[#D4AF37] underline decoration-[#D4AF37]/40 hover:decoration-[#D4AF37]">Amazon KDP</Link>, <Link to="/library/pick-the-right-printer" className="text-[#D4AF37] underline decoration-[#D4AF37]/40 hover:decoration-[#D4AF37]">IngramSpark</Link>, <Link to="/library/pick-the-right-printer" className="text-[#D4AF37] underline decoration-[#D4AF37]/40 hover:decoration-[#D4AF37]">Barnes &amp; Noble Press</Link>, and <Link to="/library/pick-the-right-printer" className="text-[#D4AF37] underline decoration-[#D4AF37]/40 hover:decoration-[#D4AF37]">Lulu</Link> all have specific rules: image resolution, color format, bleed size, spine width, PDF type. If your file breaks any of them, you get rejected — usually with a vague error that tells you nothing useful.
              </p>
              <p className="mt-4">SparkPrep is a preflight engine. It catches every one of those problems and fixes them automatically — so your book clears on the first submission.</p>
            </div>

            <div>
              <h3 className="font-display font-bold text-2xl text-white tracking-tight mb-4">Option 1: Hire a freelancer</h3>
              <p>Many first-time authors hire a freelance designer or book formatter to prepare their files. Here's what that typically costs:</p>
              <div className="mt-5 space-y-3">
                {[
                  ["Interior formatting", "$300 – $800 depending on length and complexity"],
                  ["Cover design + print prep", "$200 – $600 for a print-ready file"],
                  ["Timeline", "2 to 4 weeks, plus revision rounds"],
                  ["Risk", "Even after paying, the file may still fail — most freelancers don't guarantee printer acceptance"],
                ].map(([label, val]) => (
                  <div key={label} className="flex items-start gap-4 border border-neutral-800 p-4">
                    <span className="text-[#D4AF37] font-mono-spec text-xs tracking-widest uppercase mt-0.5 shrink-0">{label}</span>
                    <span className="text-neutral-300 text-base">{val}</span>
                  </div>
                ))}
              </div>
              <p className="mt-5 text-neutral-400">Total: <span className="text-white font-semibold">$500 – $1,400+</span> and no guarantee it clears on the first submission.</p>
            </div>

            <div>
              <h3 className="font-display font-bold text-2xl text-white tracking-tight mb-3">Option 2: Figure it out yourself</h3>
              <p>
                You could learn color space conversion, calculate your spine width from your page count and paper stock, set bleed correctly, flatten your layers, embed your fonts, and export a compliant PDF. Some authors do this. It takes weeks to learn, and mistakes are easy to miss — which is exactly the path Joshua took before he got tired of it and built a better one.
              </p>
            </div>

            <div className="border border-[#D4AF37]/30 bg-[#D4AF37]/5 p-8">
              <h3 className="font-display font-bold text-2xl text-white tracking-tight mb-3">Option 3: SparkPrep</h3>
              <p>Drop your cover and interior files into SparkPrep. It automatically checks every requirement for your chosen platform, fixes what needs fixing, and exports a file that's ready to submit.</p>
              <div className="mt-5 space-y-2 font-mono-spec text-sm tracking-wide">
                {[
                  ["Takes minutes, not weeks"],
                  ["One book: $74.99 — no subscription required"],
                  ["Not sure yet? Run a $1.99 audit first — no account needed"],
                  ["Works with Amazon KDP, IngramSpark, Barnes & Noble Press, and Lulu"],
                ].map(([item]) => (
                  <div key={item} className="flex items-start gap-3">
                    <span className="text-[#D4AF37]">✓</span>
                    <span className="text-neutral-300">{item}</span>
                  </div>
                ))}
              </div>
              <div className="mt-8 flex flex-wrap gap-3">
                <Link to="/audit" className="btn-gold px-7 py-4 font-mono-spec text-xs tracking-widest uppercase flex items-center gap-2 btn-industrial">
                  Run a $1.99 Audit <ArrowRight className="w-4 h-4" />
                </Link>
                <Link to="/register" className="border border-neutral-700 text-white px-7 py-4 font-mono-spec text-xs tracking-widest uppercase hover:border-[#D4AF37] hover:text-[#D4AF37] btn-industrial">
                  Get Started Free
                </Link>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Library Links */}
      <section className="border-t border-neutral-900 bg-neutral-950">
        <div className="max-w-4xl mx-auto px-6 py-20">
          <div className="flex items-end justify-between flex-wrap gap-4">
            <div>
              <span className="font-mono-spec text-xs tracking-widest uppercase text-[#D4AF37]">[ Free Guides ]</span>
              <h2 className="font-display font-black text-3xl md:text-4xl tracking-tighter mt-2">The Self-Publisher's Library</h2>
            </div>
            <Link to="/library" className="font-mono-spec text-xs tracking-widest uppercase text-[#D4AF37] flex items-center gap-2 hover:underline">
              Browse All <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
          <div className="mt-10 grid gap-3 md:grid-cols-2">
            {[
              { slug: "pick-the-right-printer",        title: "KDP, IngramSpark, Lulu or B&N Press: which one first?" },
              { slug: "price-your-book",               title: "How to price your paperback without guessing" },
              { slug: "book-description-that-sells",   title: "Write a book description that makes people click Buy" },
              { slug: "first-100-readers",             title: "How to find your first 100 readers before launch day" },
              { slug: "launch-week-day-by-day",        title: "Your launch week, day by day" },
              { slug: "finish-your-first-draft",       title: "Finish your first draft: a word-goal plan that actually holds" },
              { slug: "author-newsletter-what-to-send",title: "Your author email list: what to send every month" },
              { slug: "get-booked-on-podcasts",        title: "How to get booked on podcasts as a new author" },
              { slug: "libraries-and-local-bookstores",title: "Get your book into libraries and local bookstores" },
              { slug: "one-chapter-a-month-of-posts",  title: "Turn one chapter into a month of posts" },
              { slug: "plan-a-local-book-event",       title: "Plan a local book event people actually show up to" },
              { slug: "sell-your-book-as-a-holiday-gift", title: "Sell your book as a holiday gift this December" },
            ].map(({ slug, title }) => (
              <Link
                key={slug}
                to={`/library/${slug}`}
                className="flex items-start gap-3 border border-neutral-800 px-4 py-3 hover:border-[#D4AF37]/50 hover:bg-[#D4AF37]/5 group"
              >
                <span className="text-[#D4AF37] font-mono-spec text-xs mt-0.5 shrink-0">→</span>
                <span className="text-neutral-300 text-sm leading-snug group-hover:text-white">{title}</span>
              </Link>
            ))}
          </div>
        </div>
      </section>

      {/* Fix Guides */}
      <section className="border-t border-neutral-900 bg-black">
        <div className="max-w-4xl mx-auto px-6 py-20">
          <div className="flex items-end justify-between flex-wrap gap-4">
            <div>
              <span className="font-mono-spec text-xs tracking-widest uppercase text-[#D4AF37]">[ Step-by-Step Fix Guides ]</span>
              <h2 className="font-display font-black text-3xl md:text-4xl tracking-tighter mt-2">63 Free Guides for Self-Publishers</h2>
              <p className="mt-3 text-neutral-400 text-sm max-w-xl">Every rejection reason from KDP, IngramSpark, B&amp;N Press and Lulu — explained and fixed.</p>
            </div>
            <a href="/guides/" className="font-mono-spec text-xs tracking-widest uppercase text-[#D4AF37] flex items-center gap-2 hover:underline shrink-0">
              Browse All <ArrowRight className="w-3.5 h-3.5" />
            </a>
          </div>

          <div className="mt-10 space-y-8">
            {[
              {
                label: "Your First Book",
                guides: [
                  { slug: "what-is-bleed-in-book-printing", title: "What is bleed in book printing?" },
                  { slug: "what-is-preflight-first-time-authors", title: "What is preflight? A guide for first-time authors" },
                  { slug: "what-is-dpi-for-book-printing", title: "What is DPI for book printing?" },
                  { slug: "what-is-an-isbn-number", title: "What is an ISBN number?" },
                  { slug: "do-i-need-an-isbn-to-self-publish", title: "Do I need an ISBN to self-publish?" },
                  { slug: "how-to-format-a-book-interior-for-print", title: "How to format a book interior for print" },
                  { slug: "kdp-trim-sizes-which-book-size-to-choose", title: "KDP trim sizes: which book size to choose" },
                  { slug: "what-is-a-proof-copy", title: "What is a proof copy?" },
                ],
              },
              {
                label: "Cover & Spine",
                guides: [
                  { slug: "fix-cover-bleed-error", title: "Fix cover bleed error" },
                  { slug: "fix-cover-wrong-size", title: "Fix cover wrong size" },
                  { slug: "fix-spine-text-too-wide", title: "Fix spine text too wide" },
                  { slug: "fix-cover-text-too-close-to-edge", title: "Fix cover text too close to edge" },
                  { slug: "book-cover-barcode-placement", title: "Book cover barcode placement guide" },
                  { slug: "fix-cover-after-page-count-change", title: "Fix cover after page count change" },
                  { slug: "fix-isbn-mismatch-on-cover", title: "Fix ISBN mismatch on cover" },
                  { slug: "why-ingramspark-rejects-covers", title: "Why IngramSpark rejects covers" },
                ],
              },
              {
                label: "Interior & Formatting",
                guides: [
                  { slug: "fix-kdp-margin-error", title: "Fix KDP margin error" },
                  { slug: "fix-font-not-embedded", title: "Fix font not embedded" },
                  { slug: "fix-pdf-page-size-mismatch", title: "Fix PDF page size mismatch" },
                  { slug: "export-print-ready-pdf-from-word", title: "Export a print-ready PDF from Word" },
                  { slug: "fix-google-docs-pdf-for-print", title: "Fix Google Docs PDF for print" },
                  { slug: "fix-ingramspark-interior-safety-area", title: "Fix IngramSpark interior safety area" },
                  { slug: "fix-low-resolution-images", title: "Fix low resolution images in PDF" },
                  { slug: "rgb-vs-cmyk-book-cover", title: "RGB vs CMYK: what it means for your book cover" },
                ],
              },
              {
                label: "Platform Specifics",
                guides: [
                  { slug: "barnes-and-noble-self-publishing", title: "Barnes & Noble Press: complete guide" },
                  { slug: "self-publishing-on-amazon-pros-and-cons", title: "Self-publishing on Amazon: pros and cons" },
                  { slug: "kdp-vs-ingramspark-vs-lulu-file-rules", title: "KDP vs IngramSpark vs Lulu file rules" },
                  { slug: "what-is-pdf-x-1a", title: "What is PDF/X-1a and why it matters" },
                  { slug: "ingramspark-promo-code-and-fees", title: "IngramSpark promo code and fees" },
                  { slug: "kdp-paperback-cover-requirements", title: "KDP paperback cover requirements" },
                  { slug: "sparkprep-vs-hiring-a-freelancer", title: "SparkPrep vs hiring a freelancer" },
                  { slug: "sparkprep-vs-vellum-atticus", title: "SparkPrep vs Vellum and Atticus" },
                ],
              },
            ].map(({ label, guides }) => (
              <div key={label}>
                <span className="font-mono-spec text-xs tracking-widest uppercase text-neutral-500">[ {label} ]</span>
                <div className="mt-3 grid gap-2 md:grid-cols-2">
                  {guides.map(({ slug, title }) => (
                    <a
                      key={slug}
                      href={`/guides/${slug}/`}
                      className="flex items-start gap-3 border border-neutral-800 px-4 py-3 hover:border-[#D4AF37]/50 hover:bg-[#D4AF37]/5 group"
                    >
                      <span className="text-[#D4AF37] font-mono-spec text-xs mt-0.5 shrink-0">→</span>
                      <span className="text-neutral-300 text-sm leading-snug group-hover:text-white">{title}</span>
                    </a>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Feature Bento */}
      <section className="border-t border-neutral-900">
        <div className="max-w-7xl mx-auto px-6 py-24">
          <span className="font-mono-spec text-xs tracking-widest uppercase text-[#D4AF37]">[ The Prepress Toolkit ]</span>
          <h2 className="font-display font-black text-4xl md:text-5xl tracking-tighter mt-3 max-w-3xl">Every reason your book gets<br />rejected, <span className="text-[#D4AF37]">eliminated</span>.</h2>

          <div className="grid md:grid-cols-12 gap-4 mt-14">
            {[
              { icon: Ruler, title: "Live DPI Reader", desc: "See effective DPI as you size and place images. Red/yellow/green feedback in real time.", span: "md:col-span-5", accent: true },
              { icon: Palette, title: "One-Click CMYK", desc: "Instantly convert RGB uploads into print-safe CMYK — no swatch juggling.", span: "md:col-span-4" },
              { icon: Layers, title: "Auto-Flatten", desc: "Transparency? Layers? All flattened at export.", span: "md:col-span-3" },
              { icon: Zap, title: "Spine Calculator", desc: "Type your page count. Get exact spine width per paper stock.", span: "md:col-span-4" },
              { icon: FileCheck2, title: "PDF/X-1a Export", desc: "Every export ships with embedded fonts, 300 DPI, correct trim + bleed.", span: "md:col-span-5", accent: true },
              { icon: CheckCircle2, title: "4 Platform Compliance", desc: "IngramSpark, KDP, B&N & Lulu templates baked in.", span: "md:col-span-3" },
            ].map((f, i) => (
              <div key={i} className={`marketing-surface p-8 ${f.accent ? "border-[#D4AF37]/30 bg-gradient-to-br from-[#D4AF37]/[0.06] to-transparent" : ""} ${f.span} min-h-[220px] flex flex-col justify-between`} data-testid={`feature-${i}`}>
                <div className={`w-10 h-10 flex items-center justify-center ${f.accent ? "bg-[#D4AF37] text-black" : "border border-neutral-700 text-white"}`}>
                  <f.icon className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="font-display font-bold text-2xl tracking-tight text-white">{f.title}</h3>
                  <p className="text-neutral-400 text-sm mt-2 leading-relaxed">{f.desc}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Workflow */}
      <section className="border-t border-neutral-900 bg-neutral-950">
        <div className="max-w-7xl mx-auto px-6 py-24">
          <span className="font-mono-spec text-xs tracking-widest uppercase text-[#D4AF37]">[ Workflow ]</span>
          <h2 className="font-display font-black text-4xl md:text-5xl tracking-tighter mt-3 max-w-3xl">Five steps.<br />Then <span className="text-[#D4AF37]">export</span>.</h2>
          <div className="grid md:grid-cols-5 gap-4 mt-12">
            {["Choose platform", "Set trim + paper", "Enter page count", "Drop your file", "Export PDF/X-1a"].map((step, i) => (
              <div key={i} className={`border ${i === 4 ? "border-[#D4AF37] bg-[#D4AF37]/5" : "border-neutral-800"} p-6`} data-testid={`step-${i}`}>
                <div className={`font-mono-spec text-[10px] tracking-widest ${i === 4 ? "text-[#D4AF37]" : "text-neutral-600"}`}>STEP {String(i + 1).padStart(2, "0")}</div>
                <div className={`font-display font-bold text-xl mt-4 tracking-tight ${i === 4 ? "text-[#D4AF37]" : "text-white"}`}>{step}</div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="border-t border-neutral-900 bg-gradient-to-b from-[#0A0A0A] to-[#151007]">
        <div className="max-w-4xl mx-auto px-6 py-24 text-center">
          <LogoLockup className="mx-auto" width={420} />
          <h2 className="font-display font-black text-4xl md:text-6xl tracking-tighter mt-8">
            Stop guessing.<br />
            <span style={{ background: "linear-gradient(180deg, #E5C158, #D4AF37 55%, #B8933E)", WebkitBackgroundClip: "text", WebkitTextFillColor: "transparent" }}>Start printing.</span>
          </h2>
          <p className="text-neutral-400 mt-6 max-w-xl mx-auto">Free tier includes 3 draft exports every month. No credit card. Or run a 99¢ audit right now, no account required.</p>
          <div className="mt-10 flex flex-wrap justify-center gap-3">
            <Link to="/register" className="btn-gold px-8 py-4 font-mono-spec text-xs tracking-widest uppercase btn-industrial" data-testid="footer-cta">
              Get Started — It's Free
            </Link>
            <Link to="/audit" className="btn-spark text-white px-8 py-4 font-mono-spec text-xs tracking-widest uppercase btn-industrial" data-testid="footer-audit">
              Or Run a 99¢ Audit
            </Link>
          </div>
        </div>
      </section>

      <footer className="border-t border-neutral-900 py-8 text-xs text-neutral-600 font-mono-spec tracking-widest uppercase text-center">
        © Legenddary — Publish · Automate · Elevate · We Build. You Legenddary.
      </footer>
    </div>
  );
}
