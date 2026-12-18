import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  Captions,
  Check,
  Clapperboard,
  FileText,
  Loader2,
  Mic,
  Monitor,
  Pencil,
  PenLine,
  Plus,
  Smartphone,
  Sparkles,
  Square,
  Users,
  Volume2,
  Wand2,
} from 'lucide-react';
import type {
  BackgroundId,
  Character,
  MusicId,
  StoryScript,
  VideoDuration,
  VideoRecord,
  VideoSettings,
} from '../../shared/types.js';
import {
  BACKGROUND_IDS,
  DURATION_OPTIONS,
  MAX_CHARACTERS_PER_STORY,
  MUSIC_OPTIONS,
  speciesInfo,
  voiceSummaryShort,
  wordBudget,
} from '../../shared/characterOptions.js';
import { countScriptWords, sanitizeScript } from '../../shared/story.js';
import { buildEstimatedTimeline } from '../../shared/timeline.js';
import { CharacterBuilder } from '../components/CharacterBuilder.js';
import { CharacterCanvas } from '../components/CharacterCanvas.js';
import { GenerationPanel } from '../components/GenerationPanel.js';
import { PreviewPlayer } from '../components/PreviewPlayer.js';
import { StoryEditor } from '../components/StoryEditor.js';
import { useAuth } from '../context/AuthContext.js';
import { api } from '../lib/api.js';
import { t } from '../lib/i18n.js';

const DEFAULT_SETTINGS: VideoSettings = {
  aspect: '16:9',
  duration: 30,
  backgroundId: 'city',
  musicId: 'upbeat',
  captions: true,
};

const SCENE_META: { id: BackgroundId; label: string; blurb: string; emoji: string }[] = [
  { id: 'city', label: 'City', blurb: 'Busy, bright streets', emoji: '🏙️' },
  { id: 'kitchen', label: 'Kitchen', blurb: 'Warm and cozy', emoji: '🍳' },
  { id: 'jungle', label: 'Jungle', blurb: 'Wild and green', emoji: '🌴' },
  { id: 'beach', label: 'Beach', blurb: 'Sunny and calm', emoji: '🏖️' },
  { id: 'school', label: 'School', blurb: 'Friendly and fun', emoji: '🏫' },
];

const MUSIC_EMOJI: Record<MusicId, string> = {
  upbeat: '🎉',
  playful: '🤪',
  adventure: '🗺️',
  lofi: '☕',
  none: '🔇',
};

const STORY_IDEAS = [
  'A talking dog opens a taco truck',
  'A dragon loses her lucky crown',
  'A shy robot learns to dance',
  'Two friends find a magic kite',
];

const DURATIONS: VideoDuration[] = [15, 30, 60, 90];

interface StudioDraft {
  step: 0 | 1 | 2;
  selectedIds: string[];
  script: StoryScript | null;
  engine: 'ai' | 'builtin' | 'paste' | null;
  note: string | null;
  mode: 'idea' | 'paste';
  idea: string;
  pasteText: string;
  settings: VideoSettings;
}

function draftKey(userId: string): string {
  return `ld_studio_draft_v1_${userId}`;
}

function loadSavedDraft(key: string): Partial<StudioDraft> {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as Partial<StudioDraft>;
    return parsed && typeof parsed === 'object' ? parsed : {};
  } catch {
    return {};
  }
}

function initialDraft(userId: string): StudioDraft {
  const base: StudioDraft = {
    step: 0,
    selectedIds: [],
    script: null,
    engine: null,
    note: null,
    mode: 'idea',
    idea: '',
    pasteText: '',
    settings: { ...DEFAULT_SETTINGS },
  };
  const loaded = loadSavedDraft(draftKey(userId));
  const settings: VideoSettings = { ...DEFAULT_SETTINGS, ...(loaded.settings ?? {}) };
  if (settings.aspect !== '16:9' && settings.aspect !== '9:16') settings.aspect = '16:9';
  if (!DURATIONS.includes(settings.duration)) settings.duration = 30;
  if (!BACKGROUND_IDS.includes(settings.backgroundId)) settings.backgroundId = 'city';
  if (!MUSIC_OPTIONS.some((option) => option.id === settings.musicId)) settings.musicId = 'upbeat';
  settings.captions = Boolean(settings.captions);

  const script =
    loaded.script && typeof loaded.script === 'object' && Array.isArray(loaded.script.scenes) ? loaded.script : null;
  const selectedIds = Array.isArray(loaded.selectedIds)
    ? loaded.selectedIds.filter((id): id is string => typeof id === 'string')
    : [];
  const mode: 'idea' | 'paste' = loaded.mode === 'paste' ? 'paste' : 'idea';
  const engine =
    loaded.engine === 'ai' || loaded.engine === 'builtin' || loaded.engine === 'paste' ? loaded.engine : null;
  const step: 0 | 1 | 2 = loaded.step === 1 || loaded.step === 2 ? loaded.step : 0;

  return {
    ...base,
    ...loaded,
    step,
    selectedIds,
    script,
    engine,
    note: typeof loaded.note === 'string' ? loaded.note : null,
    mode,
    idea: typeof loaded.idea === 'string' ? loaded.idea.slice(0, 500) : '',
    pasteText: typeof loaded.pasteText === 'string' ? loaded.pasteText.slice(0, 12000) : '',
    settings,
  };
}

function StepHeading({ step, title, text }: { step: number; title: string; text: string }) {
  return (
    <div className="flex items-start gap-3">
      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl border-2 border-ink bg-sunny font-display text-lg font-bold text-ink shadow-pop-sm">
        {step}
      </span>
      <div>
        <h2 className="font-display text-2xl font-semibold leading-tight text-ink sm:text-[1.7rem]">{title}</h2>
        <p className="mt-1 text-sm font-semibold leading-snug text-ink/55 sm:text-[15px]">{text}</p>
      </div>
    </div>
  );
}

export function Studio() {
  const { user, features } = useAuth();
  const userId = user?.id ?? 'guest';

  const [draft, setDraft] = useState<StudioDraft>(() => initialDraft(userId));
  const [characters, setCharacters] = useState<Character[]>([]);
  const [charsLoading, setCharsLoading] = useState(true);
  const [charsError, setCharsError] = useState<string | null>(null);
  const [builderOpen, setBuilderOpen] = useState(false);
  const [editingChar, setEditingChar] = useState<Character | null>(null);
  const [limitMsg, setLimitMsg] = useState<string | null>(null);
  const [storyBusy, setStoryBusy] = useState(false);
  const [storyError, setStoryError] = useState<string | null>(null);
  const [generating, setGenerating] = useState(false);
  const [generateError, setGenerateError] = useState<string | null>(null);
  const [generation, setGeneration] = useState<VideoRecord | null>(null);
  const [voiceSample, setVoiceSample] = useState<{ characterId: string; phase: 'loading' | 'playing' } | null>(null);
  const [voiceSampleError, setVoiceSampleError] = useState<string | null>(null);
  const voiceAudioRef = useRef<HTMLAudioElement | null>(null);
  const voiceUrlRef = useRef<string | null>(null);
  const voiceSampleReq = useRef(0);

  const stopVoiceSample = () => {
    voiceSampleReq.current += 1;
    if (voiceAudioRef.current) {
      voiceAudioRef.current.onended = null;
      voiceAudioRef.current.onerror = null;
      voiceAudioRef.current.pause();
      voiceAudioRef.current = null;
    }
    if (voiceUrlRef.current) {
      URL.revokeObjectURL(voiceUrlRef.current);
      voiceUrlRef.current = null;
    }
    setVoiceSample(null);
  };

  const handlePlayVoiceSample = async (character: Character) => {
    if (voiceSample?.characterId === character.id) {
      stopVoiceSample();
      return;
    }
    stopVoiceSample();
    const req = voiceSampleReq.current;
    setVoiceSampleError(null);
    setVoiceSample({ characterId: character.id, phase: 'loading' });
    try {
      const blob = await api.previewVoice(character.voice, character.name);
      if (req !== voiceSampleReq.current) return;
      const url = URL.createObjectURL(blob);
      voiceUrlRef.current = url;
      const audio = new Audio(url);
      voiceAudioRef.current = audio;
      audio.onended = () => {
        if (req === voiceSampleReq.current) {
          voiceAudioRef.current = null;
          voiceUrlRef.current = null;
          URL.revokeObjectURL(url);
          setVoiceSample(null);
        }
      };
      audio.onerror = () => {
        if (req === voiceSampleReq.current) {
          voiceAudioRef.current = null;
          voiceUrlRef.current = null;
          URL.revokeObjectURL(url);
          setVoiceSample(null);
          setVoiceSampleError(`I could not play ${character.name}'s voice sample. Please try again.`);
        }
      };
      setVoiceSample({ characterId: character.id, phase: 'playing' });
      await audio.play();
    } catch {
      if (req !== voiceSampleReq.current) return;
      if (voiceAudioRef.current) {
        voiceAudioRef.current.onended = null;
        voiceAudioRef.current.onerror = null;
        voiceAudioRef.current.pause();
        voiceAudioRef.current = null;
      }
      if (voiceUrlRef.current) {
        URL.revokeObjectURL(voiceUrlRef.current);
        voiceUrlRef.current = null;
      }
      setVoiceSample(null);
      setVoiceSampleError(`I could not play ${character.name}'s voice sample. Please try again.`);
    }
  };

  const loadCharacters = useCallback(async () => {
    setCharsLoading(true);
    setCharsError(null);
    try {
      const { characters: list } = await api.listCharacters();
      setCharacters(list);
      setDraft((current) => {
        const kept = current.selectedIds.filter((id) => list.some((c) => c.id === id));
        return kept.length === current.selectedIds.length ? current : { ...current, selectedIds: kept };
      });
    } catch (error) {
      setCharsError(error instanceof Error ? error.message : 'I could not load your characters. Please try again.');
    } finally {
      setCharsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadCharacters();
  }, [loadCharacters]);

  // A voice sample belongs to step 3 and to a chosen character. Stop it when either changes.
  useEffect(() => {
    if (draft.step !== 2) stopVoiceSample();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draft.step]);

  useEffect(() => {
    if (voiceSample && !draft.selectedIds.includes(voiceSample.characterId)) stopVoiceSample();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draft.selectedIds, voiceSample]);

  useEffect(() => () => stopVoiceSample(), []);

  // Save the work in progress so a refresh does not lose the story.
  useEffect(() => {
    const timer = window.setTimeout(() => {
      try {
        localStorage.setItem(draftKey(userId), JSON.stringify(draft));
      } catch {
        // The studio works fine when storage is full or blocked.
      }
    }, 250);
    return () => window.clearTimeout(timer);
  }, [draft, userId]);

  const selectedChars = useMemo(
    () =>
      draft.selectedIds
        .map((id) => characters.find((c) => c.id === id))
        .filter((c): c is Character => Boolean(c)),
    [draft.selectedIds, characters],
  );

  const usableScript = useMemo(() => {
    if (!draft.script || !selectedChars.length) return null;
    try {
      const clean = sanitizeScript(draft.script, selectedChars, draft.settings.backgroundId);
      return clean.scenes.some((scene) => scene.lines.length > 0) ? clean : null;
    } catch {
      return null;
    }
  }, [draft.script, selectedChars, draft.settings.backgroundId]);

  // Keep the step valid when characters or lines are removed.
  useEffect(() => {
    if (charsLoading) return;
    if (draft.step >= 1 && selectedChars.length === 0) {
      setDraft((current) => (current.step === 0 ? current : { ...current, step: 0 }));
    } else if (draft.step === 2 && !usableScript) {
      setDraft((current) => (current.step === 1 ? current : { ...current, step: 1 }));
    }
  }, [charsLoading, draft.step, selectedChars.length, usableScript]);

  const previewTimeline = useMemo(() => {
    if (!usableScript) return null;
    try {
      const title = (usableScript.title || 'My Cartoon Story').trim() || 'My Cartoon Story';
      return buildEstimatedTimeline({
        title,
        script: usableScript,
        characters: selectedChars,
        aspect: draft.settings.aspect,
        duration: draft.settings.duration,
        backgroundId: draft.settings.backgroundId,
        musicId: draft.settings.musicId,
        captions: draft.settings.captions,
      });
    } catch {
      return null;
    }
  }, [
    usableScript,
    selectedChars,
    draft.settings.aspect,
    draft.settings.duration,
    draft.settings.backgroundId,
    draft.settings.musicId,
    draft.settings.captions,
  ]);

  const budget = wordBudget(draft.settings.duration);
  const rawWords = draft.script ? countScriptWords(draft.script) : 0;
  const lineCount = usableScript ? usableScript.scenes.reduce((sum, scene) => sum + scene.lines.length, 0) : 0;
  const wordCount = usableScript ? countScriptWords(usableScript) : 0;

  // ---------------------------------------------------------------------------
  // Character actions
  // ---------------------------------------------------------------------------

  const toggleCharacter = (id: string) => {
    setLimitMsg(null);
    if (!draft.selectedIds.includes(id) && draft.selectedIds.length >= MAX_CHARACTERS_PER_STORY) {
      setLimitMsg(`You can pick up to ${MAX_CHARACTERS_PER_STORY} characters for one story. Remove one to add another.`);
      return;
    }
    setDraft((current) => ({
      ...current,
      selectedIds: current.selectedIds.includes(id)
        ? current.selectedIds.filter((value) => value !== id)
        : [...current.selectedIds, id],
    }));
  };

  const openCreate = () => {
    setEditingChar(null);
    setBuilderOpen(true);
  };

  const openEdit = (character: Character) => {
    setEditingChar(character);
    setBuilderOpen(true);
  };

  const closeBuilder = () => {
    setBuilderOpen(false);
    setEditingChar(null);
  };

  const handleSaved = (saved: Character) => {
    const isNew = !characters.some((c) => c.id === saved.id);
    setCharacters((list) => (isNew ? [...list, saved] : list.map((c) => (c.id === saved.id ? saved : c))));
    setDraft((current) => {
      if (isNew && current.selectedIds.length < MAX_CHARACTERS_PER_STORY) {
        return { ...current, selectedIds: [...current.selectedIds, saved.id] };
      }
      return current;
    });
    closeBuilder();
  };

  const handleDeleted = (id: string) => {
    setCharacters((list) => list.filter((c) => c.id !== id));
    setDraft((current) => ({ ...current, selectedIds: current.selectedIds.filter((value) => value !== id) }));
    closeBuilder();
  };

  // ---------------------------------------------------------------------------
  // Story actions
  // ---------------------------------------------------------------------------

  const handleGenerateStory = async () => {
    setStoryError(null);
    setLimitMsg(null);
    const idea = draft.idea.trim();
    if (!idea) {
      setStoryError('Type a short idea first. Try “A talking dog opens a taco truck”.');
      return;
    }
    if (!selectedChars.length) {
      setStoryError('Pick at least one character first.');
      return;
    }
    setStoryBusy(true);
    try {
      const result = await api.generateScript({
        idea,
        characterIds: draft.selectedIds,
        duration: draft.settings.duration,
        backgroundId: draft.settings.backgroundId,
      });
      setDraft((current) => ({
        ...current,
        script: result.script,
        engine: result.engine,
        note: result.note ?? null,
      }));
    } catch (error) {
      setStoryError(error instanceof Error ? error.message : 'I could not write a story right now. Please try again.');
    } finally {
      setStoryBusy(false);
    }
  };

  const handleParseStory = async () => {
    setStoryError(null);
    const text = draft.pasteText.trim();
    if (!text) {
      setStoryError('Paste a story or some dialogue first.');
      return;
    }
    if (!selectedChars.length) {
      setStoryError('Pick at least one character first.');
      return;
    }
    setStoryBusy(true);
    try {
      const result = await api.parseScript({
        text,
        characterIds: draft.selectedIds,
        duration: draft.settings.duration,
        backgroundId: draft.settings.backgroundId,
      });
      setDraft((current) => ({
        ...current,
        script: result.script,
        engine: result.engine,
        note: result.note ?? null,
      }));
    } catch (error) {
      setStoryError(error instanceof Error ? error.message : 'I could not read that story. Check the lines and try again.');
    } finally {
      setStoryBusy(false);
    }
  };

  // ---------------------------------------------------------------------------
  // Settings & generation
  // ---------------------------------------------------------------------------

  const updateSettings = (patch: Partial<VideoSettings>) => {
    setDraft((current) => ({ ...current, settings: { ...current.settings, ...patch } }));
  };

  const goStep = (step: 0 | 1 | 2) => {
    if (step === 1 && !selectedChars.length) return;
    if (step === 2 && (!selectedChars.length || !usableScript)) return;
    setDraft((current) => ({ ...current, step }));
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleGenerateVideo = async () => {
    if (!usableScript || !draft.script) {
      setGenerateError('Add at least one line of dialogue first.');
      return;
    }
    stopVoiceSample();
    setGenerating(true);
    setGenerateError(null);
    try {
      const title = (usableScript.title || draft.script.title || 'My Cartoon Story').replace(/\s+/g, ' ').trim().slice(0, 80) || 'My Cartoon Story';
      const scriptToSend: StoryScript = {
        ...usableScript,
        title,
        source: draft.script.source ?? 'manual',
      };
      const { video } = await api.createVideo({
        title,
        script: scriptToSend,
        characterIds: draft.selectedIds,
        settings: draft.settings,
      });
      setGeneration(video);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (error) {
      setGenerateError(error instanceof Error ? error.message : 'I could not start your video. Please try again.');
    } finally {
      setGenerating(false);
    }
  };

  const startNewCartoon = () => {
    setGeneration(null);
    setGenerateError(null);
    setStoryError(null);
    setDraft((current) => ({
      ...current,
      step: 0,
      script: null,
      engine: null,
      note: null,
      idea: '',
      pasteText: '',
      mode: 'idea',
    }));
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  // ---------------------------------------------------------------------------
  // Render
  // ---------------------------------------------------------------------------

  const stepDefs = [
    { label: t('studio.step.characters'), icon: Users },
    { label: t('studio.step.story'), icon: PenLine },
    { label: t('studio.step.video'), icon: Clapperboard },
  ] as const;

  const canOpenStep = (index: number): boolean => {
    if (index === 0) return true;
    if (index === 1) return selectedChars.length > 0;
    return selectedChars.length > 0 && Boolean(usableScript);
  };

  const sceneMeta = SCENE_META.find((scene) => scene.id === draft.settings.backgroundId) ?? SCENE_META[0];
  const scriptIsFallbackNote = Boolean(draft.note && /did not|not suitable|could not/i.test(draft.note));

  return (
    <div className="mx-auto max-w-[1400px] px-4 pb-16 pt-6 sm:px-6">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-extrabold uppercase tracking-[0.18em] text-violet">Your studio</p>
          <h1 className="mt-1 font-display text-3xl font-bold tracking-tight text-ink sm:text-4xl">Make a cartoon</h1>
        </div>
        <p className="max-w-sm text-sm font-semibold text-ink/55">
          {user ? `Welcome back, ${user.name.split(' ')[0]}! ` : ''}Make a cartoon in three easy steps. Your progress saves as you go.
        </p>
      </div>

      {/* Stepper */}
      <ol className="mt-5 flex items-stretch gap-1.5 sm:gap-2.5" aria-label="Cartoon steps">
        {stepDefs.map((stepDef, index) => {
          const Icon = stepDef.icon;
          const active = draft.step === index;
          const done = draft.step > index;
          const enabled = canOpenStep(index);
          return (
            <li key={stepDef.label} className="flex min-w-0 flex-1 items-center gap-1.5 sm:gap-2.5">
              <button
                type="button"
                onClick={() => goStep(index as 0 | 1 | 2)}
                disabled={!enabled}
                aria-current={active ? 'step' : undefined}
                className={`flex min-w-0 flex-1 items-center gap-2 rounded-2xl border-2 px-2.5 py-2 text-left transition sm:px-3.5 sm:py-2.5 ${
                  active
                    ? 'border-ink bg-violet text-white shadow-pop-sm'
                    : enabled
                      ? 'border-ink/10 bg-white text-ink hover:border-violet/50'
                      : 'cursor-not-allowed border-ink/5 bg-white/50 text-ink/30'
                }`}
              >
                <span
                  className={`hidden h-7 w-7 shrink-0 items-center justify-center rounded-full font-display text-sm font-bold sm:flex ${
                    active ? 'bg-sunny text-ink' : done ? 'bg-violet-soft text-violet-dark' : 'bg-ink/5 text-ink/50'
                  }`}
                >
                  {done ? <Check size={15} strokeWidth={3} /> : <Icon size={15} />}
                </span>
                <span className="min-w-0">
                  <span className="block text-[9px] font-extrabold uppercase tracking-wider opacity-60 sm:text-[10px]">Step {index + 1}</span>
                  <span className="block truncate font-display text-xs font-semibold sm:text-sm">{stepDef.label}</span>
                </span>
              </button>
              {index < stepDefs.length - 1 && <span aria-hidden className="hidden h-0.5 w-4 shrink-0 rounded-full bg-ink/10 sm:block md:w-6" />}
            </li>
          );
        })}
      </ol>

      <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px] xl:grid-cols-[minmax(0,1fr)_420px]">
        {/* Left column: steps */}
        <div className="min-w-0 space-y-5">
          {/* ------------------------------ Step 1: Characters ------------------------------ */}
          {draft.step === 0 && (
            <section className="card animate-pop-in p-5 sm:p-6">
              <StepHeading
                step={1}
                title="Pick your characters"
                text="Choose 1 to 4 characters from your library. Tap a card to select it, or make someone new."
              />

              {charsError && (
                <div className="alert-error mt-4" role="alert">
                  <span className="flex-1">{charsError}</span>
                  <button type="button" onClick={() => void loadCharacters()} className="shrink-0 underline">
                    Try again
                  </button>
                </div>
              )}

              {charsLoading ? (
                <div className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-3" aria-label="Loading characters">
                  {[0, 1, 2].map((item) => (
                    <div key={item} className="animate-pulse rounded-3xl border-2 border-ink/5 bg-white p-3">
                      <div className="aspect-square rounded-2xl bg-violet-soft/60" />
                      <div className="mt-3 h-4 w-2/3 rounded-full bg-ink/10" />
                      <div className="mt-2 h-3 w-1/2 rounded-full bg-ink/5" />
                    </div>
                  ))}
                </div>
              ) : (
                <div className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                  <button
                    type="button"
                    onClick={openCreate}
                    className="group flex min-h-[240px] flex-col items-center justify-center gap-2 rounded-3xl border-[2.5px] border-dashed border-violet/40 bg-violet-soft/40 p-4 text-violet transition hover:border-violet hover:bg-violet-soft"
                  >
                    <span className="flex h-14 w-14 items-center justify-center rounded-2xl border-2 border-ink bg-sunny text-ink shadow-pop-sm transition group-hover:scale-105">
                      <Plus size={28} />
                    </span>
                    <span className="font-display text-lg font-semibold">New character</span>
                    <span className="text-xs font-bold text-ink/50">Mix traits, clothes and voice</span>
                  </button>

                  {characters.map((character) => {
                    const order = draft.selectedIds.indexOf(character.id);
                    const selected = order >= 0;
                    return (
                      <div
                        key={character.id}
                        className={`relative rounded-3xl border-2 p-3 transition ${
                          selected
                            ? 'border-violet bg-violet-soft shadow-pop-sm'
                            : 'border-ink/10 bg-white hover:border-violet/50 hover:shadow-soft'
                        }`}
                      >
                        <button
                          type="button"
                          onClick={() => toggleCharacter(character.id)}
                          aria-pressed={selected}
                          aria-label={`${selected ? 'Remove' : 'Select'} ${character.name}`}
                          className="block w-full text-left"
                        >
                          <div className="relative aspect-square overflow-hidden rounded-2xl bg-gradient-to-br from-lilac/80 via-white to-bubble/70">
                            <CharacterCanvas character={character} size={420} className="block h-full w-full" />
                            {selected && (
                              <>
                                <span className="absolute left-2 top-2 z-10 flex h-7 w-7 items-center justify-center rounded-full border-2 border-ink bg-violet text-white shadow-pop-sm">
                                  <Check size={15} strokeWidth={3} />
                                </span>
                                <span className="absolute right-2 top-2 z-10 flex h-7 w-7 items-center justify-center rounded-full border-2 border-ink bg-sunny font-display text-sm font-bold text-ink shadow-pop-sm">
                                  {order + 1}
                                </span>
                              </>
                            )}
                          </div>
                          <div className="mt-2 min-w-0 px-1 pr-9">
                            <p className="truncate font-display text-lg font-semibold text-ink">{character.name}</p>
                            <p className="truncate text-xs font-bold text-ink/50">
                              {speciesInfo(character.traits.species).label} · {voiceSummaryShort(character.voice)}
                            </p>
                          </div>
                        </button>
                        <button
                          type="button"
                          onClick={() => openEdit(character)}
                          className="absolute bottom-3 right-3 flex h-8 w-8 items-center justify-center rounded-xl border-2 border-ink/10 bg-white text-ink/55 transition hover:border-ink hover:text-ink"
                          aria-label={`Edit ${character.name}`}
                          title={`Edit ${character.name}`}
                        >
                          <Pencil size={14} />
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}

              {!charsLoading && !charsError && characters.length === 0 && (
                <p className="mt-4 rounded-2xl bg-cream px-4 py-3 text-sm font-semibold text-ink/55">
                  Your library is empty for now. Tap “New character” to make your first one.
                </p>
              )}

              {limitMsg && <div className="alert-warn mt-4">{limitMsg}</div>}

              <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t-2 border-ink/5 pt-5">
                <p className="text-sm font-bold text-ink/55">
                  {selectedChars.length === 0
                    ? 'Pick at least one character to continue.'
                    : `${selectedChars.length} of ${MAX_CHARACTERS_PER_STORY} selected: ${selectedChars.map((c) => c.name).join(', ')}`}
                </p>
                <button type="button" onClick={() => goStep(1)} disabled={!selectedChars.length} className="btn btn-primary">
                  {t('studio.next.story')} <ArrowRight size={18} />
                </button>
              </div>
            </section>
          )}

          {/* ------------------------------ Step 2: Story ------------------------------ */}
          {draft.step === 1 && (
            <section className="card animate-pop-in p-5 sm:p-6">
              <StepHeading
                step={2}
                title="Write your story"
                text="Type one idea and let the Story Helper draft it, or paste your own story. You can edit every line before you make the video."
              />

              <div className="mt-5 inline-flex rounded-2xl border-2 border-ink/10 bg-white p-1" role="tablist" aria-label="Story mode">
                <button
                  type="button"
                  role="tab"
                  aria-selected={draft.mode === 'idea'}
                  onClick={() => setDraft((current) => ({ ...current, mode: 'idea' }))}
                  className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 font-display text-sm font-semibold transition sm:px-4 ${
                    draft.mode === 'idea' ? 'bg-violet text-white shadow-pop-sm' : 'text-ink/60 hover:text-ink'
                  }`}
                >
                  <Sparkles size={15} /> I have an idea
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={draft.mode === 'paste'}
                  onClick={() => setDraft((current) => ({ ...current, mode: 'paste' }))}
                  className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 font-display text-sm font-semibold transition sm:px-4 ${
                    draft.mode === 'paste' ? 'bg-violet text-white shadow-pop-sm' : 'text-ink/60 hover:text-ink'
                  }`}
                >
                  <FileText size={15} /> Paste a story
                </button>
              </div>

              {storyError && (
                <div className="alert-error mt-4" role="alert">
                  {storyError}
                </div>
              )}

              {draft.mode === 'idea' ? (
                <div className="mt-4 space-y-3">
                  <div>
                    <label className="label" htmlFor="story-idea">
                      Your idea
                    </label>
                    <textarea
                      id="story-idea"
                      className="input min-h-[94px] resize-y"
                      rows={3}
                      maxLength={500}
                      placeholder="A shy robot opens a lemonade stand on the moon"
                      value={draft.idea}
                      onChange={(event) => setDraft((current) => ({ ...current, idea: event.target.value }))}
                    />
                    <div className="mt-1 flex items-center justify-between text-xs font-bold text-ink/45">
                      <span>One or two sentences is enough.</span>
                      <span>{draft.idea.length} / 500</span>
                    </div>
                  </div>
                  <div>
                    <p className="mb-1.5 text-xs font-extrabold text-ink/45">Need a spark? Tap an idea to try it:</p>
                    <div className="flex flex-wrap gap-2">
                      {STORY_IDEAS.map((idea) => (
                        <button
                          key={idea}
                          type="button"
                          onClick={() => setDraft((current) => ({ ...current, idea }))}
                          className="chip !px-3 !py-1.5 !text-xs"
                        >
                          {idea}
                        </button>
                      ))}
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-3 pt-1">
                    <button
                      type="button"
                      onClick={handleGenerateStory}
                      disabled={storyBusy || !draft.idea.trim()}
                      className="btn btn-primary"
                    >
                      {storyBusy ? <Loader2 size={18} className="animate-spin" /> : <Wand2 size={18} />}
                      {storyBusy ? 'Writing your story...' : draft.script ? 'Write a new story' : 'Write my story'}
                    </button>
                    <span className="text-xs font-bold text-ink/50">
                      {features.aiScripts
                        ? `AI story writer is on (${features.scriptModel}).`
                        : 'Built-in story writer · works without API keys.'}
                    </span>
                  </div>
                </div>
              ) : (
                <div className="mt-4 space-y-3">
                  <div>
                    <label className="label" htmlFor="story-paste">
                      Paste your story or dialogue
                    </label>
                    <textarea
                      id="story-paste"
                      className="input min-h-[200px] resize-y"
                      rows={9}
                      maxLength={12000}
                      placeholder={"Maya: Hello Taco! Look at that big red balloon.\nTaco: Wow! Can we catch it?\nMaya: Let's run!\nTaco: We did it! Best day ever!"}
                      value={draft.pasteText}
                      onChange={(event) => setDraft((current) => ({ ...current, pasteText: event.target.value }))}
                    />
                    <p className="mt-1.5 text-xs font-semibold leading-snug text-ink/50">
                      Write lines like <span className="font-extrabold text-ink/70">Name: What they say</span>. Or paste a short story and we
                      will share the lines out. Use only your selected characters for the best match.
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-3 pt-1">
                    <button
                      type="button"
                      onClick={handleParseStory}
                      disabled={storyBusy || !draft.pasteText.trim()}
                      className="btn btn-primary"
                    >
                      {storyBusy ? <Loader2 size={18} className="animate-spin" /> : <FileText size={18} />}
                      {storyBusy ? 'Reading your story...' : 'Turn it into scenes'}
                    </button>
                    <span className="text-xs font-bold text-ink/50">We add emotions, gestures and scene breaks for you.</span>
                  </div>
                </div>
              )}

              {draft.script && (
                <>
                  <div className="mt-5 flex flex-wrap items-center gap-2">
                    <span className="rounded-full border-2 border-ink/10 bg-white px-3 py-1 text-xs font-extrabold text-ink/60">
                      {draft.engine === 'ai' ? '✨ AI story writer' : draft.engine === 'paste' ? '📋 From your story' : '🪄 Built-in story writer'}
                    </span>
                    <span className="rounded-full border-2 border-ink/10 bg-white px-3 py-1 text-xs font-extrabold text-ink/60">
                      Editable below
                    </span>
                  </div>
                  {draft.note && (
                    <div className={`mt-2 ${scriptIsFallbackNote ? 'alert-warn' : 'alert-info'}`}>{draft.note}</div>
                  )}
                  <StoryEditor
                    script={draft.script}
                    characters={selectedChars}
                    duration={draft.settings.duration}
                    onChange={(script) => setDraft((current) => ({ ...current, script }))}
                  />
                </>
              )}

              {!draft.script && (
                <div className="mt-5 rounded-2xl border-2 border-dashed border-ink/15 bg-white/60 px-5 py-8 text-center">
                  <p className="font-display text-lg font-semibold text-ink/70">Your story will appear here</p>
                  <p className="mx-auto mt-1 max-w-md text-sm font-semibold leading-relaxed text-ink/50">
                    Type an idea and press “Write my story”, or paste your own story. Then edit every line, emotion and gesture before you make
                    the video.
                  </p>
                </div>
              )}

              <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t-2 border-ink/5 pt-5">
                <button type="button" onClick={() => goStep(0)} className="btn btn-outline">
                  <ArrowLeft size={17} /> Back to characters
                </button>
                <div className="flex flex-wrap items-center gap-3">
                  {draft.script && !usableScript && (
                    <span className="text-xs font-bold text-ink/50">Add at least one line of dialogue to continue.</span>
                  )}
                  <button type="button" onClick={() => goStep(2)} disabled={!usableScript} className="btn btn-primary">
                    {t('studio.next.video')} <ArrowRight size={18} />
                  </button>
                </div>
              </div>
            </section>
          )}

          {/* ------------------------------ Step 3: Settings & generate ------------------------------ */}
          {draft.step === 2 && (
            <div className="animate-pop-in space-y-5">
              {generation && (
                <GenerationPanel
                  key={generation.id}
                  initial={generation}
                  onEdit={() => setGeneration(null)}
                  onNew={startNewCartoon}
                />
              )}

              <section className="card p-5 sm:p-6">
                <StepHeading
                  step={3}
                  title="Pick a scene and make your video"
                  text="Choose where the story happens, how long it is, and what it sounds like. Your preview updates as you pick."
                />

                <div className="mt-6 space-y-6">
                  {/* Scene */}
                  <div>
                    <span className="label">Scene</span>
                    <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-5" role="group" aria-label="Background scene">
                      {SCENE_META.map((scene) => {
                        const active = draft.settings.backgroundId === scene.id;
                        return (
                          <button
                            key={scene.id}
                            type="button"
                            aria-pressed={active}
                            onClick={() => updateSettings({ backgroundId: scene.id })}
                            className={`rounded-2xl border-2 px-2 py-3 text-center transition ${
                              active
                                ? 'border-violet bg-violet-soft shadow-pop-sm'
                                : 'border-ink/10 bg-white hover:border-violet/50 hover:bg-violet-soft/40'
                            }`}
                          >
                            <span className="block text-3xl leading-none" aria-hidden>
                              {scene.emoji}
                            </span>
                            <span className={`mt-1.5 block font-display text-sm font-semibold ${active ? 'text-violet-dark' : 'text-ink'}`}>
                              {scene.label}
                            </span>
                            <span className="mt-0.5 hidden text-[10px] font-bold leading-tight text-ink/45 sm:block">{scene.blurb}</span>
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {/* Format + length */}
                  <div className="grid gap-5 sm:grid-cols-2">
                    <div>
                      <span className="label">Video shape</span>
                      <div className="grid gap-2.5" role="group" aria-label="Video aspect ratio">
                        <button
                          type="button"
                          aria-pressed={draft.settings.aspect === '16:9'}
                          onClick={() => updateSettings({ aspect: '16:9' })}
                          className={`flex items-center gap-3 rounded-2xl border-2 p-3 text-left transition ${
                            draft.settings.aspect === '16:9'
                              ? 'border-violet bg-violet-soft shadow-pop-sm'
                              : 'border-ink/10 bg-white hover:border-violet/50'
                          }`}
                        >
                          <span
                            className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border-2 border-ink ${
                              draft.settings.aspect === '16:9' ? 'bg-violet text-white' : 'bg-cream text-ink/60'
                            }`}
                          >
                            <Monitor size={19} />
                          </span>
                          <span>
                            <span className="block font-display text-base font-semibold text-ink">YouTube</span>
                            <span className="block text-[11px] font-bold text-ink/50">16:9 · 1920 × 1080</span>
                          </span>
                        </button>
                        <button
                          type="button"
                          aria-pressed={draft.settings.aspect === '9:16'}
                          onClick={() => updateSettings({ aspect: '9:16' })}
                          className={`flex items-center gap-3 rounded-2xl border-2 p-3 text-left transition ${
                            draft.settings.aspect === '9:16'
                              ? 'border-violet bg-violet-soft shadow-pop-sm'
                              : 'border-ink/10 bg-white hover:border-violet/50'
                          }`}
                        >
                          <span
                            className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border-2 border-ink ${
                              draft.settings.aspect === '9:16' ? 'bg-violet text-white' : 'bg-cream text-ink/60'
                            }`}
                          >
                            <Smartphone size={19} />
                          </span>
                          <span>
                            <span className="block font-display text-base font-semibold text-ink">Shorts & Reels</span>
                            <span className="block text-[11px] font-bold text-ink/50">9:16 · 1080 × 1920</span>
                          </span>
                        </button>
                      </div>
                    </div>

                    <div>
                      <span className="label">Length</span>
                      <div className="grid grid-cols-4 gap-2" role="group" aria-label="Video length">
                        {DURATION_OPTIONS.map((option) => {
                          const active = draft.settings.duration === option.value;
                          return (
                            <button
                              key={option.value}
                              type="button"
                              aria-pressed={active}
                              onClick={() => updateSettings({ duration: option.value })}
                              className={`rounded-2xl border-2 px-1 py-2.5 text-center transition ${
                                active
                                  ? 'border-violet bg-violet-soft shadow-pop-sm'
                                  : 'border-ink/10 bg-white hover:border-violet/50'
                              }`}
                            >
                              <span className={`block font-display text-lg font-semibold ${active ? 'text-violet-dark' : 'text-ink'}`}>
                                {option.label}
                              </span>
                              <span className="mt-0.5 block text-[10px] font-bold leading-tight text-ink/45">{option.hint}</span>
                            </button>
                          );
                        })}
                      </div>
                      <p className="mt-2 text-xs font-semibold leading-snug text-ink/50">
                        This length fits about <span className="font-extrabold text-ink/70">{budget} words</span> of dialogue after the
                        short studio intro.
                      </p>
                      {rawWords > budget && (
                        <div className="alert-warn mt-2 !px-3 !py-2 !text-xs">
                          Your story has {rawWords} words. Extra words are trimmed to fit {draft.settings.duration} seconds.
                        </div>
                      )}
                    </div>
                  </div>

                  {/* Music */}
                  <div>
                    <span className="label">Music</span>
                    <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-5" role="group" aria-label="Background music">
                      {MUSIC_OPTIONS.map((option) => {
                        const active = draft.settings.musicId === option.id;
                        return (
                          <button
                            key={option.id}
                            type="button"
                            aria-pressed={active}
                            onClick={() => updateSettings({ musicId: option.id })}
                            className={`rounded-2xl border-2 px-2 py-2.5 text-center transition ${
                              active
                                ? 'border-violet bg-violet-soft shadow-pop-sm'
                                : 'border-ink/10 bg-white hover:border-violet/50'
                            }`}
                          >
                            <span className="block text-xl leading-none" aria-hidden>
                              {MUSIC_EMOJI[option.id]}
                            </span>
                            <span className={`mt-1 block font-display text-sm font-semibold ${active ? 'text-violet-dark' : 'text-ink'}`}>
                              {option.label}
                            </span>
                            <span className="mt-0.5 hidden text-[10px] font-bold leading-tight text-ink/45 sm:block">{option.hint}</span>
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {/* Voice samples */}
                  <div>
                    <span className="label flex items-center gap-1.5">
                      <Volume2 size={16} className="text-violet" /> Hear your characters
                    </span>
                    <p className="text-xs font-semibold leading-snug text-ink/50">
                      Play a short sample of each chosen character&apos;s voice. The full voices and music are added when you make the
                      video.
                    </p>
                    <div className="mt-2.5 grid gap-2.5 sm:grid-cols-2" aria-label="Voice samples">
                      {selectedChars.map((character) => {
                        const active = voiceSample?.characterId === character.id;
                        const phase = active ? voiceSample.phase : null;
                        const otherLoading = voiceSample?.phase === 'loading' && !active;
                        return (
                          <div
                            key={character.id}
                            className={`flex items-center gap-3 rounded-2xl border-2 p-2.5 transition ${
                              active ? 'border-violet bg-violet-soft/60' : 'border-ink/10 bg-white'
                            }`}
                          >
                            <span className="block h-12 w-12 shrink-0 overflow-hidden rounded-xl border-2 border-ink/10 bg-gradient-to-br from-lilac/80 via-white to-bubble/70">
                              <CharacterCanvas character={character} size={120} className="block h-full w-full" />
                            </span>
                            <div className="min-w-0 flex-1">
                              <p className="truncate font-display text-base font-semibold leading-tight text-ink">{character.name}</p>
                              <p className="truncate text-[11px] font-bold text-ink/50">{voiceSummaryShort(character.voice)}</p>
                            </div>
                            <button
                              type="button"
                              onClick={() => void handlePlayVoiceSample(character)}
                              disabled={otherLoading}
                              aria-label={phase === 'playing' ? `Stop ${character.name}'s voice sample` : `Play ${character.name}'s voice sample`}
                              className={`btn btn-sm shrink-0 ${phase ? 'btn-coral' : 'btn-outline'}`}
                            >
                              {phase === 'loading' ? (
                                <Loader2 size={15} className="animate-spin" />
                              ) : phase === 'playing' ? (
                                <Square size={13} fill="currentColor" />
                              ) : (
                                <Mic size={15} />
                              )}
                              {phase === 'loading' ? 'Loading...' : phase === 'playing' ? 'Stop' : 'Hear voice'}
                            </button>
                          </div>
                        );
                      })}
                    </div>
                    {voiceSampleError && (
                      <p className="mt-2 text-xs font-bold text-[#A3331B]" role="alert">
                        {voiceSampleError}
                      </p>
                    )}
                  </div>

                  {/* Captions */}
                  <div className="flex items-center justify-between gap-4 rounded-2xl border-2 border-ink/10 bg-white p-3.5">
                    <div>
                      <p className="flex items-center gap-2 font-display text-base font-semibold text-ink">
                        <Captions size={18} className="text-violet" /> Auto captions
                      </p>
                      <p className="mt-0.5 text-xs font-semibold leading-snug text-ink/50">
                        Show the speaker&apos;s name and big, easy-to-read words at the bottom of the video.
                      </p>
                    </div>
                    <button
                      type="button"
                      role="switch"
                      aria-checked={draft.settings.captions}
                      aria-label="Auto captions"
                      onClick={() => updateSettings({ captions: !draft.settings.captions })}
                      className={`relative h-8 w-14 shrink-0 rounded-full border-2 border-ink transition-colors ${
                        draft.settings.captions ? 'bg-violet' : 'bg-ink/15'
                      }`}
                    >
                      <span
                        className={`absolute top-1/2 h-5 w-5 -translate-y-1/2 rounded-full border-2 border-ink bg-white transition-all ${
                          draft.settings.captions ? 'left-[27px]' : 'left-[3px]'
                        }`}
                      />
                    </button>
                  </div>

                  {/* Summary */}
                  {usableScript && (
                    <div className="rounded-2xl border-2 border-ink/10 bg-cream/70 p-4">
                      <p className="text-xs font-extrabold uppercase tracking-wide text-ink/45">Almost there</p>
                      <p className="mt-1 font-display text-lg font-semibold leading-snug text-ink">
                        {(usableScript.title || 'My Cartoon Story').trim() || 'My Cartoon Story'}
                      </p>
                      <p className="mt-1 text-sm font-semibold text-ink/60">
                        {selectedChars.length} {selectedChars.length === 1 ? 'character' : 'characters'} · {lineCount}{' '}
                        {lineCount === 1 ? 'line' : 'lines'} · {wordCount} words · {draft.settings.duration} seconds · {sceneMeta.label} ·{' '}
                        {draft.settings.aspect === '16:9' ? 'YouTube 16:9' : 'Shorts 9:16'}
                      </p>
                    </div>
                  )}

                  {!generation && (
                    <>
                      {generateError && (
                        <div className="alert-error" role="alert">
                          {generateError}
                        </div>
                      )}
                      <div>
                        <button
                          type="button"
                          onClick={handleGenerateVideo}
                          disabled={generating || !usableScript}
                          className="btn btn-primary w-full !py-4 !text-lg"
                        >
                          {generating ? <Loader2 size={20} className="animate-spin" /> : <Sparkles size={20} />}
                          {generating ? 'Starting your video...' : t('studio.generate')}
                        </button>
                        <p className="mt-2 text-center text-xs font-semibold leading-snug text-ink/50">
                          We make a 1080p MP4 with voices, music, captions, the Legenddary Studio intro and a small watermark. Most videos are
                          ready in about a minute.
                        </p>
                      </div>
                    </>
                  )}
                </div>

                <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t-2 border-ink/5 pt-5">
                  <button type="button" onClick={() => goStep(1)} className="btn btn-outline">
                    <ArrowLeft size={17} /> Back to story
                  </button>
                  <span className="hidden text-xs font-bold text-ink/45 sm:block">Step 3 of 3</span>
                </div>
              </section>
            </div>
          )}
        </div>

        {/* Right column: live preview */}
        <aside className="order-last space-y-3 lg:sticky lg:top-24 lg:order-none lg:self-start">
          <div className="card bg-paper p-3">
            <PreviewPlayer
              timeline={previewTimeline}
              aspect={draft.settings.aspect}
              placeholderTitle="Your live preview"
              placeholderText={
                selectedChars.length
                  ? 'Write or edit your story, and your cartoon will play here.'
                  : 'Pick at least one character to start your preview.'
              }
              loadAudio={() => {
                if (!usableScript) throw new Error('Add a line of dialogue first to hear the preview.');
                return api.previewTrack({
                  script: usableScript,
                  characterIds: selectedChars.map((character) => character.id),
                  duration: draft.settings.duration,
                  musicId: draft.settings.musicId,
                });
              }}
            />
            <p className="mt-2 px-1 text-xs font-semibold leading-snug text-ink/50">{t('preview.sound')}</p>
          </div>

          {previewTimeline && draft.script && (
            <div className="card p-4">
              <p className="truncate font-display text-base font-semibold text-ink">
                {(draft.script.title || 'My Cartoon Story').trim() || 'My Cartoon Story'}
              </p>
              <div className="mt-2 flex flex-wrap gap-1.5 text-[11px] font-extrabold text-ink/60">
                <span className="rounded-full border-2 border-ink/10 bg-cream px-2.5 py-1">{draft.settings.duration}s</span>
                <span className="rounded-full border-2 border-ink/10 bg-cream px-2.5 py-1">
                  {draft.settings.aspect === '16:9' ? 'YouTube 16:9' : 'Shorts 9:16'}
                </span>
                <span className="rounded-full border-2 border-ink/10 bg-cream px-2.5 py-1">{sceneMeta.label}</span>
                <span className="rounded-full border-2 border-ink/10 bg-cream px-2.5 py-1">
                  {MUSIC_OPTIONS.find((option) => option.id === draft.settings.musicId)?.label}
                </span>
                {draft.settings.captions && (
                  <span className="rounded-full border-2 border-ink/10 bg-cream px-2.5 py-1">Captions</span>
                )}
              </div>
              <p className="mt-2.5 text-xs font-semibold leading-snug text-ink/50">
                This preview uses the same cartoon engine as your final video, with estimated timing for voices.
              </p>
            </div>
          )}
        </aside>
      </div>

      <CharacterBuilder
        open={builderOpen}
        character={editingChar}
        onClose={closeBuilder}
        onSaved={handleSaved}
        onDeleted={handleDeleted}
      />
    </div>
  );
}
