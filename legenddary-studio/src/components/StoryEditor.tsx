import { Plus, Trash2, X } from 'lucide-react';
import type { Character, Emotion, Gesture, StoryLine, StoryScript, VideoDuration } from '../../shared/types.js';
import { wordBudget } from '../../shared/characterOptions.js';
import { countScriptWords, makeId } from '../../shared/story.js';

const EMOTION_OPTIONS: { id: Emotion; label: string }[] = [
  { id: 'neutral', label: '😐 Neutral' },
  { id: 'happy', label: '😊 Happy' },
  { id: 'excited', label: '🤩 Excited' },
  { id: 'surprised', label: '😲 Surprised' },
  { id: 'sad', label: '😢 Sad' },
  { id: 'angry', label: '😠 Angry' },
  { id: 'thinking', label: '🤔 Thinking' },
  { id: 'scared', label: '😨 Scared' },
  { id: 'silly', label: '🤪 Silly' },
];

const GESTURE_OPTIONS: { id: Gesture; label: string }[] = [
  { id: 'none', label: 'No gesture' },
  { id: 'wave', label: '👋 Wave' },
  { id: 'point', label: '👉 Point' },
  { id: 'cheer', label: '🙌 Cheer' },
  { id: 'shrug', label: '🤷 Shrug' },
  { id: 'dance', label: '💃 Dance' },
  { id: 'hip', label: 'Hand on hip' },
  { id: 'think', label: '🤔 Think' },
  { id: 'nod', label: 'Nod' },
];

interface StoryEditorProps {
  script: StoryScript;
  onChange: (script: StoryScript) => void;
  characters: Character[];
  duration: VideoDuration;
}

export function StoryEditor({ script, onChange, characters, duration }: StoryEditorProps) {
  const budget = wordBudget(duration);
  const words = countScriptWords(script);
  const over = words > budget;

  const updateLine = (sceneIndex: number, lineIndex: number, patch: Partial<StoryLine>) => {
    onChange({
      ...script,
      scenes: script.scenes.map((scene, s) =>
        s === sceneIndex
          ? { ...scene, lines: scene.lines.map((line, l) => (l === lineIndex ? { ...line, ...patch } : line)) }
          : scene,
      ),
    });
  };

  const removeLine = (sceneIndex: number, lineIndex: number) => {
    onChange({
      ...script,
      scenes: script.scenes.map((scene, s) =>
        s === sceneIndex ? { ...scene, lines: scene.lines.filter((_, l) => l !== lineIndex) } : scene,
      ),
    });
  };

  const addLine = (sceneIndex: number) => {
    const totalLines = script.scenes.reduce((sum, scene) => sum + scene.lines.length, 0);
    const speakerId = characters[totalLines % characters.length]?.id ?? characters[0]?.id ?? '';
    const line: StoryLine = {
      id: makeId('line'),
      speakerId,
      text: '',
      emotion: 'happy',
      gesture: 'none',
    };
    onChange({
      ...script,
      scenes: script.scenes.map((scene, s) => (s === sceneIndex ? { ...scene, lines: [...scene.lines, line] } : scene)),
    });
  };

  const updateSceneSummary = (sceneIndex: number, summary: string) => {
    onChange({
      ...script,
      scenes: script.scenes.map((scene, s) => (s === sceneIndex ? { ...scene, summary } : scene)),
    });
  };

  const removeScene = (sceneIndex: number) => {
    if (script.scenes.length <= 1) return;
    onChange({ ...script, scenes: script.scenes.filter((_, s) => s !== sceneIndex) });
  };

  const addScene = () => {
    const speakerId = characters[0]?.id ?? '';
    onChange({
      ...script,
      scenes: [
        ...script.scenes,
        {
          id: makeId('scene'),
          summary: `Scene ${script.scenes.length + 1}`,
          lines: [{ id: makeId('line'), speakerId, text: '', emotion: 'happy', gesture: 'none' }],
        },
      ],
    });
  };

  return (
    <div className="mt-5 space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0 flex-1">
          <label className="label" htmlFor="story-title">
            Video title
          </label>
          <input
            id="story-title"
            className="input font-display font-semibold"
            value={script.title}
            maxLength={80}
            placeholder="My Cartoon Story"
            onChange={(event) => onChange({ ...script, title: event.target.value })}
          />
        </div>
        <div className="w-full shrink-0 rounded-2xl border-2 border-ink/10 bg-white px-4 py-2.5 sm:w-52">
          <div className="flex items-center justify-between text-xs font-extrabold">
            <span className="text-ink/55">Spoken words</span>
            <span className={over ? 'text-[#A3331B]' : 'text-ink'}>
              {words} / {budget}
            </span>
          </div>
          <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-ink/10">
            <div
              className={`h-full rounded-full transition-all ${over ? 'bg-coral' : 'bg-mint'}`}
              style={{ width: `${Math.min(100, Math.round((words / budget) * 100))}%` }}
            />
          </div>
          <p className="mt-1 text-[10px] font-bold text-ink/45">Fits a {duration}-second video</p>
        </div>
      </div>

      {over && (
        <div className="alert-warn">
          This story has {words} words. A {duration}-second video fits about {budget}. Extra words are trimmed when you make the video. Pick a
          longer length or shorten some lines to keep every word.
        </div>
      )}

      <div className="space-y-4">
        {script.scenes.map((scene, sceneIndex) => (
          <div key={scene.id} className="rounded-2xl border-2 border-ink/10 bg-white p-3 sm:p-4">
            <div className="flex items-center gap-2">
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-violet-soft font-display text-sm font-bold text-violet-dark">
                {sceneIndex + 1}
              </span>
              <input
                className="input !min-w-0 !py-2 !text-sm !font-bold"
                value={scene.summary ?? ''}
                placeholder={`Scene ${sceneIndex + 1} name`}
                maxLength={100}
                aria-label={`Scene ${sceneIndex + 1} name`}
                onChange={(event) => updateSceneSummary(sceneIndex, event.target.value)}
              />
              <button
                type="button"
                onClick={() => removeScene(sceneIndex)}
                disabled={script.scenes.length <= 1}
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border-2 border-ink/10 bg-white text-ink/50 transition hover:border-coral hover:text-coral disabled:cursor-not-allowed disabled:opacity-30"
                aria-label={`Delete scene ${sceneIndex + 1}`}
                title={script.scenes.length <= 1 ? 'A story needs at least one scene.' : 'Delete this scene'}
              >
                <Trash2 size={16} />
              </button>
            </div>

            <div className="mt-3 space-y-2.5">
              {scene.lines.length === 0 && (
                <p className="rounded-xl bg-cream px-3 py-2 text-sm font-semibold text-ink/50">
                  This scene has no lines yet. Add one below, or delete the scene.
                </p>
              )}
              {scene.lines.map((line, lineIndex) => {
                const speakerValue = characters.some((c) => c.id === line.speakerId) ? line.speakerId : characters[0]?.id ?? '';
                return (
                  <div key={line.id} className="rounded-xl border-2 border-ink/[0.07] bg-cream/60 p-2.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <select
                        aria-label={`Line ${lineIndex + 1} speaker`}
                        className="input !w-auto max-w-[46%] !px-2.5 !py-1.5 !text-sm !font-bold"
                        value={speakerValue}
                        onChange={(event) => updateLine(sceneIndex, lineIndex, { speakerId: event.target.value })}
                      >
                        {characters.map((character) => (
                          <option key={character.id} value={character.id}>
                            {character.name}
                          </option>
                        ))}
                      </select>
                      <select
                        aria-label={`Line ${lineIndex + 1} emotion`}
                        className="input !w-auto !px-2.5 !py-1.5 !text-sm"
                        value={line.emotion}
                        onChange={(event) => updateLine(sceneIndex, lineIndex, { emotion: event.target.value as Emotion })}
                      >
                        {EMOTION_OPTIONS.map((option) => (
                          <option key={option.id} value={option.id}>
                            {option.label}
                          </option>
                        ))}
                      </select>
                      <select
                        aria-label={`Line ${lineIndex + 1} gesture`}
                        className="input !w-auto !px-2.5 !py-1.5 !text-sm"
                        value={line.gesture}
                        onChange={(event) => updateLine(sceneIndex, lineIndex, { gesture: event.target.value as Gesture })}
                      >
                        {GESTURE_OPTIONS.map((option) => (
                          <option key={option.id} value={option.id}>
                            {option.label}
                          </option>
                        ))}
                      </select>
                      <button
                        type="button"
                        onClick={() => removeLine(sceneIndex, lineIndex)}
                        className="ml-auto flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border-2 border-ink/10 bg-white text-ink/45 transition hover:border-coral hover:text-coral"
                        aria-label={`Delete line ${lineIndex + 1}`}
                        title="Delete this line"
                      >
                        <X size={15} />
                      </button>
                    </div>
                    <textarea
                      rows={2}
                      className="input mt-2 min-h-[52px] resize-y !py-2 text-[15px]"
                      value={line.text}
                      maxLength={320}
                      placeholder="What does this character say?"
                      aria-label={`Line ${lineIndex + 1} text`}
                      onChange={(event) => updateLine(sceneIndex, lineIndex, { text: event.target.value })}
                    />
                  </div>
                );
              })}
              <button type="button" onClick={() => addLine(sceneIndex)} className="btn btn-outline btn-sm">
                <Plus size={15} /> Add line
              </button>
            </div>
          </div>
        ))}
      </div>

      <button type="button" onClick={addScene} className="btn btn-outline w-full border-dashed">
        <Plus size={17} /> Add a scene
      </button>
      <p className="text-xs font-semibold text-ink/45">
        Lines with empty text are skipped. You can change who speaks, how they feel and what they do with each line.
      </p>
    </div>
  );
}
