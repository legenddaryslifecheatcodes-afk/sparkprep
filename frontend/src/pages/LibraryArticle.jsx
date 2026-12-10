import { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { api } from "@/lib/api";
import Nav from "@/components/Nav";
import SeasonBanner from "@/components/SeasonBanner";
import { ArrowLeft, ArrowRight, Clock, Flame } from "lucide-react";

function ArticleBody({ blocks }) {
  return (
    <div className="space-y-5 text-lg text-neutral-300 leading-relaxed">
      {blocks.map((block, i) => {
        if (block.h) return (
          <h2 key={i} className="font-display font-bold text-2xl text-white tracking-tight pt-4">{block.h}</h2>
        );
        if (block.p) return <p key={i}>{block.p}</p>;
        if (block.list) return (
          <ul key={i} className="space-y-2 pl-0">
            {block.list.map((item, j) => (
              <li key={j} className="flex items-start gap-3">
                <span className="text-[#D4AF37] font-mono-spec mt-1 shrink-0">→</span>
                <span>{item}</span>
              </li>
            ))}
          </ul>
        );
        if (block.tip) return (
          <div key={i} className="border border-[#D4AF37]/30 bg-[#D4AF37]/5 p-5">
            <span className="font-mono-spec text-xs tracking-widest uppercase text-[#D4AF37]">[ Tip ]</span>
            <p className="mt-2 text-neutral-300">{block.tip}</p>
            {block.tip_link && (
              <Link to={block.tip_link} className="mt-4 inline-flex items-center gap-2 font-mono-spec text-xs tracking-widest uppercase text-[#D4AF37] border border-[#D4AF37]/50 px-4 py-2 hover:bg-[#D4AF37]/10">
                {block.tip_link_label || "Try SparkPrep →"}
              </Link>
            )}
          </div>
        );
        return null;
      })}
    </div>
  );
}

export default function LibraryArticle() {
  const { slug } = useParams();
  const [article, setArticle] = useState(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    setArticle(null);
    setError(false);
    api.get(`/library/${slug}`)
      .then(({ data }) => setArticle(data))
      .catch(() => setError(true));
  }, [slug]);

  return (
    <div className="marketing min-h-screen noise-overlay">
      <SeasonBanner />
      <Nav dark />

      <div className="max-w-3xl mx-auto px-6 pt-16 pb-28">
        <Link to="/" className="inline-flex items-center gap-2 font-mono-spec text-xs tracking-widest uppercase text-neutral-500 hover:text-[#D4AF37] mb-10">
          <ArrowLeft className="w-3.5 h-3.5" /> Back
        </Link>

        {error && (
          <div className="text-neutral-400 mt-10">Article not found.</div>
        )}

        {!article && !error && (
          <div className="text-neutral-600 font-mono-spec text-sm animate-pulse mt-10">Loading…</div>
        )}

        {article && (
          <>
            <span className="font-mono-spec text-xs tracking-widest uppercase text-[#D4AF37]">
              {article.category_label}
            </span>

            <h1 className="font-display font-black text-4xl md:text-5xl tracking-tighter mt-4 leading-tight">
              {article.title}
            </h1>

            {article.summary && (
              <p className="mt-4 text-xl text-neutral-400 leading-relaxed">{article.summary}</p>
            )}

            <div className="mt-4 flex items-center gap-3 font-mono-spec text-xs tracking-widest uppercase text-neutral-600">
              {article.minutes && (
                <span className="flex items-center gap-1.5"><Clock className="w-3.5 h-3.5" /> {article.minutes} min read</span>
              )}
            </div>

            <div className="mt-10 border-t border-neutral-900 pt-10">
              <ArticleBody blocks={article.body} />
            </div>

            {/* Related Articles */}
            {article.related && article.related.length > 0 && (
              <div className="mt-16">
                <span className="font-mono-spec text-xs tracking-widest uppercase text-neutral-500">[ Read Next ]</span>
                <div className="mt-4 grid gap-3 sm:grid-cols-3">
                  {article.related.map((rel) => (
                    <Link
                      key={rel.slug}
                      to={`/library/${rel.slug}`}
                      className="border border-neutral-800 px-4 py-4 hover:border-[#D4AF37]/50 hover:bg-[#D4AF37]/5 group"
                    >
                      <span className="font-mono-spec text-xs tracking-widest uppercase text-neutral-600 group-hover:text-[#D4AF37]">{rel.category_label}</span>
                      <p className="mt-2 text-sm text-neutral-300 leading-snug group-hover:text-white">{rel.title}</p>
                      {rel.minutes && (
                        <span className="mt-3 flex items-center gap-1 font-mono-spec text-xs text-neutral-600">
                          <Clock className="w-3 h-3" /> {rel.minutes} min
                        </span>
                      )}
                    </Link>
                  ))}
                </div>
              </div>
            )}

            {/* CTA */}
            <div className="mt-16 border border-[#D4AF37]/30 bg-[#D4AF37]/5 p-8">
              <span className="font-mono-spec text-xs tracking-widest uppercase text-[#D4AF37]">[ Ready to prep your files? ]</span>
              <h3 className="font-display font-bold text-2xl text-white tracking-tight mt-3">
                Ship a print-ready book without the rejections.
              </h3>
              <p className="mt-3 text-neutral-400">
                SparkPrep checks your cover and interior against every requirement for Amazon KDP, IngramSpark, Barnes &amp; Noble Press, and Lulu — then fixes and exports a file that clears on the first try.
              </p>
              <div className="mt-6 flex flex-wrap gap-3">
                <Link to="/audit" className="btn-gold px-7 py-4 font-mono-spec text-xs tracking-widest uppercase flex items-center gap-2 btn-industrial">
                  <Flame className="w-3.5 h-3.5" /> Try the 99¢ Audit
                </Link>
                <Link to="/register" className="border border-neutral-700 text-white px-7 py-4 font-mono-spec text-xs tracking-widest uppercase hover:border-[#D4AF37] hover:text-[#D4AF37] btn-industrial flex items-center gap-2">
                  Get Started Free <ArrowRight className="w-4 h-4" />
                </Link>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
