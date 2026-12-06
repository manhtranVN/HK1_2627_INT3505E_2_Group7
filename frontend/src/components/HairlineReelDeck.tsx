import { useEffect, useRef, useState } from 'react';
import { Button } from '@astryxdesign/core/Button';
import { Play, Square } from 'lucide-react';

interface HairlineFigureDef {
  name: string;
  means: string;
  rules: number[];
  range: [number, number, number];
  tour: Array<[number, number] | null>;
  mount: (
    ctx: { stage: HTMLElement; svg: SVGSVGElement; read: { textContent: string } },
    value: number,
  ) => { set: (v: number) => void; destroy: () => void };
}

interface HLKernel {
  mk: (tag: string, attrs: Record<string, string | number>, parent?: Element) => SVGSVGElement;
  tour: (
    stage: HTMLElement,
    stops: Array<[number, number] | null>,
    onStop?: (i: number) => void,
  ) => { stop: () => void };
  LAP: Array<[number, number] | null>;
}

declare global {
  interface Window {
    HL?: HLKernel;
    hairline?: (fig: HairlineFigureDef) => void;
    __MNP_REEL_DECK__?: HairlineFigureDef;
  }
}

let vendorLoadPromise: Promise<HairlineFigureDef> | null = null;

function loadScriptOnce(src: string): Promise<void> {
  return new Promise((resolve, reject) => {
    const existing = document.querySelector(`script[src="${src}"]`);
    if (existing) {
      resolve();
      return;
    }
    const script = document.createElement('script');
    script.src = src;
    script.async = false;
    script.onload = () => resolve();
    script.onerror = () => reject(new Error(`Failed to load ${src}`));
    document.head.appendChild(script);
  });
}

function loadReelDeckVendor(): Promise<HairlineFigureDef> {
  if (window.__MNP_REEL_DECK__) {
    return Promise.resolve(window.__MNP_REEL_DECK__);
  }
  if (!vendorLoadPromise) {
    vendorLoadPromise = (async () => {
      await loadScriptOnce('/vendor/hairline-kernel.js');
      let captured: HairlineFigureDef | null = null;
      window.hairline = (def) => {
        captured = def;
        window.__MNP_REEL_DECK__ = def;
      };
      await loadScriptOnce('/vendor/reel-deck.js');
      if (!captured) {
        throw new Error('Hairline reel-deck module did not register.');
      }
      return captured;
    })();
  }
  return vendorLoadPromise;
}

export function HairlineReelDeck({ title = 'Archival reel deck' }: { title?: string }) {
  const stageRef = useRef<HTMLDivElement | null>(null);
  const figureRef = useRef<HairlineFigureDef | null>(null);
  const tourRef = useRef<{ stop: () => void } | null>(null);
  const [readout, setReadout] = useState('rest');
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    let disposed = false;
    let instance: { destroy: () => void } | null = null;

    void loadReelDeckVendor()
      .then((figure) => {
        if (disposed || !stageRef.current || !window.HL) {
          return;
        }
        figureRef.current = figure;
        const stage = stageRef.current;
        stage.replaceChildren();
        stage.setAttribute('data-hairline', figure.name);
        const svg = window.HL.mk(
          'svg',
          { viewBox: '0 0 400 320', class: 'mnp-hairline-svg', 'aria-hidden': 'true' },
          stage,
        );
        let text = 'rest';
        const read = {
          get textContent() {
            return text;
          },
          set textContent(next: string) {
            text = next || 'rest';
            setReadout(text);
          },
        };
        instance = figure.mount({ stage, svg, read }, figure.range[1]);
      })
      .catch(() => {
        setReadout('unavailable');
      });

    return () => {
      disposed = true;
      tourRef.current?.stop();
      tourRef.current = null;
      instance?.destroy();
    };
  }, []);

  const toggleTour = () => {
    if (!stageRef.current || !window.HL || !figureRef.current) {
      return;
    }
    if (playing) {
      tourRef.current?.stop();
      tourRef.current = null;
      setPlaying(false);
      return;
    }
    setPlaying(true);
    tourRef.current = window.HL.tour(
      stageRef.current,
      figureRef.current.tour || window.HL.LAP,
      (idx) => {
        const stops = figureRef.current?.tour || [];
        if (idx >= stops.length - 1) {
          setPlaying(false);
        }
      },
    );
  };

  return (
    <figure className="mnp-hairline-figure">
      <div
        ref={stageRef}
        className="mnp-hairline-stage"
        role="img"
        aria-label="Eight archival film reels resting in an isometric screening tray"
      />
      <figcaption className="mnp-hairline-caption">
        <div>
          <span className="mnp-label">{title}</span>
          {' '}
          <span className="mnp-hairline-readout" aria-live="polite">
            {readout}
          </span>
        </div>
        <Button
          label={playing ? 'Stop tour' : 'Play tour'}
          variant="secondary"
          size="sm"
          icon={playing ? <Square size={14} strokeWidth={1.5} /> : <Play size={14} strokeWidth={1.5} />}
          onClick={toggleTour}
        />
      </figcaption>
    </figure>
  );
}
