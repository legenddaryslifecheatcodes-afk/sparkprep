import { useEffect, useRef, useState } from 'react';
import {
  ImagePlus,
  Loader2,
  Mic,
  Square,
  Shuffle,
  Trash2,
  Wand2,
  X,
} from 'lucide-react';
import type {
  Character,
  CharacterTraits,
  HairStyleId,
  HairTextureId,
  HeadwearId,
  HeritageId,
  OutfitId,
  SpeciesId,
  VoiceAccent,
  VoiceAge,
  VoiceGender,
  VoiceProfile,
  VoiceTone,
} from '../../shared/types.js';
import {
  BODY_TYPES,
  CREATURE_COLORS,
  HAIR_COLORS,
  HAIR_STYLES,
  HAIR_TEXTURES,
  HEADWEAR,
  HERITAGE_OPTIONS,
  OUTFIT_COLORS,
  OUTFIT_GROUPS,
  OUTFITS,
  SKIN_TONES,
  SPECIES_OPTIONS,
  VOICE_ACCENTS,
  VOICE_AGES,
  VOICE_GENDERS,
  VOICE_TONES,
  ageLabelFromYears,
  createCharacterDraft,
  defaultTraitsForSpecies,
  randomCharacterDraft,
  speciesInfo,
  speciesKind,
  voiceAgeFromYears,
  voiceLabel,
} from '../../shared/characterOptions.js';
import { describeCharacter, describeSummary } from '../../shared/describeCharacter.js';
import { CharacterCanvas } from './CharacterCanvas.js';
import { api } from '../lib/api.js';
import { clone } from '../lib/clone.js';
import { analyzePhoto } from '../lib/photoMatch.js';

interface CharacterBuilderProps {
  open: boolean;
  character: Character | null;
  onClose: () => void;
  onSaved: (character: Character) => void;
  onDeleted?: (id: string) => void;
}

const FUN_NAMES = ['Milo', 'Ziggy', 'Luna', 'Pip', 'Nova', 'Cleo', 'Ollie', 'Juno', 'Remy', 'Suki', 'Bolt', 'Waffles', 'Indigo', 'Poppy', 'Theo', 'Zara'];

function pickName(): string {
  return FUN_NAMES[Math.floor(Math.random() * FUN_NAMES.length)];
}

function Fieldset({ title, hint, children }: { title: string; hint?: string; children: React.ReactNode }) {
  return (
    <section className="space-y-3 border-t-2 border-ink/5 pt-5 first:border-t-0 first:pt-0">
      <div>
        <h3 className="font-display text-lg font-semibold text-ink">{title}</h3>
        {hint && <p className="mt-0.5 text-sm font-semibold leading-snug text-ink/50">{hint}</p>}
      </div>
      {children}
    </section>
  );
}

function Swatches({
  label,
  colors,
  value,
  onPick,
}: {
  label: string;
  colors: readonly { name: string; hex: string }[];
  value: string;
  onPick: (hex: string) => void;
}) {
  const active = value.toUpperCase();
  return (
    <div>
      <span className="label">{label}</span>
      <div className="flex flex-wrap gap-2" role="group" aria-label={label}>
        {colors.map((color) => {
          const isActive = color.hex.toUpperCase() === active;
          return (
            <button
              key={color.hex + color.name}
              type="button"
              title={color.name}
              aria-label={color.name}
              aria-pressed={isActive}
              onClick={() => onPick(color.hex)}
              className={`h-8 w-8 rounded-full border-2 transition hover:scale-110 ${
                isActive ? 'scale-110 border-ink ring-2 ring-violet ring-offset-2' : 'border-ink/15'
              }`}
              style={{ backgroundColor: color.hex }}
            />
          );
        })}
        <span className="self-center pl-1 text-xs font-bold text-ink/45">{colors.find((c) => c.hex.toUpperCase() === active)?.name ?? 'Custom'}</span>
      </div>
    </div>
  );
}

function Chips<T extends string>({
  options,
  value,
  onChange,
  ariaLabel,
}: {
  options: readonly { id: T; label: string; emoji?: string }[];
  value: T;
  onChange: (value: T) => void;
  ariaLabel: string;
}) {
  return (
    <div className="flex flex-wrap gap-2" role="group" aria-label={ariaLabel}>
      {options.map((option) => (
        <button
          key={option.id}
          type="button"
          aria-pressed={value === option.id}
          onClick={() => onChange(option.id)}
          className={`chip ${value === option.id ? 'chip-active' : ''}`}
        >
          {option.emoji && <span aria-hidden>{option.emoji}</span>}
          {option.label}
        </button>
      ))}
    </div>
  );
}

export function CharacterBuilder({ open, character, onClose, onSaved, onDeleted }: CharacterBuilderProps) {
  const [draft, setDraft] = useState<Character>(() => createCharacterDraft(FUN_NAMES[0]));
  const [describe, setDescribe] = useState('');
  const [understood, setUnderstood] = useState<string[]>([]);
  const [describeMsg, setDescribeMsg] = useState('');
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const [photoPreview, setPhotoPreview] = useState<string | null>(null);
  const [photoBusy, setPhotoBusy] = useState(false);
  const [photoMsg, setPhotoMsg] = useState<string | null>(null);
  const [photoError, setPhotoError] = useState<string | null>(null);
  const [photoDrag, setPhotoDrag] = useState(false);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const previewReq = useRef(0);
  const photoInputRef = useRef<HTMLInputElement | null>(null);
  const photoUrlRef = useRef<string | null>(null);
  const photoReq = useRef(0);

  const clearPhoto = () => {
    photoReq.current += 1;
    if (photoUrlRef.current) {
      URL.revokeObjectURL(photoUrlRef.current);
      photoUrlRef.current = null;
    }
    setPhotoPreview(null);
    setPhotoBusy(false);
    setPhotoMsg(null);
    setPhotoError(null);
  };

  const stopPreview = () => {
    previewReq.current += 1;
    if (audioRef.current) {
      audioRef.current.onended = null;
      audioRef.current.onerror = null;
      audioRef.current.pause();
      audioRef.current = null;
    }
    setPreviewing(false);
  };

  useEffect(() => {
    if (!open) {
      clearPhoto();
      stopPreview();
      return;
    }
    setError(null);
    setVoiceError(null);
    setDescribe('');
    setDescribeMsg('');
    setUnderstood([]);
    clearPhoto();
    stopPreview();
    if (character) {
      setDraft(clone(character));
    } else {
      const fresh = createCharacterDraft(pickName());
      fresh.voice.age = voiceAgeFromYears(fresh.traits.age);
      setDraft(fresh);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, character]);

  useEffect(() => {
    if (!open) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => {
      document.body.style.overflow = previous;
      window.removeEventListener('keydown', onKey);
    };
  }, [open, onClose]);

  useEffect(
    () => () => {
      stopPreview();
      if (photoUrlRef.current) URL.revokeObjectURL(photoUrlRef.current);
    },
    [],
  );

  if (!open) return null;

  const kind = speciesKind(draft.traits.species);
  const info = speciesInfo(draft.traits.species);
  const hairColorLabel = kind === 'human' ? 'Hair color' : 'Hair / accent color';

  const patchTraits = (patch: Partial<CharacterTraits>) => {
    setDraft((current) => {
      let traits: CharacterTraits = { ...current.traits, ...patch };
      let voice: VoiceProfile = current.voice;

      if (patch.species && patch.species !== current.traits.species) {
        const nextKind = speciesKind(patch.species);
        const heritage: HeritageId =
          nextKind === 'human' ? (current.traits.heritage === 'own' ? 'mixed' : current.traits.heritage) : 'own';
        const fresh = defaultTraitsForSpecies(patch.species as SpeciesId, heritage);
        traits = {
          ...fresh,
          outfit: current.traits.outfit,
          outfitColor: current.traits.outfitColor,
          outfitAccent: current.traits.outfitAccent,
          headwear: current.traits.headwear,
          age: current.traits.age,
          build: current.traits.build,
          height: current.traits.height,
        };
      }

      if (patch.heritage !== undefined) {
        if (traits.species === 'human') {
          if (patch.heritage !== 'own') {
            const found = HERITAGE_OPTIONS.find((h) => h.id === patch.heritage);
            if (found?.defaultSkin) traits.skinTone = found.defaultSkin;
          }
        } else {
          traits.heritage = 'own';
        }
      }

      if (patch.age !== undefined) {
        traits.age = patch.age;
        voice = { ...voice, age: voiceAgeFromYears(patch.age) };
      }
      return { ...current, traits, voice };
    });
  };

  const patchVoice = (patch: Partial<VoiceProfile>) => {
    setDraft((current) => ({ ...current, voice: { ...current.voice, ...patch } }));
  };

  const handleDescribe = () => {
    const text = describe.trim();
    if (!text) {
      setDescribeMsg('Describe your character in a few words first.');
      setUnderstood([]);
      return;
    }
    const result = describeCharacter(text, draft);
    setDraft((current) => ({
      ...current,
      name: result.name || current.name,
      traits: result.traits,
      voice: result.voice,
    }));
    setUnderstood(result.understood);
    setDescribeMsg(result.understood.length ? '' : describeSummary(result));
    clearPhoto();
    stopPreview();
  };

  const handleRandomize = () => {
    const fresh = randomCharacterDraft('draft', draft.name.trim() || pickName());
    fresh.name = draft.name.trim() || fresh.name;
    setDraft(fresh);
    setUnderstood([]);
    setDescribeMsg('');
    setVoiceError(null);
    clearPhoto();
    stopPreview();
  };

  const handlePhotoChange = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    await processPhoto(file);
  };

  const processPhoto = async (file: File) => {
    setPhotoError(null);
    setPhotoMsg(null);
    if (photoUrlRef.current) {
      URL.revokeObjectURL(photoUrlRef.current);
      photoUrlRef.current = null;
    }
    setPhotoPreview(null);
    const req = ++photoReq.current;
    setPhotoBusy(true);
    try {
      const match = await analyzePhoto(file);
      if (req !== photoReq.current) return;
      const matched: string[] = [];
      if (match.skinTone) matched.push('skin');
      if (match.hairColor) matched.push('hair');
      if (match.outfitColor) matched.push('clothes');
      if (!matched.length) {
        setPhotoMsg('I could not find clear colors in that photo. Try a brighter photo of one person, or pick colors below.');
        return;
      }
      const url = URL.createObjectURL(file);
      photoUrlRef.current = url;
      setPhotoPreview(url);
      setDraft((current) => {
        const base =
          current.traits.species === 'human'
            ? current.traits
            : {
                ...defaultTraitsForSpecies('human'),
                outfit: current.traits.outfit,
                outfitAccent: current.traits.outfitAccent,
                headwear: current.traits.headwear,
                age: current.traits.age,
                height: current.traits.height,
                build: current.traits.build,
              };
        return {
          ...current,
          traits: {
            ...base,
            ...(match.skinTone ? { skinTone: match.skinTone } : {}),
            ...(match.hairColor ? { hairColor: match.hairColor } : {}),
            ...(match.outfitColor ? { outfitColor: match.outfitColor } : {}),
          },
        };
      });
      setPhotoMsg(`Matched the colors from your photo: ${matched.join(', ')}. Change anything you like.`);
      stopPreview();
    } catch (err) {
      if (req !== photoReq.current) return;
      setPhotoError(err instanceof Error ? err.message : 'I could not read that photo. Try a clear JPG, PNG or WebP photo of one person.');
    } finally {
      if (req === photoReq.current) setPhotoBusy(false);
    }
  };

  const handlePreviewVoice = async () => {
    if (previewing) {
      stopPreview();
      return;
    }
    const req = ++previewReq.current;
    setVoiceError(null);
    setPreviewing(true);
    try {
      const blob = await api.previewVoice(draft.voice, draft.name.trim() || 'your new character');
      if (req !== previewReq.current) return;
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      audioRef.current = audio;
      audio.onended = () => {
        URL.revokeObjectURL(url);
        if (req === previewReq.current) {
          audioRef.current = null;
          setPreviewing(false);
        }
      };
      audio.onerror = () => {
        URL.revokeObjectURL(url);
        if (req === previewReq.current) {
          audioRef.current = null;
          setPreviewing(false);
          setVoiceError('I could not play the voice preview. Please try again.');
        }
      };
      await audio.play();
    } catch (err) {
      if (req !== previewReq.current) return;
      setPreviewing(false);
      setVoiceError(err instanceof Error ? err.message : 'I could not make a voice preview right now. Please try again.');
    }
  };

  const handleSave = async () => {
    const name = draft.name.replace(/\s+/g, ' ').trim();
    if (!name) {
      setError('Give your character a name first.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const payload = { name, traits: draft.traits, voice: draft.voice };
      const saved = character
        ? (await api.updateCharacter(character.id, payload)).character
        : (await api.createCharacter(payload)).character;
      stopPreview();
      onSaved(saved);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'I could not save this character. Please try again.');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!character) return;
    if (!window.confirm(`Delete ${character.name}? This cannot be undone.`)) return;
    setDeleting(true);
    setError(null);
    try {
      await api.deleteCharacter(character.id);
      stopPreview();
      onDeleted?.(character.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'I could not delete this character. Please try again.');
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 overflow-y-auto bg-ink/60 p-3 backdrop-blur-sm sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-label={character ? `Edit ${character.name}` : 'Create a character'}
    >
      <div className="mx-auto w-full max-w-5xl animate-pop-in overflow-hidden rounded-[28px] border-2 border-ink/15 bg-cream shadow-card">
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b-2 border-ink/5 bg-paper px-5 py-4 sm:px-7">
          <div>
            <h2 className="font-display text-2xl font-semibold text-ink sm:text-3xl">
              {character ? `Edit ${character.name}` : 'Create a character'}
            </h2>
            <p className="mt-0.5 text-sm font-semibold text-ink/55">
              Mix and match. Every character can look and sound however you like.
            </p>
          </div>
          <button type="button" onClick={onClose} className="btn btn-ghost btn-sm -mr-1 !px-2" aria-label="Close character builder">
            <X size={22} />
          </button>
        </div>

        {/* Body */}
        <div className="grid gap-6 p-5 sm:p-7 lg:grid-cols-[290px,minmax(0,1fr)]">
          {/* Preview column */}
          <div className="space-y-4">
            <div className="space-y-4 rounded-3xl border-2 border-ink/10 bg-gradient-to-b from-lilac via-violet-soft to-bubble p-4 lg:sticky lg:top-4">
              <div className="rounded-2xl bg-white/60 p-1 ring-2 ring-white/80">
                <CharacterCanvas
                  character={draft}
                  size={420}
                  animate
                  gesture="wave"
                  className="mx-auto h-auto w-full max-w-[240px]"
                />
              </div>

              <div>
                <label className="label" htmlFor="character-name">
                  Character name
                </label>
                <input
                  id="character-name"
                  className="input"
                  value={draft.name}
                  maxLength={40}
                  placeholder="e.g. Maya"
                  onChange={(event) => setDraft((current) => ({ ...current, name: event.target.value }))}
                />
              </div>

              <div
                className={`rounded-2xl border-2 bg-white/85 p-3 transition ${photoDrag ? 'border-violet bg-violet-soft/40' : 'border-ink/10'}`}
                onDragOver={(event) => {
                  if (event.dataTransfer?.types?.includes('Files')) {
                    event.preventDefault();
                    setPhotoDrag(true);
                  }
                }}
                onDragLeave={() => setPhotoDrag(false)}
                onDrop={(event) => {
                  event.preventDefault();
                  setPhotoDrag(false);
                  const file = event.dataTransfer?.files?.[0];
                  if (file) void processPhoto(file);
                }}
              >
                <span className="label flex items-center gap-1.5">
                  <ImagePlus size={15} className="text-violet" /> Start from a photo
                </span>
                {photoPreview ? (
                  <div className="flex items-center gap-2.5">
                    <img
                      src={photoPreview}
                      alt="Your uploaded photo"
                      className="h-14 w-14 shrink-0 rounded-xl border-2 border-ink/10 object-cover"
                    />
                    <div className="min-w-0 flex-1">
                      <p className="text-xs font-bold text-ink/70">Photo colors applied</p>
                      <button
                        type="button"
                        onClick={() => photoInputRef.current?.click()}
                        disabled={photoBusy}
                        className="text-xs font-extrabold text-violet underline decoration-2 underline-offset-2 disabled:opacity-50"
                      >
                        {photoBusy ? 'Reading photo...' : 'Choose another'}
                      </button>
                    </div>
                    <button
                      type="button"
                      onClick={clearPhoto}
                      aria-label="Remove photo"
                      title="Remove photo"
                      className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border-2 border-ink/10 bg-white text-ink/50 transition hover:border-coral hover:text-coral"
                    >
                      <X size={15} />
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => photoInputRef.current?.click()}
                    disabled={photoBusy}
                    className="btn btn-outline btn-sm w-full"
                  >
                    {photoBusy ? <Loader2 size={15} className="animate-spin" /> : <ImagePlus size={15} />}
                    {photoBusy ? 'Reading photo...' : 'Upload a photo'}
                  </button>
                )}
                <input
                  ref={photoInputRef}
                  type="file"
                  accept="image/*"
                  className="hidden"
                  aria-label="Upload a photo"
                  onChange={(event) => void handlePhotoChange(event)}
                />
                {photoMsg && <p className="mt-2 text-xs font-bold leading-snug text-ink/60">{photoMsg}</p>}
                {photoError && (
                  <p className="mt-2 text-xs font-bold leading-snug text-[#A3331B]" role="alert">
                    {photoError}
                  </p>
                )}
                <p className="mt-2 text-[11px] font-semibold leading-snug text-ink/45">
                  Click Upload a photo or drag a photo onto this box. Use a JPG, PNG or WebP photo. We match the main colors from your photo
                  and fill in the builder. Your photo stays on this device and is not saved.
                </p>
              </div>

              <div className="rounded-2xl border-2 border-ink/10 bg-white/85 p-3">
                <label className="label" htmlFor="character-describe">
                  <span className="inline-flex items-center gap-1.5">
                    <Wand2 size={15} className="text-violet" /> Describe it
                  </span>
                </label>
                <textarea
                  id="character-describe"
                  className="input min-h-[64px] resize-none py-2.5 text-sm"
                  rows={2}
                  maxLength={260}
                  placeholder="A tall grandma with silver hair, glasses and an orange hoodie"
                  value={describe}
                  onChange={(event) => setDescribe(event.target.value)}
                />
                <button type="button" onClick={handleDescribe} className="btn btn-outline btn-sm mt-2 w-full">
                  Apply description
                </button>
                {understood.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {understood.slice(0, 8).map((item, index) => (
                      <span key={`${item}-${index}`} className="rounded-full bg-violet-soft px-2.5 py-1 text-[11px] font-extrabold text-violet-dark">
                        {item}
                      </span>
                    ))}
                  </div>
                )}
                {describeMsg && <p className="mt-2 text-xs font-bold leading-snug text-ink/60">{describeMsg}</p>}
                <p className="mt-2 text-[11px] font-semibold leading-snug text-ink/45">
                  Try hair, clothes, age, colour, species or mood. This helper works without AI.
                </p>
              </div>

              <button type="button" onClick={handleRandomize} className="btn btn-sunny btn-sm w-full">
                <Shuffle size={15} /> Surprise me
              </button>
            </div>
          </div>

          {/* Options column */}
          <div className="space-y-6">
            <Fieldset title="Who is it?" hint="Pick a person, an animal or a fantasy friend.">
              <div className="grid grid-cols-3 gap-2 sm:grid-cols-4">
                {SPECIES_OPTIONS.map((species) => {
                  const active = draft.traits.species === species.id;
                  return (
                    <button
                      key={species.id}
                      type="button"
                      aria-pressed={active}
                      onClick={() => patchTraits({ species: species.id })}
                      className={`rounded-2xl border-2 px-2 py-2.5 text-center transition ${
                        active
                          ? 'border-violet bg-violet-soft shadow-pop-sm'
                          : 'border-ink/10 bg-white hover:border-violet/50 hover:bg-violet-soft/40'
                      }`}
                    >
                      <span className="block text-2xl leading-none" aria-hidden>
                        {species.emoji}
                      </span>
                      <span className={`mt-1 block text-xs font-extrabold ${active ? 'text-violet-dark' : 'text-ink/70'}`}>{species.label}</span>
                    </button>
                  );
                })}
              </div>
            </Fieldset>

            <Fieldset title="Look & colours">
              {kind === 'human' && (
                <>
                  <div>
                    <label className="label" htmlFor="character-heritage">
                      Heritage
                    </label>
                    <select
                      id="character-heritage"
                      className="input py-2.5"
                      value={draft.traits.heritage}
                      onChange={(event) => patchTraits({ heritage: event.target.value as HeritageId })}
                    >
                      {HERITAGE_OPTIONS.map((option) => (
                        <option key={option.id} value={option.id}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                    <p className="mt-1.5 text-xs font-semibold text-ink/45">
                      Heritage is self-described. It does not limit hair, clothes or personality.
                    </p>
                  </div>
                  <Swatches
                    label={info.colorLabel}
                    colors={SKIN_TONES}
                    value={draft.traits.skinTone}
                    onPick={(hex) => patchTraits({ skinTone: hex })}
                  />
                </>
              )}

              {kind !== 'human' && (
                <Swatches
                  label={info.colorLabel}
                  colors={CREATURE_COLORS}
                  value={draft.traits.skinTone}
                  onPick={(hex) => patchTraits({ skinTone: hex })}
                />
              )}

              {draft.traits.species !== 'robot' && (
                <Swatches
                  label={hairColorLabel}
                  colors={HAIR_COLORS}
                  value={draft.traits.hairColor}
                  onPick={(hex) => patchTraits({ hairColor: hex })}
                />
              )}

              {kind === 'human' && draft.traits.hairStyle !== 'bald' && (
                <>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div>
                      <label className="label" htmlFor="character-hairstyle">
                        Hair style
                      </label>
                      <select
                        id="character-hairstyle"
                        className="input py-2.5"
                        value={draft.traits.hairStyle}
                        onChange={(event) => patchTraits({ hairStyle: event.target.value as HairStyleId })}
                      >
                        {HAIR_STYLES.map((option) => (
                          <option key={option.id} value={option.id}>
                            {option.label}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <span className="label">Hair texture</span>
                      <div className="flex flex-wrap gap-1.5">
                        {HAIR_TEXTURES.map((texture) => (
                          <button
                            key={texture.id}
                            type="button"
                            aria-pressed={draft.traits.hairTexture === texture.id}
                            onClick={() => patchTraits({ hairTexture: texture.id as HairTextureId })}
                            className={`chip !px-2.5 !py-1.5 !text-xs ${draft.traits.hairTexture === texture.id ? 'chip-active' : ''}`}
                          >
                            {texture.label}
                          </button>
                        ))}
                      </div>
                    </div>
                  </div>
                </>
              )}
              {kind === 'human' && draft.traits.hairStyle === 'bald' && (
                <div>
                  <span className="label">Hair style</span>
                  <Chips
                    ariaLabel="Hair style"
                    options={HAIR_STYLES}
                    value={draft.traits.hairStyle}
                    onChange={(value) => patchTraits({ hairStyle: value })}
                  />
                </div>
              )}
            </Fieldset>

            <Fieldset title="Body & age">
              <Chips
                ariaLabel="Body type"
                options={BODY_TYPES}
                value={draft.traits.bodyType}
                onChange={(value) => patchTraits({ bodyType: value })}
              />
              <div className="grid gap-4 sm:grid-cols-3">
                <div>
                  <label className="label flex items-center justify-between" htmlFor="character-height">
                    <span>Height</span>
                    <span className="text-xs font-bold text-ink/45">{draft.traits.height < 35 ? 'Short' : draft.traits.height > 68 ? 'Tall' : 'Medium'}</span>
                  </label>
                  <input
                    id="character-height"
                    className="ld-range"
                    type="range"
                    min={0}
                    max={100}
                    value={draft.traits.height}
                    onChange={(event) => patchTraits({ height: Number(event.target.value) })}
                  />
                </div>
                <div>
                  <label className="label flex items-center justify-between" htmlFor="character-build">
                    <span>Build</span>
                    <span className="text-xs font-bold text-ink/45">{draft.traits.build < 35 ? 'Slim' : draft.traits.build > 68 ? 'Full' : 'Average'}</span>
                  </label>
                  <input
                    id="character-build"
                    className="ld-range"
                    type="range"
                    min={0}
                    max={100}
                    value={draft.traits.build}
                    onChange={(event) => patchTraits({ build: Number(event.target.value) })}
                  />
                </div>
                <div>
                  <label className="label flex items-center justify-between" htmlFor="character-age">
                    <span>Age</span>
                    <span className="text-xs font-bold text-ink/45">
                      {draft.traits.age} · {ageLabelFromYears(draft.traits.age)}
                    </span>
                  </label>
                  <input
                    id="character-age"
                    className="ld-range"
                    type="range"
                    min={8}
                    max={80}
                    value={draft.traits.age}
                    onChange={(event) => patchTraits({ age: Number(event.target.value) })}
                  />
                </div>
              </div>
            </Fieldset>

            <Fieldset title="Clothes & accessories">
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="label" htmlFor="character-outfit">
                    Outfit
                  </label>
                  <select
                    id="character-outfit"
                    className="input py-2.5"
                    value={draft.traits.outfit}
                    onChange={(event) => patchTraits({ outfit: event.target.value as OutfitId })}
                  >
                    {OUTFIT_GROUPS.map((group) => (
                      <optgroup key={group} label={group}>
                        {OUTFITS.filter((outfit) => outfit.group === group).map((outfit) => (
                          <option key={outfit.id} value={outfit.id}>
                            {outfit.label}
                          </option>
                        ))}
                      </optgroup>
                    ))}
                  </select>
                </div>
                <div>
                  <span className="label">Headwear & extras</span>
                  <Chips
                    ariaLabel="Headwear and extras"
                    options={HEADWEAR}
                    value={draft.traits.headwear}
                    onChange={(value: HeadwearId) => patchTraits({ headwear: value })}
                  />
                </div>
              </div>
              <Swatches
                label="Main outfit color"
                colors={OUTFIT_COLORS}
                value={draft.traits.outfitColor}
                onPick={(hex) => patchTraits({ outfitColor: hex })}
              />
              <Swatches
                label="Second outfit color"
                colors={OUTFIT_COLORS}
                value={draft.traits.outfitAccent}
                onPick={(hex) => patchTraits({ outfitAccent: hex })}
              />
            </Fieldset>

            <Fieldset title="Voice" hint="Hear a sample, then adjust until it feels right for your character.">
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <span className="label">Voice age</span>
                  <Chips
                    ariaLabel="Voice age"
                    options={VOICE_AGES}
                    value={draft.voice.age}
                    onChange={(value: VoiceAge) => patchVoice({ age: value })}
                  />
                </div>
                <div>
                  <span className="label">Voice sound</span>
                  <Chips
                    ariaLabel="Voice gender"
                    options={VOICE_GENDERS}
                    value={draft.voice.gender}
                    onChange={(value: VoiceGender) => patchVoice({ gender: value })}
                  />
                </div>
                <div>
                  <span className="label">Accent</span>
                  <Chips
                    ariaLabel="Voice accent"
                    options={VOICE_ACCENTS}
                    value={draft.voice.accent}
                    onChange={(value: VoiceAccent) => patchVoice({ accent: value })}
                  />
                </div>
                <div>
                  <span className="label">Tone</span>
                  <Chips
                    ariaLabel="Voice tone"
                    options={VOICE_TONES}
                    value={draft.voice.tone}
                    onChange={(value: VoiceTone) => patchVoice({ tone: value })}
                  />
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-3 rounded-2xl border-2 border-ink/10 bg-white p-3">
                <button
                  type="button"
                  onClick={handlePreviewVoice}
                  className={`btn btn-sm ${previewing ? 'btn-coral' : 'btn-outline'}`}
                >
                  {previewing ? <Square size={14} fill="currentColor" /> : <Mic size={15} />}
                  {previewing ? 'Stop sample' : 'Hear this voice'}
                </button>
                <span className="text-xs font-bold text-ink/55">{voiceLabel(draft.voice)}</span>
                {voiceError && <p className="w-full text-xs font-bold text-[#A3331B]">{voiceError}</p>}
              </div>
            </Fieldset>
          </div>
        </div>

        {/* Footer */}
        <div className="border-t-2 border-ink/5 bg-paper px-5 py-4 sm:px-7">
          {error && (
            <div className="alert-error mb-3" role="alert">
              {error}
            </div>
          )}
          <div className="flex flex-wrap items-center justify-between gap-3">
            {character ? (
              <button type="button" onClick={handleDelete} disabled={deleting || saving} className="btn btn-ghost btn-sm !text-[#A3331B] hover:!bg-[#FFF0EB]">
                {deleting ? <Loader2 size={15} className="animate-spin" /> : <Trash2 size={15} />}
                {deleting ? 'Deleting...' : 'Delete character'}
              </button>
            ) : (
              <span className="text-xs font-bold text-ink/45">You can edit your characters any time.</span>
            )}
            <div className="ml-auto flex items-center gap-2">
              <button type="button" onClick={onClose} className="btn btn-outline">
                Cancel
              </button>
              <button type="button" onClick={handleSave} disabled={saving || deleting} className="btn btn-primary">
                {saving && <Loader2 size={16} className="animate-spin" />}
                {saving ? 'Saving...' : character ? 'Save changes' : 'Save character'}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
