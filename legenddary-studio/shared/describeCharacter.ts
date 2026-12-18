// Turns a plain-English description into character traits and a matching voice.
// This is a deterministic local parser, so "Describe it" works without any AI key.
import type { Character, CharacterTraits, HairStyleId, HeadwearId, HeritageId, OutfitId, SpeciesId, VoiceGender, VoiceProfile, VoiceTone } from './types.js';
import {
  CREATURE_COLORS,
  HAIR_COLORS,
  OUTFIT_COLORS,
  ageLabelFromYears,
  createCharacterDraft,
  defaultTraitsForSpecies,
  randomVoice,
  speciesKind,
  voiceAgeFromYears,
} from './characterOptions.js';

export interface DescribeResult {
  traits: CharacterTraits;
  voice: VoiceProfile;
  name?: string;
  understood: string[];
}

const SPECIES_WORDS: [RegExp, SpeciesId][] = [
  [/\b(dogs?|pupp(y|ies)|pup|pooch|hound|terrier|poodle)\b/i, 'dog'],
  [/\b(cats?|kittens?|kitty|feline|tabby)\b/i, 'cat'],
  [/\b(lions?|lioness)\b/i, 'lion'],
  [/\b(birds?|parrot|owl|eagle|penguin|robin|sparrow|toucan|chick|chicken|duck|hen)\b/i, 'bird'],
  [/\b(bears?|grizzly|panda|teddy)\b/i, 'bear'],
  [/\b(rabbits?|bunn(y|ies)|hare)\b/i, 'rabbit'],
  [/\b(dragons?|wyvern|drake)\b/i, 'dragon'],
  [/\b(unicorns?)\b/i, 'unicorn'],
  [/\b(robots?|androids?|bot|droid|machine)\b/i, 'robot'],
  [/\b(aliens?|extraterrestrial|martian|space creature)\b/i, 'alien'],
];

const HERITAGE_WORDS: [RegExp, HeritageId][] = [
  [/\b(black|african[- ]american|african|nigerian|ghanaian|kenyan|ethiopian|jamaican|haitian)\b/i, 'black'],
  [/\b(white|european|irish|italian|polish|swedish|german|french|british)\b/i, 'white'],
  [/\b(latin[ao]?|mexican|hispanic|chicano|chicana|puerto rican|cuban|brazilian|colombian)\b/i, 'latino'],
  [/\b(chinese|east asian|japanese|korean|taiwanese)\b/i, 'chinese'],
  [/\b(south asian|indian|pakistani|bangladeshi|sri lankan|nepali)\b/i, 'south_asian'],
  [/\b(middle eastern|north african|arab|lebanese|moroccan|egyptian|persian|turkish)\b/i, 'middle_eastern'],
  [/\b(native|indigenous|first nations|māori|maori|navajo|dine|cherokee|lakota|inuit)\b/i, 'native'],
  [/\b(pacific islander|samoan|tongan|hawaiian|fijian|tahitian)\b/i, 'pacific_islander'],
  [/\b(southeast asian|filipino|filipina|vietnamese|thai|indonesian|malaysian|cambodian)\b/i, 'southeast_asian'],
  [/\b(caribbean|trinidadian|bajan|barbadian)\b/i, 'caribbean'],
  [/\b(mixed heritage|mixed race|biracial|multiracial|mixed)\b/i, 'mixed'],
];

const SKIN_WORDS: [RegExp, string, string][] = [
  [/\b(porcelain|very pale|palest)\b/i, '#FBE0C9', 'Porcelain skin'],
  [/\b(fair|pale|light skin|light-skinned|light skinned|ivory)\b/i, '#F4CFB0', 'Light skin'],
  [/\b(peach|rose beige)\b/i, '#EDBE98', 'Peach skin'],
  [/\b(olive|sun[- ]kissed|golden tan)\b/i, '#C98F5F', 'Golden tan skin'],
  [/\b(tan|light brown|light-brown|honey)\b/i, '#DDA773', 'Tan skin'],
  [/\b(bronze|caramel|warm brown|warm-brown)\b/i, '#B3784A', 'Bronze skin'],
  [/\b(medium[- ]brown|medium brown|chestnut)\b/i, '#9C6239', 'Medium brown skin'],
  [/\b(deep(est)? (brown|skin)|dark(est)? (brown|skin)|rich espresso|ebony|very dark)\b/i, '#4E2C1C', 'Deep brown skin'],
  [/\b(brown skin|brown|mocha|deep)\b/i, '#9C6239', 'Brown skin'],
  [/\b(black skin|dark skin|dark-skinned)\b/i, '#5C3824', 'Deep brown skin'],
];

const HAIR_COLOR_WORDS: [RegExp, string, string][] = [
  [/\b(blonde|blond|golden hair|sunny hair)\b/i, '#F2C65C', 'Blonde hair'],
  [/\b(auburn)\b/i, '#9A4A2E', 'Auburn hair'],
  [/\b(copper|redhead|red hair|ginger hair|orange hair)\b/i, '#C75B32', 'Copper hair'],
  [/\b(ginger)\b/i, '#C75B32', 'Ginger hair'],
  [/\b(silver|grey|gray)\b/i, '#C9C7D4', 'Silver hair'],
  [/\b(white hair|snowy hair|snow white hair)\b/i, '#F7F3EA', 'White hair'],
  [/\b(pink hair|bubblegum hair)\b/i, '#FF7FB0', 'Pink hair'],
  [/\b(blue hair|ocean hair)\b/i, '#2F6FED', 'Blue hair'],
  [/\b(purple hair|violet hair|lavender hair)\b/i, '#7C4DFF', 'Purple hair'],
  [/\b(green hair|lime hair)\b/i, '#7BC950', 'Green hair'],
  [/\b(teal hair|turquoise hair)\b/i, '#19A99C', 'Teal hair'],
  [/\b(black hair|jet black hair|raven hair)\b/i, '#1E1B26', 'Black hair'],
  [/\b(brown hair|brunette)\b/i, '#6B4226', 'Brown hair'],
];

const HAIR_STYLE_WORDS: [RegExp, HairStyleId, string][] = [
  [/\b(bald|shaved head|no hair)\b/i, 'bald', 'Bald'],
  [/\b(buzz cut|buzzed)\b/i, 'buzz', 'Buzz cut'],
  [/\b(pixie)\b/i, 'pixie', 'Pixie cut'],
  [/\b(afro)\b/i, 'afro', 'Afro'],
  [/\b(braids?|braided|plaits?)\b/i, 'braids', 'Braids'],
  [/\b(locs|dreadlocks|dreads)\b/i, 'locs', 'Locs'],
  [/\b(top bun|hair bun|in a bun|man bun|bun)\b/i, 'bun', 'Hair bun'],
  [/\b(ponytail|pony tail)\b/i, 'ponytail', 'Ponytail'],
  [/\b(bob cut|bob)\b/i, 'bob', 'Bob haircut'],
  [/\b(long hair|long)\b/i, 'long', 'Long hair'],
  [/\b(wavy hair|waves|wavy)\b/i, 'waves', 'Wavy hair'],
  [/\b(curly crop|short curls|curly)\b/i, 'curly', 'Curly hair'],
  [/\b(coily|coils|tight curls|natural hair)\b/i, 'coily', 'Coily hair'],
  [/\b(short hair|short)\b/i, 'short', 'Short hair'],
];

const OUTFIT_WORDS: [RegExp, OutfitId][] = [
  [/\b(chef('s)? (coat|jacket|outfit|uniform)?|chef)\b/i, 'chef'],
  [/\b(school (sweater|uniform)|uniform|sweater vest)\b/i, 'schoolUniform'],
  [/\b(space ?suit|astronaut suit|spacesuit)\b/i, 'spaceSuit'],
  [/\b(art apron|apron)\b/i, 'apron'],
  [/\b(overalls|dungarees)\b/i, 'overalls'],
  [/\b(hoodie|hoody|sweatshirt)\b/i, 'hoodie'],
  [/\b(aloha shirt|hawaiian shirt|floral shirt)\b/i, 'alohaShirt'],
  [/\b(salwar|kameez|shalwar)\b/i, 'salwar'],
  [/\b(hanfu)\b/i, 'hanfu'],
  [/\b(huipil)\b/i, 'huipil'],
  [/\b(kente)\b/i, 'kente'],
  [/\b(dashiki)\b/i, 'dashiki'],
  [/\b(thobe|thawb|kandura)\b/i, 'thobe'],
  [/\b(abaya)\b/i, 'abaya'],
  [/\b(ribbon skirt)\b/i, 'ribbonSkirt'],
  [/\b(sari|saree)\b/i, 'sari'],
  [/\b(button[- ]?up|button shirt|dress shirt|collared shirt|(?<!t[- ])shirt)\b/i, 'buttonShirt'],
  [/\b(sunny dress|sundress|dress|gown|frock)\b/i, 'dress'],
  [/\b(t[- ]?shirt|tee|tank top|top)\b/i, 'tee'],
];

const HEADWEAR_WORDS: [RegExp, HeadwearId, string][] = [
  [/\b(sunglasses|shades)\b/i, 'sunglasses', 'Sunglasses'],
  [/\b(glasses|spectacles|eyeglasses)\b/i, 'glasses', 'Glasses'],
  [/\b(hijab|headscarf|head scarf)\b/i, 'hijab', 'Hijab'],
  [/\b(head wrap|headwrap|turban|gele)\b/i, 'headwrap', 'Head wrap'],
  [/\b(chef('s)? hat|toque)\b/i, 'chefHat', 'Chef hat'],
  [/\b(beanie|knit hat|winter hat)\b/i, 'beanie', 'Beanie'],
  [/\b(baseball cap|cap|hat)\b/i, 'cap', 'Cap'],
  [/\b(flower|crown of flowers|floral crown)\b/i, 'flower', 'Flower'],
  [/\b(crown|tiara)\b/i, 'crown', 'Crown'],
  [/\b(hair bow|bow)\b/i, 'bow', 'Bow'],
  [/\b(headphones|headset|earphones|earmuffs)\b/i, 'headphones', 'Headphones'],
];

const TONE_WORDS: [RegExp, VoiceTone][] = [
  [/\b(silly|funny|goofy|goofball|playful|wacky|zany|jokester)\b/i, 'silly'],
  [/\b(mysterious|spooky|magical|mystic|secretive|enigmatic)\b/i, 'mysterious'],
  [/\b(brave|bold|confident|loud|strong|fearless|heroic|daring|boisterous)\b/i, 'bold'],
  [/\b(calm|gentle|quiet|soft[- ]spoken|peaceful|shy|serene|soothing)\b/i, 'calm'],
  [/\b(warm|kind|friendly|caring|sweet|motherly|fatherly|cozy)\b/i, 'warm'],
  [/\b(cheerful|bubbly|happy|joyful|sunny|energetic|excited|enthusiastic|bright)\b/i, 'bright'],
];

const ACCENT_WORDS: [RegExp, VoiceProfile['accent'], string][] = [
  [/\b(british|english accent|london|uk accent)\b/i, 'british', 'British accent'],
  [/\b(australian|aussie)\b/i, 'australian', 'Australian accent'],
  [/\b(irish)\b/i, 'irish', 'Irish accent'],
  [/\b(indian|desi)\b/i, 'indian', 'Indian accent'],
  [/\b(american|us accent)\b/i, 'american', 'American accent'],
];

const OUTFIT_COLOR: [RegExp, string, string][] = [
  [/\bred\b/i, '#E63958', 'red'],
  [/\borange\b/i, '#FF9642', 'orange'],
  [/\byellow\b/i, '#FFC83D', 'yellow'],
  [/\bgold(en)?\b/i, '#FFC83D', 'gold'],
  [/\bgreen\b/i, '#54B36B', 'green'],
  [/\bblue\b/i, '#4CA9F5', 'blue'],
  [/\bpurple\b/i, '#7B3F9E', 'purple'],
  [/\bviolet\b/i, '#7B3F9E', 'violet'],
  [/\bpink\b/i, '#FF8FB1', 'pink'],
  [/\bteal\b|\bturquoise\b/i, '#128C8C', 'teal'],
  [/\bcoral\b/i, '#FF6B4A', 'coral'],
  [/\bnavy\b/i, '#26356E', 'navy'],
  [/\bblack\b/i, '#2A2740', 'black'],
  [/\bwhite\b/i, '#F8F5F0', 'white'],
  [/\bcream\b|\bbeige\b/i, '#FFF1DC', 'cream'],
  [/\bbrown\b/i, '#6B4632', 'brown'],
];

const CREATURE_COLOR_WORDS: [RegExp, string, string][] = [
  [/\b(cream|ivory)\b/i, '#FFF1DC', 'Cream'],
  [/\b(white|snow)\b/i, '#F8F5F0', 'Snow'],
  [/\b(sand|beige)\b/i, '#E8C99B', 'Sand'],
  [/\b(golden|gold|honey)\b/i, '#E3A857', 'Honey gold'],
  [/\b(orange|tangerine)\b/i, '#FF8B4D', 'Tangerine'],
  [/\b(ginger|rust)\b/i, '#DB7A3D', 'Ginger'],
  [/\b(brown|caramel|tan)\b/i, '#B97845', 'Caramel'],
  [/\b(chocolate|dark brown)\b/i, '#623B25', 'Chocolate'],
  [/\b(black|charcoal)\b/i, '#3A3A46', 'Charcoal'],
  [/\b(gray|grey|silver)\b/i, '#B9C0CE', 'Silver'],
  [/\b(blue|sky blue)\b/i, '#6BB9F5', 'Sky blue'],
  [/\b(mint)\b/i, '#72D6BE', 'Mint'],
  [/\b(teal|turquoise)\b/i, '#1E9E9A', 'Teal'],
  [/\b(purple|lavender)\b/i, '#B79AF5', 'Lavender'],
  [/\b(pink)\b/i, '#FF9CC2', 'Bubblegum'],
  [/\b(green|lime)\b/i, '#9AD25C', 'Lime'],
];

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function titleCaseName(raw: string): string {
  return raw.charAt(0).toUpperCase() + raw.slice(1).toLowerCase();
}

export function describeCharacter(input: string, base?: Character): DescribeResult {
  const source = input.trim();
  const lower = source.toLowerCase();
  const fallback = base ?? createCharacterDraft();
  let traits: CharacterTraits = clone(fallback.traits);
  let voice: VoiceProfile = clone(fallback.voice);
  const understood: string[] = [];
  let name: string | undefined;

  // Name
  const nameMatch = source.match(/\b(?:named|called)\s+["“']?([A-Za-z][A-Za-z0-9'-]{1,19})/i);
  if (nameMatch) {
    name = titleCaseName(nameMatch[1]);
    understood.push(`Named ${name}`);
  }

  // Species
  let species: SpeciesId | undefined;
  for (const [re, id] of SPECIES_WORDS) {
    if (re.test(lower)) {
      species = id;
      break;
    }
  }

  // Heritage
  let heritage: HeritageId | undefined;
  for (const [re, id] of HERITAGE_WORDS) {
    if (re.test(lower)) {
      heritage = id;
      break;
    }
  }

  const finalSpecies = species ?? traits.species;
  const kind = speciesKind(finalSpecies);
  if (species) {
    if (species !== traits.species) {
      traits = defaultTraitsForSpecies(species, kind === 'human' ? (heritage ?? 'mixed') : undefined);
      // Keep clothing choices the user had already made when changing species.
      if (base && base.traits.outfit) {
        traits.outfit = base.traits.outfit;
        traits.outfitColor = base.traits.outfitColor;
        traits.outfitAccent = base.traits.outfitAccent;
        traits.headwear = base.traits.headwear;
      }
    }
    understood.push(species === 'human' ? 'Human' : species.charAt(0).toUpperCase() + species.slice(1));
  }

  if (kind === 'human' && heritage) {
    traits.heritage = heritage;
    const found = {
      black: '#683D25',
      white: '#F4CFB0',
      latino: '#B3784A',
      chinese: '#EDBE98',
      south_asian: '#9C6239',
      middle_eastern: '#C98F5F',
      native: '#B3784A',
      pacific_islander: '#84502F',
      southeast_asian: '#DDA773',
      caribbean: '#5C3824',
      mixed: '#DDA773',
      own: traits.skinTone,
    }[heritage];
    if (found) traits.skinTone = found;
    understood.push('Heritage noted');
  } else if (kind !== 'human') {
    traits.heritage = 'own';
  }

  // Skin tone (humans)
  if (kind === 'human') {
    for (const [re, hex, label] of SKIN_WORDS) {
      if (re.test(lower)) {
        traits.skinTone = hex;
        if (!understood.includes(label)) understood.push(label);
        break;
      }
    }
  } else {
    // Creature base colour, only when the colour sits near the species word or the word "fur".
    for (const [re, hex, label] of CREATURE_COLOR_WORDS) {
      const m = lower.match(re);
      if (!m || m.index === undefined) continue;
      const before = lower.slice(Math.max(0, m.index - 28), m.index + m[0].length + 28);
      const nearSpecies = species ? SPECIES_WORDS.find(([r]) => r.test(before))?.[1] === finalSpecies : false;
      if (nearSpecies || /\b(fur|feathers?|scales?|skin|coat|body|metal)\b/.test(before)) {
        traits.skinTone = hex;
        understood.push(`${label} ${speciesInfoWord(finalSpecies)}`);
        break;
      }
    }
    if (base?.traits.species !== finalSpecies && !traits.skinTone) {
      traits.skinTone = CREATURE_COLORS[4].hex;
    }
  }

  // Hair style, texture and colour (humans)
  if (kind === 'human') {
    let styleMatched = false;
    for (const [re, id, label] of HAIR_STYLE_WORDS) {
      // Do not treat "long" or "short" as hair if the sentence clearly talks about height.
      if ((id === 'long' || id === 'short') && !/\bhair\b/.test(lower)) continue;
      if (re.test(lower)) {
        traits.hairStyle = id;
        styleMatched = true;
        if (id === 'curly') traits.hairTexture = 'curly';
        if (id === 'coily' || id === 'afro' || id === 'locs' || id === 'braids') traits.hairTexture = 'coily';
        if (id === 'waves') traits.hairTexture = 'wavy';
        if (id === 'bob' || id === 'pixie' || id === 'buzz') traits.hairTexture = 'straight';
        understood.push(label);
        break;
      }
    }
    if (!styleMatched) {
      if (/\bcurly\b/.test(lower)) {
        traits.hairTexture = 'curly';
        if (traits.hairStyle === 'short' || traits.hairStyle === 'buzz') traits.hairStyle = 'curly';
        understood.push('Curly hair');
      } else if (/\b(wavy|waves)\b/.test(lower)) {
        traits.hairTexture = 'wavy';
        understood.push('Wavy hair');
      } else if (/\b(straight)\b/.test(lower)) {
        traits.hairTexture = 'straight';
        understood.push('Straight hair');
      } else if (/\bcoily\b/.test(lower)) {
        traits.hairTexture = 'coily';
        understood.push('Coily hair');
      }
    }
    for (const [re, hex, label] of HAIR_COLOR_WORDS) {
      if (re.test(lower)) {
        traits.hairColor = hex;
        understood.push(label);
        break;
      }
    }
  }

  // Age
  const ageMatch = lower.match(/\b(\d{1,2})\s*(?:-|\s)?\s*(?:years? old|year-old|yo)\b/);
  if (ageMatch) {
    const years = Math.max(8, Math.min(80, parseInt(ageMatch[1], 10)));
    traits.age = years;
    understood.push(`Age ${years}`);
  } else if (/\b(baby|toddler|little kid|young child)\b/.test(lower)) {
    traits.age = 8;
    understood.push('Young child');
  } else if (/\b(grandma|grandmother|granny|nana|grandpa|grandfather|elderly|senior citizen|old (man|woman|person|lady)|old)\b/.test(lower)) {
    traits.age = 68;
    understood.push('Senior');
  } else if (/\b(teenager|teen|high schooler)\b/.test(lower)) {
    traits.age = 15;
    understood.push('Teen');
  } else if (/\b(kid|child|young girl|young boy|schoolgirl|schoolboy)\b/.test(lower)) {
    traits.age = 10;
    understood.push('Kid');
  } else if (/\b(young adult|twenty[- ]something|in their twenties)\b/.test(lower)) {
    traits.age = 24;
    understood.push('Young adult');
  } else if (/\b(grown[- ]up|adult|parent|mom|mother|dad|father|teacher)\b/.test(lower)) {
    traits.age = 34;
    understood.push('Adult');
  }

  // Build & height
  if (/\b(tall|long legs|high)\b/.test(lower) && !/hair|dress|coat/.test(lower.slice(Math.max(0, lower.search(/\b(tall|long legs|high)\b/) - 12), lower.search(/\b(tall|long legs|high)\b/) + 18))) {
    traits.height = 82;
    understood.push('Tall');
  }
  if (/\b(short|petite|little)\b/.test(lower) && /\b(height|short|petite|little)\b/.test(lower) && !/\bshort hair\b/.test(lower)) {
    traits.height = 28;
    if (/\bpetite|little\b/.test(lower)) {
      traits.build = Math.min(traits.build, 34);
      traits.bodyType = 'slim';
    }
    understood.push('Short');
  }
  if (/\b(slim|thin|skinny|slender|lean)\b/.test(lower)) {
    traits.bodyType = 'slim';
    traits.build = 24;
    understood.push('Slim build');
  } else if (/\b(athletic|fit|sporty|toned)\b/.test(lower)) {
    traits.bodyType = 'athletic';
    traits.build = 52;
    understood.push('Athletic build');
  } else if (/\b(curvy|hourglass|pear-shaped)\b/.test(lower)) {
    traits.bodyType = 'curvy';
    traits.build = 62;
    understood.push('Curvy build');
  } else if (/\b(broad|stocky|burly|barrel[- ]chested)\b/.test(lower)) {
    traits.bodyType = 'broad';
    traits.build = 72;
    understood.push('Broad build');
  } else if (/\b(plus[- ]size|chubby|chubby|heavy|round|plump|fluffy|stout)\b/.test(lower)) {
    traits.bodyType = 'plus';
    traits.build = 82;
    understood.push('Fuller build');
  }

  // Outfit and its colour
  let matchedOutfit: OutfitId | undefined;
  let outfitIndex = -1;
  for (const [re, id] of OUTFIT_WORDS) {
    const m = lower.match(re);
    if (m && m.index !== undefined) {
      matchedOutfit = id;
      outfitIndex = m.index;
      understood.push('Outfit noted');
      break;
    }
  }
  if (matchedOutfit) {
    traits.outfit = matchedOutfit;
    const before = lower.slice(Math.max(0, outfitIndex - 32), outfitIndex);
    for (const [re, hex, label] of OUTFIT_COLOR) {
      if (re.test(before)) {
        traits.outfitColor = hex;
        understood.push(`${label.charAt(0).toUpperCase() + label.slice(1)} outfit`);
        break;
      }
    }
  } else {
    // "wearing red" / "dressed in blue" without naming the garment.
    const worn = lower.match(/\b(?:wearing|wears|dressed in|in)\s+(?:a\s+|an\s+)?(red|orange|yellow|gold(?:en)?|green|blue|purple|violet|pink|teal|turquoise|coral|navy|black|white|cream|beige|brown)\b/);
    if (worn) {
      const found = OUTFIT_COLOR.find(([re]) => re.test(worn[1]));
      if (found) {
        traits.outfitColor = found[1];
        understood.push(`${found[2].charAt(0).toUpperCase() + found[2].slice(1)} clothes`);
      }
    }
  }

  // Headwear
  for (const [re, id, label] of HEADWEAR_WORDS) {
    if (re.test(lower)) {
      // "hat" should not override an explicit "chef hat" or "sun hat" already matched above.
      if (id === 'cap' && /\b(chef('s)? hat|toque|beanie|sun hat|flower crown)\b/.test(lower)) continue;
      traits.headwear = id;
      understood.push(label);
      break;
    }
  }

  // Voice
  let gender: VoiceGender | undefined;
  if (/\b(she|her|hers|woman|girl|lady|mother|mom|mum|grandma|grandmother|aunt|sister|daughter|queen|princess|waitress|actress)\b/.test(lower)) {
    gender = 'feminine';
  } else if (/\b(he|him|his|man|boy|guy|father|dad|grandpa|grandfather|uncle|brother|son|king|prince|waiter|actor)\b/.test(lower)) {
    gender = 'masculine';
  } else if (/\b(they|them|their|nonbinary|non-binary|genderfluid|gender-fluid)\b/.test(lower)) {
    gender = 'neutral';
  }
  if (gender) {
    voice.gender = gender;
    understood.push(`${gender.charAt(0).toUpperCase() + gender.slice(1)} voice`);
  }
  for (const [re, tone] of TONE_WORDS) {
    if (re.test(lower)) {
      voice.tone = tone;
      understood.push(`${tone.charAt(0).toUpperCase() + tone.slice(1)} voice`);
      break;
    }
  }
  for (const [re, accent, label] of ACCENT_WORDS) {
    if (re.test(lower)) {
      voice.accent = accent;
      understood.push(label);
      break;
    }
  }
  voice.age = voiceAgeFromYears(traits.age);

  // If the age did not match a rule, keep a sensible random-like tone instead of always the default.
  if (understood.length === 0) {
    voice = { ...voice, tone: randomVoice().tone };
  }

  return { traits, voice, name, understood };
}

function speciesInfoWord(species: SpeciesId): string {
  return species === 'robot' ? 'metal' : species === 'bird' ? 'feathers' : species === 'dragon' ? 'scales' : species === 'alien' ? 'skin' : 'fur';
}

export function describeSummary(result: DescribeResult): string {
  if (result.understood.length === 0) return 'No changes found. Try naming a species, colour, hair style, outfit or mood.';
  return result.understood.slice(0, 6).join(' · ');
}

// Keep these imported palettes referenced for downstream UI that imports from one place.
export const DESCRIBE_PALETTES = { CREATURE_COLORS, HAIR_COLORS, OUTFIT_COLORS };

export function describeAgeLabel(age: number): string {
  return ageLabelFromYears(age);
}
