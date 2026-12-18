import { useEffect, useRef, useState } from 'react';
import type { Character, Emotion, Gesture } from '../../shared/types.js';
import { drawCharacterPreview } from '../../shared/render/frame.js';

interface CharacterCanvasProps {
  character: Character;
  className?: string;
  animate?: boolean;
  size?: number;
  gesture?: Gesture;
  emotion?: Emotion;
  talking?: boolean;
}

/** Draws a character with the same cartoon engine used in the final video. */
export function CharacterCanvas({
  character,
  className = 'h-full w-full',
  animate = false,
  size = 420,
  gesture = 'wave',
  emotion = 'happy',
  talking = true,
}: CharacterCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [fontsReady, setFontsReady] = useState(false);

  useEffect(() => {
    let alive = true;
    document.fonts?.ready.then(() => {
      if (alive) setFontsReady(true);
    });
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const draw = (time: number) => {
      drawCharacterPreview(ctx as unknown as CanvasRenderingContext2D, character, size, size, time, {
        gesture: animate ? gesture : 'none',
        emotion,
        talking: animate ? talking : false,
      });
    };
    if (!animate) {
      draw(1.1);
      return;
    }
    let raf = 0;
    const start = performance.now();
    const loop = (now: number) => {
      draw((now - start) / 1000);
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [character, animate, fontsReady, size, gesture, emotion, talking]);

  return (
    <canvas
      ref={canvasRef}
      width={size}
      height={size}
      className={className}
      role="img"
      aria-label={`${character.name} the ${character.traits.species}`}
    />
  );
}
