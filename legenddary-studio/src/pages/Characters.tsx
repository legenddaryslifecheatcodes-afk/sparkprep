import { useCallback, useEffect, useState } from 'react';
import { Pencil, Plus } from 'lucide-react';
import type { Character } from '../../shared/types.js';
import { ageLabelFromYears, speciesInfo, voiceSummaryShort } from '../../shared/characterOptions.js';
import { CharacterBuilder } from '../components/CharacterBuilder.js';
import { CharacterCanvas } from '../components/CharacterCanvas.js';
import { api } from '../lib/api.js';

export function CharactersPage() {
  const [characters, setCharacters] = useState<Character[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [builderOpen, setBuilderOpen] = useState(false);
  const [editing, setEditing] = useState<Character | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await api.listCharacters();
      setCharacters(result.characters);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'I could not load your characters. Please try again.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const openCreate = () => {
    setEditing(null);
    setBuilderOpen(true);
  };

  const openEdit = (character: Character) => {
    setEditing(character);
    setBuilderOpen(true);
  };

  const closeBuilder = () => {
    setBuilderOpen(false);
    setEditing(null);
  };

  const handleSaved = (saved: Character) => {
    setCharacters((list) => (list.some((c) => c.id === saved.id) ? list.map((c) => (c.id === saved.id ? saved : c)) : [...list, saved]));
    closeBuilder();
  };

  const handleDeleted = (id: string) => {
    setCharacters((list) => list.filter((c) => c.id !== id));
    closeBuilder();
  };

  return (
    <div className="mx-auto max-w-7xl px-4 pb-16 pt-6 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-extrabold uppercase tracking-[0.18em] text-violet">Your library</p>
          <h1 className="mt-1 font-display text-3xl font-bold tracking-tight text-ink sm:text-4xl">My characters</h1>
          <p className="mt-2 max-w-2xl text-base font-semibold text-ink/55">
            Create and edit the stars of your cartoons. Use “Describe it” to make a character from a few words, hear each voice, and reuse them
            in every story.
          </p>
        </div>
        <button type="button" onClick={openCreate} className="btn btn-primary">
          <Plus size={19} /> New character
        </button>
      </div>

      {error && (
        <div className="alert-error mt-5" role="alert">
          <span className="flex-1">{error}</span>
          <button type="button" onClick={() => void load()} className="shrink-0 underline">
            Try again
          </button>
        </div>
      )}

      {loading ? (
        <div className="mt-6 grid gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4" aria-label="Loading characters">
          {[0, 1, 2, 3].map((item) => (
            <div key={item} className="card animate-pulse p-3">
              <div className="aspect-square rounded-2xl bg-violet-soft/60" />
              <div className="mt-3 h-5 w-2/3 rounded-full bg-ink/10" />
              <div className="mt-2 h-3 w-1/2 rounded-full bg-ink/5" />
              <div className="mt-4 h-10 rounded-xl bg-ink/5" />
            </div>
          ))}
        </div>
      ) : characters.length === 0 && !error ? (
        <div className="card mt-6 flex flex-col items-center justify-center px-6 py-14 text-center">
          <span className="text-5xl" aria-hidden>
            🎨
          </span>
          <h2 className="mt-3 font-display text-2xl font-semibold">Make your first character</h2>
          <p className="mx-auto mt-2 max-w-md font-semibold text-ink/55">
            Pick a person, an animal or a fantasy friend. Choose hair, clothes and a voice, then save them to your library.
          </p>
          <button type="button" onClick={openCreate} className="btn btn-primary mt-5">
            <Plus size={18} /> New character
          </button>
        </div>
      ) : (
        <div className="mt-6 grid gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          <button
            type="button"
            onClick={openCreate}
            className="group flex min-h-[290px] flex-col items-center justify-center gap-2 rounded-3xl border-[2.5px] border-dashed border-violet/40 bg-violet-soft/40 p-4 text-violet transition hover:border-violet hover:bg-violet-soft"
          >
            <span className="flex h-14 w-14 items-center justify-center rounded-2xl border-2 border-ink bg-sunny text-ink shadow-pop-sm transition group-hover:scale-105">
              <Plus size={28} />
            </span>
            <span className="font-display text-lg font-semibold">New character</span>
            <span className="text-xs font-bold text-ink/50">Mix traits, clothes and voice</span>
          </button>
          {characters.map((character) => (
            <article key={character.id} className="card flex flex-col p-3">
              <div className="aspect-square overflow-hidden rounded-2xl bg-gradient-to-br from-lilac/80 via-white to-bubble/70">
                <CharacterCanvas character={character} size={420} className="block h-full w-full" />
              </div>
              <div className="flex flex-1 flex-col px-1 pt-2.5">
                <h2 className="truncate font-display text-xl font-semibold text-ink">{character.name}</h2>
                <p className="mt-0.5 text-xs font-bold text-ink/50">
                  {speciesInfo(character.traits.species).label} · {ageLabelFromYears(character.traits.age)} · {voiceSummaryShort(character.voice)}
                </p>
                <button type="button" onClick={() => openEdit(character)} className="btn btn-outline btn-sm mt-3 w-full">
                  <Pencil size={14} /> Edit character
                </button>
              </div>
            </article>
          ))}
        </div>
      )}

      <CharacterBuilder
        open={builderOpen}
        character={editing}
        onClose={closeBuilder}
        onSaved={handleSaved}
        onDeleted={handleDeleted}
      />
    </div>
  );
}
