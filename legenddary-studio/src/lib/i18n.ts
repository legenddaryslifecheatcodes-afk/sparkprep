// Simple message dictionary. To add a language later, copy the English keys into
// a new dictionary and switch the active locale (the UI reads strings through t()).
export const DEFAULT_LOCALE = 'en';

const en = {
  'brand.name': 'Legenddary Studio',
  'brand.tagline': 'Turn your idea into a cartoon',
  'landing.eyebrow': 'Cartoon maker for everyone',
  'landing.title': 'Turn your idea into a cartoon in minutes.',
  'landing.subtitle':
    'Pick fun characters, write a short story (or let the Story Helper draft it), choose a scene, and download a ready-to-share cartoon video. No drawing or editing skills needed.',
  'landing.cta.start': "Start creating — it's free",
  'landing.cta.demo': 'Try the demo',
  'landing.steps.title': 'Three easy steps',
  'auth.signIn': 'Sign in',
  'auth.signUp': 'Create account',
  'auth.welcomeBack': 'Welcome back!',
  'auth.join': 'Join Legenddary Studio',
  'studio.step.characters': 'Characters',
  'studio.step.story': 'Story',
  'studio.step.video': 'Setting & video',
  'studio.next.story': 'Next: Write your story',
  'studio.next.video': 'Next: Setting & video',
  'studio.generate': 'Make my cartoon',
  'preview.sound': 'Preview with sound. Press Play to hear your characters and the music. The first play takes a few seconds while the voices get ready.',
} as const;

export type MessageKey = keyof typeof en;

const dictionaries: Record<string, Partial<Record<MessageKey, string>>> = { en };

export function t(key: MessageKey, locale: string = DEFAULT_LOCALE): string {
  return dictionaries[locale]?.[key] ?? en[key];
}

export const AVAILABLE_LOCALES = [{ id: 'en', label: 'English' }];
