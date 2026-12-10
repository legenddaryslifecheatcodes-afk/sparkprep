import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import Nav from "@/components/Nav";
import SeasonBanner from "@/components/SeasonBanner";
import { ArrowRight, Clock } from "lucide-react";

const CATEGORY_ORDER = ["publishing", "launch", "marketing", "business", "craft"];

export default function Library() {
  const [articles, setArticles] = useState(null);

  useEffect(() => {
    api.get("/library").then(({ data }) => setArticles(data.articles)).catch(() => setArticles([]));
  }, []);

  const grouped = articles
    ? CATEGORY_ORDER.reduce((acc, cat) => {
        const items = articles.filter((a) => a.category === cat);
        if (items.length) acc.push({ cat, label: items[0].category_label, items });
        return acc;
      }, [])
    : [];

  return (
    <div className="marketing min-h-screen noise-overlay">
      <SeasonBanner />
      <Nav dark />

      <div className="max-w-4xl mx-auto px-6 pt-16 pb-28">
        <span className="font-mono-spec text-xs tracking-widest uppercase text-[#D4AF37]">[ Free Resources ]</span>
        <h1 className="font-display font-black text-5xl md:text-6xl tracking-tighter mt-4">
          The Self-Publisher's<br />
          <span className="text-[#D4AF37]">Library</span>
        </h1>
        <p className="mt-5 text-xl text-neutral-400 max-w-2xl leading-relaxed">
          Plain-English guides for first-time authors — from choosing a printer to finding your first 100 readers. No jargon, no upsell, just what works.
        </p>

        {!articles && (
          <div className="mt-16 text-neutral-600 font-mono-spec text-sm animate-pulse">Loading…</div>
        )}

        {grouped.map(({ cat, label, items }) => (
          <div key={cat} className="mt-16">
            <span className="font-mono-spec text-xs tracking-widest uppercase text-[#D4AF37] border-b border-[#D4AF37]/30 pb-2 block">{label}</span>
            <div className="mt-6 grid gap-4 md:grid-cols-2">
              {items.map((article) => (
                <Link
                  key={article.slug}
                  to={`/library/${article.slug}`}
                  className="block border border-neutral-800 p-6 hover:border-[#D4AF37]/50 hover:bg-[#D4AF37]/5 transition-colors group"
                >
                  <h2 className="font-display font-bold text-lg text-white leading-tight group-hover:text-[#D4AF37]">
                    {article.title}
                  </h2>
                  {article.summary && (
                    <p className="mt-2 text-sm text-neutral-400 leading-relaxed">{article.summary}</p>
                  )}
                  <div className="mt-4 flex items-center justify-between text-xs font-mono-spec tracking-widest text-neutral-600 uppercase">
                    {article.minutes && (
                      <span className="flex items-center gap-1.5"><Clock className="w-3 h-3" /> {article.minutes} min</span>
                    )}
                    <span className="text-[#D4AF37] flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                      Read <ArrowRight className="w-3 h-3" />
                    </span>
                  </div>
                </Link>
              ))}
            </div>
          </div>
        ))}

        <div className="mt-20 border border-[#D4AF37]/30 bg-[#D4AF37]/5 p-8">
          <span className="font-mono-spec text-xs tracking-widest uppercase text-[#D4AF37]">[ Ready when you are ]</span>
          <h3 className="font-display font-bold text-2xl text-white tracking-tight mt-3">
            When your book is written, SparkPrep gets it print-ready.
          </h3>
          <p className="mt-3 text-neutral-400">
            Drop your cover and interior files in. SparkPrep checks every requirement for Amazon KDP, IngramSpark, Barnes &amp; Noble Press, and Lulu — then exports a file that clears on the first try.
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link to="/audit" className="btn-gold px-7 py-4 font-mono-spec text-xs tracking-widest uppercase flex items-center gap-2 btn-industrial">
              Try the 99¢ Audit <ArrowRight className="w-4 h-4" />
            </Link>
            <Link to="/register" className="border border-neutral-700 text-white px-7 py-4 font-mono-spec text-xs tracking-widest uppercase hover:border-[#D4AF37] hover:text-[#D4AF37] btn-industrial">
              Get Started Free
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
