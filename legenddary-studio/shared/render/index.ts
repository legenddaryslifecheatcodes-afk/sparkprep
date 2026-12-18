// Public entry point for the shared cartoon renderer.
export * from './draw.js';
export { drawCharacter, type CharacterDrawOptions } from './character.js';
export { BACKGROUNDS, BACKGROUND_LIST, drawBackground } from './backgrounds.js';
export { BRAND_NAME, drawBrandMark, drawWordmark, drawWatermark, drawIntroCard, drawCaptionBar, drawVignette } from './brand.js';
export { renderTimelineFrame, drawCharacterPreview, computeSpots } from './frame.js';
export { NOMINAL_CHARACTER_HEIGHT, createRig } from './rig.js';
