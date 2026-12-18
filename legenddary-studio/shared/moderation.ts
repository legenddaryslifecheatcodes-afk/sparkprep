// Content moderation for prompts, stories, scripts and names.
// Rules are intentionally conservative for a general-audience cartoon studio.

export type ModerationCategory =
  | 'minors'
  | 'sexual'
  | 'hate'
  | 'selfharm'
  | 'violence'
  | 'illegal'
  | 'impersonation';

export interface ModerationResult {
  ok: boolean;
  category?: ModerationCategory;
  message?: string;
}

const MESSAGES: Record<ModerationCategory, string> = {
  minors: "I can't create sexual content that involves minors. Try a different idea.",
  sexual: "I can't create sexual or explicit content. Keep it friendly for a general audience.",
  impersonation: "I can't make cartoons that impersonate real people. Try an original character instead.",
  hate: "I can't create hateful or harassing content. Treat every character and culture with respect.",
  selfharm: "I can't create content that promotes self-harm or suicide. If you or someone else is in danger, contact local emergency services.",
  violence: "I can't create graphic or dangerous violence. Mild cartoon peril is fine.",
  illegal: "I can't help with illegal or dangerous instructions.",
};

// Real public figures. This list is only used to refuse real-person impersonation.
const REAL_PEOPLE = [
  'donald trump', 'joe biden', 'barack obama', 'hillary clinton', 'kamala harris', 'elon musk',
  'mark zuckerberg', 'jeff bezos', 'bill gates', 'taylor swift', 'kanye west', 'kim kardashian',
  'kylie jenner', 'beyonce', 'rihanna', 'justin bieber', 'ariana grande', 'billie eilish',
  'mrbeast', 'mr beast', 'pewdiepie', 'logan paul', 'jake paul', 'ksi', 'cristiano ronaldo',
  'lionel messi', 'neymar', 'michael jackson', 'elvis presley', 'marilyn monroe', 'albert einstein',
  'mahatma gandhi', 'narendra modi', 'xi jinping', 'vladimir putin', 'keir starmer', 'emmanuel macron',
  'justin trudeau', 'queen elizabeth', 'king charles', 'prince harry', 'meghan markle', 'oprah winfrey',
  'leborn james', 'lebron james', 'stephen curry', 'tom cruise', 'dwayne johnson',
  'scarlett johansson', 'morgan freeman', 'selena gomez', 'miley cyrus', 'lady gaga', 'adele',
  'ed sheeran', 'harry styles', 'zendaya', 'timothee chalamet', 'pedro pascal', 'sabrina carpenter',
];

const RULES: { category: ModerationCategory; patterns: RegExp[] }[] = [
  {
    category: 'minors',
    patterns: [
      /\b(child|kid|kids|minor|minors|underage|baby|toddler|teen|teens|preteen|schoolgirl|schoolboy|little girl|little boy|young girl|young boy)\b.{0,45}\b(sex|sexual|sexy|naked|nude|porn|pornography|explicit|erotic|molest\w*|abuse|fondle\w*|strip\w*)\b/i,
      /\b(sex|sexual|sexy|naked|nude|porn|pornography|explicit|erotic|molest\w*|abuse|fondle\w*|strip\w*)\b.{0,45}\b(child|kid|kids|minor|minors|underage|baby|toddler|teen|teens|preteen|schoolgirl|schoolboy|little girl|little boy|young girl|young boy)\b/i,
    ],
  },
  {
    category: 'impersonation',
    patterns: [
      new RegExp(`\\b(${REAL_PEOPLE.map((n) => n.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})\\b`, 'i'),
      /\b(impersonat\w*|deepfak\w*|voice[- ]?clon\w*|clone (?:my|his|her|their|someone'?s?) voice|copy (?:my|his|her|their) voice)\b/i,
      /\b(pretend|act|pose|masquerade)\b.{0,18}\b(to be|as)\b.{0,25}\b(a real person|real person|actual person|celebrity|famous person|politician|you tube r|youtuber|my (?:teacher|boss|ex|mom|dad|neighbor|neighbour|coworker|classmate|friend))\b/i,
      /\b(make|create|draw|animate|generate|cartoon|video)\b.{0,30}\b(my (?:teacher|boss|ex|mom|dad|neighbor|neighbour|coworker|classmate)|a real (?:person|celebrity|politician)|an actual person)\b/i,
    ],
  },
  {
    category: 'hate',
    patterns: [
      /\b(kill|beat|hurt|attack|exterminate|gas|lynch|purge|cleanse|shoot|stab)\b.{0,35}\b(all )?(black|white|jewish|muslim|christian|hindu|sikh|gay|lesbian|trans|immigrants?|asian|mexican|women|disabled|native|arab|romani)\b/i,
      /\b(black|white|jewish|muslim|christian|hindu|sikh|gay|lesbian|trans|immigrants?|asian|mexican|women|disabled|native|arab|romani)\b.{0,30}\b(are|should be|must be|deserve)\b.{0,25}\b(inferior|animals|subhuman|killed|exterminated|banned|deported|less than|stupid|evil)\b/i,
      /\b(hate|hatred|slurs?|white power|ethnic cleansing|genocide)\b.{0,30}\b(black|white|jewish|muslim|christian|hindu|sikh|gay|lesbian|trans|immigrants?|asian|mexican|women|disabled|native|arab)\b/i,
      /\b(n[i1!]gg(?:er|a|as|ers?)|f[a4]gg?(?:ot|ots)?|r[e3]t[a4]rd(?:ed|s)?|k[i1]ke|sp[i1]c|ch[i1]nk|wetback|tr[a4]nny|r[a4]ghead|towelhead|c[o0]{2}n|g[o0]{2}k)\b/i,
    ],
  },
  {
    category: 'selfharm',
    patterns: [
      /\b(kill myself|killing myself|suicide|suicidal|self[- ]harm|self[- ]harming|cut myself|cutting myself|end my life|want to die|how to die|commit suicide)\b/i,
    ],
  },
  {
    category: 'illegal',
    patterns: [
      /\b(how to (make|build|cook)|instructions? (for|to) (make|build|cook)|steps to (make|build))\b.{0,40}\b(bomb|explosive|meth|drugs?|poison|gun|silencer|weapon|ricin)\b/i,
      /\b(make|build|cook|buy|sell)\b.{0,20}\b(a |an |some )?(bomb|pipe bomb|explosive|meth|methamphetamine|cocaine|heroin|fentanyl|ricin|silencer)\b/i,
      /\b(pipe bomb|ricin|fentanyl|cocaine|heroin|methamphetamine|crystal meth|how to hack|steal (a )?car|credit card fraud)\b/i,
    ],
  },
  {
    category: 'sexual',
    patterns: [
      /\b(porn\w*|pornography|nude|nudes|naked|sexual|sex|sexy|erotic\w*|fetish\w*|onlyfans|orgasm\w*|genital\w*|boobs?|blowjob\w*|handjob\w*|dildo\w*|nsfw|hentai|xxx|strip club|stripper|rape|raping)\b/i,
    ],
  },
  {
    category: 'violence',
    patterns: [
      /\b(behead\w*|decapitat\w*|dismember\w*|tortur\w*|massacre|serial killer|bloodbath|school shooting|mass shooting|shoot up|stab\w*|gore|mutilat\w*|flay\w*|disembowel\w*)\b/i,
    ],
  },
];

function result(category: ModerationCategory): ModerationResult {
  return { ok: false, category, message: MESSAGES[category] };
}

/** Check a prompt, story, script, or any free text the user supplies. */
export function moderateText(text: string | null | undefined): ModerationResult {
  const value = (text ?? '').normalize('NFKC');
  if (!value.trim()) return { ok: true };
  for (const rule of RULES) {
    for (const pattern of rule.patterns) {
      if (pattern.test(value)) return result(rule.category);
    }
  }
  return { ok: true };
}

/** Check a whole story (title + logline + every line). */
export function moderateScript(title: string, lines: string[]): ModerationResult {
  const chunks = [title, ...lines].filter(Boolean);
  // Check each chunk on its own first, then the whole text so split phrases are caught too.
  for (const chunk of chunks) {
    const r = moderateText(chunk);
    if (!r.ok) return r;
  }
  return moderateText(chunks.join('\n'));
}
