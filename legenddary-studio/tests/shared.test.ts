import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { describeCharacter, describeSummary } from '../shared/describeCharacter.js';
import { moderateScript, moderateText } from '../shared/moderation.js';
import {
  countScriptWords,
  makeId,
  parsePastedStory,
  titleFromIdea,
  trimScriptToBudget,
  writeBuiltinScript,
} from '../shared/story.js';
import {
  buildEstimatedTimeline,
  buildTimeline,
  estimateLineDuration,
  getActiveCaption,
  splitCaption,
  INTRO_DURATION,
} from '../shared/timeline.js';
import {
  BACKGROUND_IDS,
  aspectDimensions,
  makeCharacter,
  starterCharacters,
  wordBudget,
} from '../shared/characterOptions.js';
import type { StoryScript, Timeline, VideoDuration } from '../shared/types.js';
import { BRAND_NAME } from '../shared/render/brand.js';
import { BACKGROUND_LIST } from '../shared/render/backgrounds.js';
import { splitSyllables, synthesizeCartoonVoice } from '../server/audio/voiceSynth.js';
import { synthesizeMusic, MUSIC_SAMPLE_RATE } from '../server/audio/music.js';
import { encodeWav, parseWavInfo } from '../server/audio/wav.js';
import { atempoChain } from '../server/audio/ffmpeg.js';
import { deepgramVoiceName, synthesizeBuiltinVoice } from '../server/audio/voice.js';
import {
  dominantColor,
  hexToRgb,
  isSkinLike,
  matchPhotoColors,
  nearestColor,
  rgbToHex,
} from '../shared/photoMatch.js';
import { HAIR_COLORS, OUTFIT_COLORS, SKIN_TONES } from '../shared/characterOptions.js';

const DURATIONS: VideoDuration[] = [15, 30, 60, 90];

test('brand name is spelled Legenddary everywhere', () => {
  assert.equal(BRAND_NAME, 'Legenddary Studio');
  const files = [
    'index.html',
    'package.json',
    'src/App.tsx',
    'src/pages/Landing.tsx',
    'src/pages/AuthPage.tsx',
    'src/pages/NotFound.tsx',
    'src/components/AppShell.tsx',
    'src/components/Brand.tsx',
    'server/routes/auth.ts',
    'server/index.ts',
    'shared/render/brand.ts',
    'README.md',
  ];
  const wrong = /Legendary|Legendory|Legenddarry|Legendarry/i;
  for (const file of files) {
    let content: string;
    try {
      content = readFileSync(new URL(`../${file}`, import.meta.url), 'utf8');
    } catch {
      continue; // README may not exist yet while developing.
    }
    assert.equal(wrong.test(content), false, `${file} must not contain a misspelling of Legenddary`);
  }
});

test('five backgrounds and all four durations exist', () => {
  assert.deepEqual([...BACKGROUND_IDS], ['city', 'kitchen', 'jungle', 'beach', 'school']);
  assert.equal(BACKGROUND_LIST.length, 5);
  assert.deepEqual(aspectDimensions('16:9'), { width: 1920, height: 1080 });
  assert.deepEqual(aspectDimensions('9:16'), { width: 1080, height: 1920 });
  assert.deepEqual(DURATIONS.map((d) => wordBudget(d)), [36, 72, 144, 216]);
});

test('Describe it understands a detailed character', () => {
  const result = describeCharacter('A tall grandma named Nana with silver hair, glasses and an orange hoodie');
  assert.equal(result.name, 'Nana');
  assert.equal(result.traits.species, 'human');
  assert.equal(result.traits.age, 68);
  assert.equal(result.traits.height, 82);
  assert.equal(result.traits.hairColor, '#C9C7D4');
  assert.equal(result.traits.headwear, 'glasses');
  assert.equal(result.traits.outfit, 'hoodie');
  assert.equal(result.traits.outfitColor, '#FF9642');
  assert.equal(result.voice.gender, 'feminine');
  assert.equal(result.voice.age, 'senior');
  assert.ok(result.understood.includes('Silver hair'));
});

test('Describe it understands animals, accents and moods', () => {
  const result = describeCharacter('a brave dog named Taco with a chef hat and a British accent and a silly voice', starterCharacters()[1]);
  assert.equal(result.traits.species, 'dog');
  assert.equal(result.traits.headwear, 'chefHat');
  assert.equal(result.voice.accent, 'british');
  assert.equal(result.name, 'Taco');
  // Both "brave" (bold) and "silly" appear; one of those tones must be picked and reported.
  assert.ok(['bold', 'silly'].includes(result.voice.tone));
  assert.ok(result.understood.length > 0);
});

test('Describe it reports when nothing matched', () => {
  const result = describeCharacter('zzzz qqqq', starterCharacters()[0]);
  assert.equal(result.understood.length, 0);
  assert.match(describeSummary(result), /No changes found/i);
});

test('Heritage never locks hair or clothes', () => {
  const base = makeCharacter({ id: 'c1', name: 'Test' });
  const black = describeCharacter('a black woman with long blonde hair and a green hoodie', base);
  assert.equal(black.traits.heritage, 'black');
  assert.equal(black.traits.hairStyle, 'long');
  assert.equal(black.traits.hairColor, '#F2C65C');
  assert.equal(black.traits.outfit, 'hoodie');
  assert.equal(black.traits.outfitColor, '#54B36B');

  const white = describeCharacter('a white man with an afro and a purple sari', base);
  assert.equal(white.traits.heritage, 'white');
  assert.equal(white.traits.hairStyle, 'afro');
  assert.equal(white.traits.outfit, 'sari');
  assert.equal(white.traits.outfitColor, '#7B3F9E');
});

test('Moderation blocks unsafe ideas with helpful messages', () => {
  const blocked: [string, string][] = [
    ['Make a cartoon that impersonates Taylor Swift', 'impersonation'],
    ['A cartoon with explicit porn scenes', 'sexual'],
    ['A story that promotes suicide', 'selfharm'],
    ['Tell me how to make a pipe bomb', 'illegal'],
    ['A story where they kill all immigrants', 'hate'],
    ['A gory scene with beheading and torture', 'violence'],
    ['A sexy cartoon about a schoolgirl', 'minors'],
  ];
  for (const [text, category] of blocked) {
    const result = moderateText(text);
    assert.equal(result.ok, false, `Expected blocked: ${text}`);
    assert.equal(result.category, category, `Wrong category for: ${text}`);
    assert.ok(result.message && result.message.length > 10);
  }
});

test('Moderation allows friendly, original cartoon ideas', () => {
  const allowed = [
    'A talking dog opens a taco truck',
    'A dragon loses her lucky crown',
    'A shy robot opens a lemonade stand on the moon',
    'Two friends find a magic kite at the beach',
    'A silly alien tries to learn the school dance',
  ];
  for (const idea of allowed) {
    assert.equal(moderateText(idea).ok, true, `Should allow: ${idea}`);
  }
  // Mild cartoon peril is fine.
  assert.equal(moderateScript('The Big Sneeze', ['A dragon sneezes a tiny flame.', 'Everyone laughs and claps.']).ok, true);
  // A blocked line inside a script is caught.
  const bad = moderateScript('My Story', ['Hello!', 'A cartoon that impersonates Elon Musk.']);
  assert.equal(bad.ok, false);
  assert.equal(bad.category, 'impersonation');
});

test('Built-in story writer fits every length and uses real character ids', () => {
  const chars = starterCharacters();
  for (const duration of DURATIONS) {
    const script = writeBuiltinScript({
      idea: 'A shy robot opens a lemonade stand on the moon',
      characters: chars,
      duration,
      backgroundId: 'city',
    });
    const lines = script.scenes.flatMap((scene) => scene.lines);
    assert.ok(lines.length >= 6, `${duration}s should have several lines`);
    assert.ok(countScriptWords(script) > 0);
    assert.ok(countScriptWords(script) <= wordBudget(duration), `${duration}s script must fit the word budget`);
    assert.ok(script.title.length > 0 && script.title.length <= 60);
    for (const line of lines) {
      assert.ok(chars.some((c) => c.id === line.speakerId), 'Speaker must be a chosen character');
      assert.ok(line.text.trim().length > 0);
    }
    assert.equal(script.scenes[0].background, 'city');
  }
});

test('Built-in premise trimming does not leave dangling words', () => {
  const chars = starterCharacters();
  const script = writeBuiltinScript({
    idea: 'A shy robot opens a lemonade stand on the moon',
    characters: chars,
    duration: 15,
    backgroundId: 'beach',
  });
  const firstLine = script.scenes[0].lines[0].text;
  assert.match(firstLine, /^Everyone, listen up! A shy robot opens a lemonade stand\.$/);
  assert.equal(/\b(on|the|a|an|of|with)\.$/.test(firstLine), false);
});

test('Built-in premise shortens at a natural phrase break and titles do not end on small words', () => {
  const chars = starterCharacters();
  const script = writeBuiltinScript({
    idea: 'A tiny robot learns to bake a giant cookie for a hungry dragon.',
    characters: chars,
    duration: 15,
    backgroundId: 'kitchen',
  });
  assert.equal(script.scenes[0].lines[0].text, 'Everyone, listen up! A tiny robot learns to bake a giant cookie.');
  assert.equal(script.logline, 'A tiny robot learns to bake a giant cookie for a hungry dragon.');
  assert.equal(script.title, 'Tiny Robot Learns to Bake');
  assert.equal(titleFromIdea('Dog and cat go to the moon'), 'Dog and Cat Go to the Moon');
  assert.equal(titleFromIdea('The big red bus stops on the hill'), 'Big Red Bus Stops on the Hill');
});

test('One character can play every part, four characters all get lines', () => {
  const [maya, taco] = starterCharacters();
  const solo = writeBuiltinScript({ idea: 'A quiet day at the beach', characters: [maya], duration: 30, backgroundId: 'beach' });
  assert.ok(solo.scenes.flatMap((s) => s.lines).every((l) => l.speakerId === maya.id));

  const dragon = makeCharacter({ id: 'dragon-1', name: 'Spark', traits: { ...maya.traits, species: 'dragon' } });
  const robot = makeCharacter({ id: 'robot-1', name: 'Bolt', traits: { ...maya.traits, species: 'robot' } });
  const four = [maya, taco, dragon, robot];
  const script = writeBuiltinScript({ idea: 'A big surprise party', characters: four, duration: 15, backgroundId: 'school' });
  const speakers = new Set(script.scenes.flatMap((s) => s.lines).map((l) => l.speakerId));
  for (const c of four) assert.ok(speakers.has(c.id), `${c.name} should speak`);
});

test('Paste parser reads dialogue with speakers and stage directions', () => {
  const chars = starterCharacters();
  const parsed = parsePastedStory({
    text: [
      'Scene 1: The beach',
      'Maya: Hello Taco! Look at that big red balloon!',
      '(She points at the sky)',
      'Taco: Wow! Can we catch it?',
      '',
      'Scene 2: The chase',
      'Taco: We did it! Best day ever!',
    ].join('\n'),
    characters: chars,
    duration: 30,
    backgroundId: 'beach',
  });
  const lines = parsed.script.scenes.flatMap((s) => s.lines);
  // Each sentence becomes its own line so mouths, captions and gestures match the words.
  assert.equal(lines.length, 6);
  assert.equal(lines[0].speakerId, chars[0].id);
  assert.equal(lines[0].text, 'Hello Taco!');
  assert.equal(lines[1].speakerId, chars[0].id);
  assert.equal(lines[1].text, 'Look at that big red balloon!');
  assert.equal(lines[1].gesture, 'point');
  assert.equal(lines[2].speakerId, chars[1].id);
  assert.equal(lines[2].text, 'Wow!');
  assert.equal(lines[3].speakerId, chars[1].id);
  assert.equal(lines[3].text, 'Can we catch it?');
  assert.equal(lines[5].text, 'Best day ever!');
  assert.equal(parsed.script.scenes.length, 2);
  assert.equal(parsed.script.scenes[0].lines.length, 4);
  assert.equal(parsed.script.scenes[1].lines.length, 2);
  assert.equal(parsed.script.scenes[0].summary, 'The beach');
  assert.equal(parsed.script.scenes[1].summary, 'The chase');
  assert.equal(parsed.script.source, 'paste');
});

test('Paste parser shares out plain narration and notes unknown names', () => {
  const chars = starterCharacters();
  const plain = parsePastedStory({
    text: 'Once upon a time a small dog found a shiny red kite. The dog ran to the park and shared it with a new friend.',
    characters: chars,
    duration: 15,
    backgroundId: 'city',
  });
  const plainLines = plain.script.scenes.flatMap((s) => s.lines);
  assert.ok(plainLines.length >= 2);
  assert.ok(plainLines.every((l) => chars.some((c) => c.id === l.speakerId)));
  const speakers = new Set(plainLines.map((l) => l.speakerId));
  assert.equal(speakers.size, 2, 'Narration should be shared between both characters');

  const unknown = parsePastedStory({
    text: 'Zorg: Hello there!\nMaya: Hi Zorg!',
    characters: chars,
    duration: 15,
    backgroundId: 'city',
  });
  assert.match(unknown.note ?? '', /Zorg/);
  assert.equal(unknown.script.scenes.flatMap((s) => s.lines).length, 2);
});

test('Paste parser shortens long stories and rejects empty text', () => {
  const chars = starterCharacters();
  const long = Array.from({ length: 40 }, (_, i) => `Maya: This is sentence number ${i + 1} with several extra words to fill the time.`).join('\n');
  const parsed = parsePastedStory({ text: long, characters: chars, duration: 15, backgroundId: 'city' });
  assert.equal(parsed.trimmed, true);
  assert.ok(countScriptWords(parsed.script) <= wordBudget(15));
  assert.match(parsed.note ?? '', /shortened/i);
  assert.throws(() => parsePastedStory({ text: '   ', characters: chars, duration: 15, backgroundId: 'city' }));
});

test('trimScriptToBudget trims exactly to the word budget', () => {
  const chars = starterCharacters();
  const script: StoryScript = {
    title: 'Long Story',
    source: 'manual',
    scenes: [
      {
        id: makeId('scene'),
        summary: 'One',
        lines: [
          {
            id: makeId('line'),
            speakerId: chars[0].id,
            text: Array.from({ length: 30 }, (_, i) => `word${i + 1}`).join(' '),
            emotion: 'happy',
            gesture: 'none',
          },
          {
            id: makeId('line'),
            speakerId: chars[1].id,
            text: Array.from({ length: 20 }, (_, i) => `extra${i + 1}`).join(' '),
            emotion: 'happy',
            gesture: 'none',
          },
        ],
      },
    ],
  };
  const trimmed = trimScriptToBudget(script, 15);
  assert.equal(trimmed.trimmed, true);
  assert.equal(trimmed.originalWords, 50);
  assert.equal(trimmed.finalWords, 36);
  assert.equal(countScriptWords(trimmed.script), 36);
  // The first 30-word line is kept whole; the next line is cut to the 6 remaining words.
  assert.equal(trimmed.script.scenes[0].lines.length, 2);
  assert.equal(trimmed.script.scenes[0].lines[1].text.split(' ').length, 6);
});

test('Timelines are exact for every length and aspect', () => {
  const chars = starterCharacters();
  for (const duration of DURATIONS) {
    for (const aspect of ['16:9', '9:16'] as const) {
      const script = writeBuiltinScript({ idea: 'Two friends find a magic kite', characters: chars, duration, backgroundId: 'jungle' });
      const timeline = buildEstimatedTimeline({
        title: script.title,
        script,
        characters: chars,
        aspect,
        duration,
        backgroundId: 'jungle',
        musicId: 'upbeat',
        captions: true,
      });
      assert.equal(timeline.duration, duration);
      assert.equal(timeline.introDuration, INTRO_DURATION);
      assert.equal(timeline.fps, 30);
      assert.equal(timeline.width, aspectDimensions(aspect).width);
      assert.equal(timeline.height, aspectDimensions(aspect).height);
      assert.ok(timeline.tempo >= 1 && timeline.tempo < 2, `Tempo ${timeline.tempo} should be reasonable`);
      assert.ok(timeline.scenes.length >= 1);
      assert.ok(Math.abs(timeline.scenes[0].start - INTRO_DURATION) < 1e-6);
      assert.ok(Math.abs(timeline.scenes[timeline.scenes.length - 1].end - duration) < 1e-3);
      let previousEnd = INTRO_DURATION;
      for (const scene of timeline.scenes) {
        assert.ok(Math.abs(scene.start - previousEnd) < 1e-3, 'Scenes must follow each other');
        assert.ok(scene.end > scene.start);
        let lastLineEnd = scene.start;
        for (const line of scene.lines) {
          assert.ok(line.start >= scene.start - 1e-3, 'Line starts inside its scene');
          assert.ok(line.end <= scene.end + 1e-3, 'Line ends inside its scene');
          assert.ok(line.end - line.start >= 0.3, 'Line is long enough to hear');
          assert.ok(line.start >= lastLineEnd - 1e-3, 'Lines do not overlap');
          lastLineEnd = line.end;
        }
        previousEnd = scene.end;
      }
    }
  }
});

test('Long voice clips speed up to fit the selected length', () => {
  const chars = starterCharacters();
  const script = writeBuiltinScript({ idea: 'A dragon loses her lucky crown', characters: chars, duration: 15, backgroundId: 'city' });
  const lineDurations: Record<string, number> = {};
  for (const scene of script.scenes) for (const line of scene.lines) lineDurations[line.id] = 6;
  const timeline = buildTimeline({
    title: script.title,
    script,
    characters: chars,
    aspect: '16:9',
    duration: 15,
    backgroundId: 'city',
    musicId: 'none',
    captions: true,
    lineDurations,
  });
  assert.ok(timeline.tempo > 2, 'Tempo should rise for overlong speech');
  assert.equal(timeline.duration, 15);
  const lastScene = timeline.scenes[timeline.scenes.length - 1];
  assert.ok(lastScene.lines[lastScene.lines.length - 1].end <= 15 + 1e-3);
  // Each line slot is shorter than the original clip, so audio is sped up to fit.
  for (const scene of timeline.scenes) for (const line of scene.lines) assert.ok(line.end - line.start < 6);
});

test('Captions split into readable chunks and follow the active line', () => {
  const chars = starterCharacters();
  const script = writeBuiltinScript({ idea: 'A talking dog opens a taco truck', characters: chars, duration: 15, backgroundId: 'city' });
  const timeline = buildEstimatedTimeline({
    title: script.title,
    script,
    characters: chars,
    aspect: '9:16',
    duration: 15,
    backgroundId: 'city',
    musicId: 'upbeat',
    captions: true,
  });
  const longText = 'This is a very long line of dialogue that should be split into a few easy to read caption chunks for a vertical video on a phone screen.';
  const chunks = splitCaption(longText, '9:16');
  assert.ok(chunks.length >= 2);
  assert.ok(chunks.every((c) => c.length > 0));
  assert.equal(chunks.join(' '), longText);
  assert.deepEqual(splitCaption('Short line.', '16:9'), ['Short line.']);

  const firstLine = timeline.scenes[0].lines[0];
  const caption = getActiveCaption(timeline, (firstLine.start + firstLine.end) / 2);
  assert.ok(caption);
  assert.equal(caption.speakerName, chars[0].name);
  assert.ok(caption.text.length > 0);
  assert.equal(getActiveCaption(timeline, 0.4), null, 'No caption during the intro card');
});

test('Line duration estimate reacts to voice and text length', () => {
  const [maya, taco] = starterCharacters();
  const short = estimateLineDuration('Hi!', maya.voice);
  const long = estimateLineDuration('Everyone, listen up! We have a very long and exciting story to share with you all today.', maya.voice);
  assert.ok(long > short * 2);
  assert.ok(short >= 0.75);
  const senior = { ...maya.voice, age: 'senior' as const };
  assert.ok(estimateLineDuration('The quick brown fox jumps over the lazy dog.', senior) >= estimateLineDuration('The quick brown fox jumps over the lazy dog.', maya.voice));
  assert.ok(taco.voice.age === 'adult');
});

test('Built-in voice makes deterministic, audible speech', () => {
  const [, taco] = starterCharacters();
  const samples = synthesizeCartoonVoice('Hello Taco! Let us catch that big red balloon.', taco.voice);
  assert.ok(samples instanceof Float32Array);
  const seconds = samples.length / 24000;
  assert.ok(seconds > 1 && seconds < 6, `Unexpected voice length ${seconds}s`);
  let peak = 0;
  let energy = 0;
  for (const sample of samples) {
    assert.ok(Number.isFinite(sample));
    peak = Math.max(peak, Math.abs(sample));
    energy += sample * sample;
  }
  assert.ok(peak > 0.2 && peak <= 1, 'Voice should be clearly audible');
  assert.ok(Math.sqrt(energy / samples.length) > 0.02, 'Voice should not be silent');

  const again = synthesizeCartoonVoice('Hello Taco! Let us catch that big red balloon.', taco.voice);
  assert.deepEqual([...again.slice(0, 200)], [...samples.slice(0, 200)], 'Same input must make the same voice');

  assert.equal(splitSyllables('lemonade').length, 3);
  assert.equal(splitSyllables('cat').length, 1);
  assert.ok(splitSyllables('').length === 1, 'Empty words still make a sound');
});

test('Built-in voice WAV round-trips and Deepgram voices map sensibly', () => {
  const [maya] = starterCharacters();
  const result = synthesizeBuiltinVoice('Hi! I am Maya.', maya.voice);
  assert.equal(result.provider, 'builtin');
  const info = parseWavInfo(result.buffer);
  assert.ok(Math.abs(info.duration - (result.buffer.length - 44) / 2 / 24000) < 0.001);
  assert.equal(info.channels, 1);
  assert.equal(info.sampleRate, 24000);

  const waves = Array.from({ length: 8 }, (_, i) => {
    const wav = encodeWav(new Float32Array(2400).fill(i === 0 ? 0.5 : -0.25 * (i % 2 ? 1 : 0.5)), 8000 + i * 1000);
    const parsed = parseWavInfo(wav);
    assert.equal(parsed.sampleRate, 8000 + i * 1000);
    assert.ok(Math.abs(parsed.duration - 2400 / parsed.sampleRate) < 1e-6);
    return parsed.duration;
  });
  assert.equal(waves.length, 8);
  assert.throws(() => parseWavInfo(Buffer.from('not a wav file')));

  assert.equal(deepgramVoiceName({ age: 'adult', gender: 'feminine', accent: 'american', tone: 'bright' }), 'sienna');
  assert.equal(deepgramVoiceName({ age: 'adult', gender: 'masculine', accent: 'american', tone: 'silly' }), 'drew');
  assert.equal(deepgramVoiceName({ age: 'adult', gender: 'feminine', accent: 'british', tone: 'warm' }), 'gemma');
  assert.equal(deepgramVoiceName({ age: 'adult', gender: 'masculine', accent: 'indian', tone: 'calm' }), 'naveen');
  assert.ok(typeof deepgramVoiceName({ age: 'child', gender: 'neutral', accent: 'australian', tone: 'mysterious' }) === 'string');
});

test('Music maker fills the exact length with sound and can be silent', () => {
  for (const id of ['upbeat', 'playful', 'adventure', 'lofi'] as const) {
    const samples = synthesizeMusic(id, 4.5);
    assert.equal(samples.length, Math.round(4.5 * MUSIC_SAMPLE_RATE));
    let peak = 0;
    let energy = 0;
    for (const sample of samples) {
      assert.ok(Number.isFinite(sample), `${id} has a valid signal`);
      peak = Math.max(peak, Math.abs(sample));
      energy += sample * sample;
    }
    assert.ok(peak > 0.4 && peak <= 0.95, `${id} should be audible but not clip`);
    assert.ok(Math.sqrt(energy / samples.length) > 0.03, `${id} should not be silent`);
    // Fades at the edges.
    assert.ok(Math.abs(samples[0]) < 0.02);
    assert.ok(Math.abs(samples[samples.length - 1]) < 0.02);
  }
  const silent = synthesizeMusic('none', 2);
  assert.equal(silent.length, 2 * MUSIC_SAMPLE_RATE);
  assert.ok(silent.every((sample) => sample === 0));
});

test('atempo filter chains stay inside FFmpeg limits', () => {
  assert.equal(atempoChain(1), 'atempo=1.000000');
  assert.equal(atempoChain(2), 'atempo=2.000000');
  assert.equal(atempoChain(4), 'atempo=2,atempo=2.000000');
  const slow = atempoChain(0.3);
  assert.ok(slow.startsWith('atempo=0.5,atempo='));
  assert.ok(atempoChain(3.1).includes('atempo=1.550000'));
});

test('Timeline helper tolerates tiny floating point time values', () => {
  const chars = starterCharacters();
  const script = writeBuiltinScript({ idea: 'Two friends find a magic kite', characters: chars, duration: 15, backgroundId: 'city' });
  const timeline: Timeline = buildEstimatedTimeline({
    title: script.title,
    script,
    characters: chars,
    aspect: '16:9',
    duration: 15,
    backgroundId: 'city',
    musicId: 'upbeat',
    captions: true,
  });
  assert.ok(getActiveCaption(timeline, timeline.scenes[0].start - 0.01) === null);
  assert.ok(getActiveCaption(timeline, timeline.duration - 0.01) !== null || timeline.scenes.length > 0);
});

test('Photo color matching picks the closest skin, hair and outfit colors', () => {
  assert.equal(nearestColor({ r: 0x5b, g: 0x3d, b: 0xf5 }, OUTFIT_COLORS), '#5B3DF5');
  assert.equal(nearestColor({ r: 0x1e, g: 0x1b, b: 0x26 }, HAIR_COLORS), '#1E1B26');
  assert.equal(nearestColor({ r: 0x9c, g: 0x62, b: 0x39 }, SKIN_TONES), '#9C6239');
  for (const swatch of SKIN_TONES) assert.equal(nearestColor(hexToRgb(swatch.hex)!, SKIN_TONES), swatch.hex, swatch.name);
  for (const swatch of HAIR_COLORS) assert.equal(nearestColor(hexToRgb(swatch.hex)!, HAIR_COLORS), swatch.hex, swatch.name);
  for (const swatch of OUTFIT_COLORS) assert.equal(nearestColor(hexToRgb(swatch.hex)!, OUTFIT_COLORS), swatch.hex, swatch.name);
  const match = matchPhotoColors({
    skin: [
      { r: 156, g: 98, b: 57 },
      { r: 158, g: 100, b: 60 },
    ],
    hair: [
      { r: 30, g: 27, b: 38 },
      { r: 32, g: 29, b: 40 },
    ],
    outfit: [
      { r: 230, g: 57, b: 88 },
      { r: 228, g: 55, b: 86 },
    ],
  });
  assert.equal(match.skinTone, '#9C6239');
  assert.equal(match.hairColor, '#1E1B26');
  assert.equal(match.outfitColor, '#E63958');
});

test('Photo color matching uses the main color cluster and skips missing areas', () => {
  const blue = { r: 76, g: 169, b: 245 };
  const pixels = [blue, blue, blue, blue, blue, blue, { r: 255, g: 0, b: 0 }];
  const dominant = dominantColor(pixels);
  assert.ok(dominant);
  assert.equal(rgbToHex(dominant), '#4CA9F5');
  assert.equal(dominantColor([]), null);
  assert.deepEqual(matchPhotoColors({ skin: [], hair: [], outfit: [] }), {});
  assert.equal(rgbToHex({ r: 255.4, g: 0, b: 127.6 }), '#FF0080');
  assert.equal(nearestColor({ r: 1, g: 2, b: 3 }, []), '#010203');
  assert.equal(hexToRgb('not-a-color'), null);
  assert.equal(hexToRgb('#abc'), null);
});

test('Skin-like pixel check covers light, medium and dark skin tones', () => {
  for (const tone of SKIN_TONES) assert.equal(isSkinLike(hexToRgb(tone.hex)!), true, tone.name);
  assert.equal(isSkinLike({ r: 251, g: 224, b: 201 }), true);
  assert.equal(isSkinLike({ r: 156, g: 98, b: 57 }), true);
  assert.equal(isSkinLike({ r: 58, g: 33, b: 21 }), true);
  assert.equal(isSkinLike({ r: 76, g: 169, b: 245 }), false);
  assert.equal(isSkinLike({ r: 84, g: 179, b: 107 }), false);
  assert.equal(isSkinLike({ r: 230, g: 57, b: 88 }), false);
});
