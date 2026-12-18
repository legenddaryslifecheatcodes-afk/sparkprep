// Draws a full cartoon character at a position. Works with any Canvas 2D context.
import type { Character } from '../types.js';
import { INK, clamp, ellipse, rgba } from './draw.js';
import { createRig, type CharacterDrawOptions } from './rig.js';
import {
  drawArms,
  drawBackExtras,
  drawLegs,
  drawLowerGarment,
  drawNeck,
  drawTorsoOutfit,
} from './characterBody.js';
import { drawHead } from './characterHead.js';

export type { CharacterDrawOptions } from './rig.js';

/**
 * Draws one character with feet at (x, y). The whole character, including tall hair
 * and hats, fits in a box about 440 local units tall when scale is 1.
 */
export function drawCharacter(
  ctx: CanvasRenderingContext2D,
  character: Character,
  options: CharacterDrawOptions,
): void {
  const rig = createRig(character, options);
  ctx.save();
  ctx.translate(options.x, options.y);
  ctx.scale(options.scale * (options.flip ? -1 : 1), options.scale);
  if (options.alpha !== undefined) ctx.globalAlpha *= clamp(options.alpha, 0, 1);

  if (options.shadow !== false) {
    const rx = rig.hipHalf * 1.8;
    ellipse(ctx, rig.swayX * 0.35, 2, rx * (1 - rig.jump * 0.012), 13 - rig.jump * 0.25, rgba(INK, 0.18));
  }

  ctx.translate(rig.swayX, -rig.jump);
  drawBackExtras(ctx, rig);
  drawLegs(ctx, rig);
  drawLowerGarment(ctx, rig);
  drawTorsoOutfit(ctx, rig);
  drawArms(ctx, rig);
  drawNeck(ctx, rig);
  drawHead(ctx, rig);
  ctx.restore();
}
