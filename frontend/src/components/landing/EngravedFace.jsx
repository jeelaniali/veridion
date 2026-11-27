// <EngravedFace/>: one canvas renderer for both the procedural portrait and the Live Mirror.
// It owns the canvas, the buffers and the single animation loop. Timelines outside it
// (the hero intro, the scan) only write numbers into `state`; the loop reads them.
import { forwardRef, useEffect, useImperativeHandle, useRef } from 'react';
import {
  GRID,
  LINE,
  drawEngraving,
  faceAt,
  faceFrame,
  liftFor,
  makeBuffers,
  sampleField,
  shade,
  tintBand,
} from './engraving.js';

const INK = '#12202B';
const BEAM_TINT = 'rgba(13, 110, 122, 0.92)';
const FRAME_BUDGET_MS = 22;

function initialState(reducedMotion) {
  return {
    beam: reducedMotion ? 2 : -0.15, // beam centre, as a share of canvas height
    beamOn: 0, // beam visibility 0..1
    liftAll: reducedMotion ? 1 : 0, // 1 = every line lifted regardless of the beam
    drift: reducedMotion ? 0 : 1, // flat-line drift strength before the scan
    idle: 0, // breathing, parallax, push
    live: 0, // blend from procedural (0) to live (1)
  };
}

const EngravedFace = forwardRef(function EngravedFace(
  { heightSource = 'procedural', reducedMotion = false, quality = 'high', label, beamRef, liveRef, onLayout, onQualityChange, onPhaseChange },
  ref,
) {
  const canvasRef = useRef(null);
  const stateRef = useRef(initialState(reducedMotion));
  const api = useRef({});
  const props = useRef({});
  props.current = { heightSource, reducedMotion, onLayout, onQualityChange, onPhaseChange };

  useImperativeHandle(ref, () => ({
    state: stateRef.current,
    canvas: () => canvasRef.current,
    invalidate: () => api.current.invalidate?.(),
    snapshot: (caption) => api.current.snapshot?.(caption),
    framePx: () => api.current.frame,
  }));

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas.getContext('2d');
    const S = stateRef.current;
    let w = 0;
    let h = 0;
    let dpr = 1;
    let narrow = false;
    let q = quality;
    let proc = null;
    let live = null;
    let draw = null;
    let frame = null;
    let beamOffset = 0;
    let liveVersion = -1;
    let raf = 0;
    let visible = true;
    let tabVisible = !document.hidden;
    let dirty = true;
    let last = 0;
    let slowFrames = 0;
    let lastSig = '';
    const pointer = { x: -9999, y: -9999, nx: 0, ny: 0, sx: 0, sy: 0, active: false };
    const P = { x: 0, y: 0 };
    const finePointer = window.matchMedia('(pointer: fine)').matches;

    function gridFor() {
      if (q === 'low') return narrow ? { rows: 52, cols: 84 } : GRID.low;
      return narrow ? GRID.mobile : GRID.desktop;
    }

    function layout() {
      const rect = canvas.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      dpr = Math.min(2, window.devicePixelRatio || 1);
      w = rect.width;
      h = rect.height;
      narrow = w < 640;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      const g = gridFor();
      proc = makeBuffers(g.rows, g.cols);
      live = makeBuffers(g.rows, g.cols);
      draw = makeBuffers(g.rows, g.cols);
      frame = faceFrame(w, h, narrow);
      const beamParent = beamRef?.current?.parentElement;
      beamOffset = beamParent ? rect.top - beamParent.getBoundingClientRect().top : 0;
      api.current.frame = { ...frame, w, h };
      sampleField(faceAt, g.rows, g.cols, w, h, frame, proc.H, proc.T);
      liveVersion = -1;
      dirty = true;
      props.current.onLayout?.({ ...frame, w, h, narrow });
    }

    // Samples the camera pipeline's 160x120 depth/tone maps onto the grid.
    function sampleLive() {
      const src = liveRef?.current;
      if (!src || src.version === liveVersion) return false;
      liveVersion = src.version;
      const { rows, cols, H, T } = live;
      const regionH = frame.scale * 2.15;
      const regionW = regionH * (src.w / src.h);
      const x0 = frame.cx - regionW / 2;
      const y0 = frame.cy - regionH * 0.5 + frame.scale * 0.05;
      const spacing = h / rows;
      for (let r = 0; r < rows; r++) {
        const y = (r + 0.5) * spacing;
        const sy = ((y - y0) / regionH) * (src.h - 1);
        for (let c = 0; c < cols; c++) {
          const i = r * cols + c;
          const x = (c / (cols - 1)) * w;
          const sx = ((x - x0) / regionW) * (src.w - 1);
          if (sx < 0 || sy < 0 || sx > src.w - 1 || sy > src.h - 1) {
            H[i] = 0;
            T[i] = 0;
            continue;
          }
          const ix = sx | 0;
          const iy = sy | 0;
          const fx = sx - ix;
          const fy = sy - iy;
          const j = iy * src.w + ix;
          const jx = ix < src.w - 1 ? 1 : 0;
          const jy = iy < src.h - 1 ? src.w : 0;
          const bl = (a) => (a[j] * (1 - fx) + a[j + jx] * fx) * (1 - fy) + (a[j + jy] * (1 - fx) + a[j + jy + jx] * fx) * fy;
          H[i] = bl(src.depth) * 0.78;
          T[i] = bl(src.tone);
        }
      }
      shade(rows, cols, H, T, w / cols);
      return true;
    }

    function blend() {
      const k = S.live;
      const n = draw.H.length;
      if (k <= 0) {
        draw.H.set(proc.H);
        draw.T.set(proc.T);
        return;
      }
      if (k >= 1) {
        draw.H.set(live.H);
        draw.T.set(live.T);
        return;
      }
      for (let i = 0; i < n; i++) {
        draw.H[i] = proc.H[i] + (live.H[i] - proc.H[i]) * k;
        draw.T[i] = proc.T[i] + (live.T[i] - proc.T[i]) * k;
      }
    }

    function render(now) {
      const t = now / 1000;
      const rm = props.current.reducedMotion;
      blend();
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);
      const { rows, cols } = draw;
      const spacing = h / rows;
      const beamY = S.beam * h;
      const idle = rm ? 0 : S.idle;
      const breath = 1 + Math.sin((t * Math.PI * 2) / LINE.breathPeriod) * LINE.breath * idle;
      const amp = h * LINE.amplitudeOfHeight * (narrow ? 0.8 : 1) * breath;
      // ease the pointer toward its target for a soft parallax
      pointer.sx += (pointer.nx - pointer.sx) * 0.08;
      pointer.sy += (pointer.ny - pointer.sy) * 0.08;
      const par = finePointer && !rm ? idle : 0;
      const drift = rm ? 0 : S.drift;
      const pushOn = par > 0 && pointer.active;
      const R2 = LINE.pushRadius * LINE.pushRadius;
      drawEngraving(ctx, {
        ...draw,
        w,
        h,
        amp,
        ink: INK,
        P,
        lift: (r, baseY) => Math.max(S.liftAll, liftFor(baseY, beamY, spacing)),
        point: (r, c, p, depth, baseY) => {
          if (drift > 0) p.y += Math.sin(p.x * 0.012 + t * 0.9 + r * 0.45) * 1.6 * drift;
          if (par > 0) {
            p.x += depth * pointer.sx * LINE.parallaxShift * amp * 0.5 * par;
            p.y += depth * pointer.sy * LINE.parallaxShift * amp * 0.25 * par;
          }
          if (pushOn) {
            const dx = p.x - pointer.x;
            const dy = baseY - pointer.y;
            const d2 = dx * dx + dy * dy;
            if (d2 < R2 * 4) p.y += (dy >= 0 ? 1 : -1) * LINE.pushStrength * Math.exp(-d2 / R2) * par;
          }
        },
      });
      if (S.beamOn > 0.01) {
        const band = Math.max(18, h * 0.05);
        tintBand(ctx, w, beamY - band, beamY + band * 0.25, BEAM_TINT.replace('0.92', String(0.92 * S.beamOn)));
      }
      const beamEl = beamRef?.current;
      if (beamEl && S.beamOn > 0.001) {
        const parent = beamEl.parentElement;
        if (parent) beamOffset = canvas.getBoundingClientRect().top - parent.getBoundingClientRect().top;
        beamEl.style.transform = `translate3d(0, ${(beamY + beamOffset).toFixed(1)}px, 0)`;
        beamEl.style.opacity = String(S.beamOn);
      } else if (beamEl) beamEl.style.opacity = '0';
    }

    function sig() {
      return `${S.beam.toFixed(4)}|${S.beamOn.toFixed(3)}|${S.liftAll.toFixed(3)}|${S.drift.toFixed(3)}|${S.idle.toFixed(3)}|${S.live.toFixed(3)}`;
    }

    function loop(now) {
      raf = 0;
      if (!visible || !tabVisible || !draw) return;
      const dt = last ? now - last : 16;
      last = now;
      if (dt < 100 && q === 'high') {
        slowFrames = dt > FRAME_BUDGET_MS ? slowFrames + 1 : Math.max(0, slowFrames - 2);
        if (slowFrames >= 60) {
          q = 'low';
          layout();
          props.current.onQualityChange?.('low');
        }
      }
      const liveChanged = S.live > 0 && sampleLive();
      const s = sig();
      const animating = !props.current.reducedMotion && (S.idle > 0 || S.drift > 0);
      if (dirty || liveChanged || animating || s !== lastSig) {
        render(now);
        lastSig = s;
        dirty = false;
      }
      raf = requestAnimationFrame(loop);
    }

    function kick() {
      if (!raf && visible && tabVisible) {
        last = 0;
        raf = requestAnimationFrame(loop);
      }
    }

    api.current.invalidate = () => {
      dirty = true;
      kick();
    };

    api.current.snapshot = (caption) =>
      new Promise((resolve) => {
        const out = document.createElement('canvas');
        out.width = canvas.width;
        out.height = canvas.height;
        const o = out.getContext('2d');
        o.fillStyle = '#EEF2F3';
        o.fillRect(0, 0, out.width, out.height);
        o.drawImage(canvas, 0, 0);
        if (caption) {
          o.fillStyle = INK;
          o.font = `${Math.round(13 * dpr)}px "Atkinson Hyperlegible", sans-serif`;
          o.fillText(caption, 20 * dpr, out.height - 20 * dpr);
        }
        out.toBlob((b) => resolve(b), 'image/png');
      });

    const ro = new ResizeObserver(() => {
      layout();
      kick();
    });
    ro.observe(canvas);
    const io = new IntersectionObserver(([e]) => {
      visible = e.isIntersecting;
      if (visible) kick();
    });
    io.observe(canvas);
    const onVis = () => {
      tabVisible = !document.hidden;
      if (tabVisible) kick();
    };
    document.addEventListener('visibilitychange', onVis);
    const onMove = (e) => {
      const rect = canvas.getBoundingClientRect();
      pointer.x = e.clientX - rect.left;
      pointer.y = e.clientY - rect.top;
      pointer.nx = Math.max(-1, Math.min(1, (pointer.x - w / 2) / (w / 2)));
      pointer.ny = Math.max(-1, Math.min(1, (pointer.y - h / 2) / (h / 2)));
      pointer.active = pointer.y > -40 && pointer.y < h + 40;
    };
    const onLeave = () => {
      pointer.active = false;
      pointer.nx = 0;
      pointer.ny = 0;
    };
    if (finePointer) {
      window.addEventListener('pointermove', onMove, { passive: true });
      document.addEventListener('pointerleave', onLeave);
    }
    layout();
    kick();
    return () => {
      cancelAnimationFrame(raf);
      raf = 0;
      ro.disconnect();
      io.disconnect();
      document.removeEventListener('visibilitychange', onVis);
      window.removeEventListener('pointermove', onMove);
      document.removeEventListener('pointerleave', onLeave);
    };
    // The renderer is set up once; props are read through refs.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    api.current.invalidate?.();
  }, [heightSource, reducedMotion]);

  return <canvas ref={canvasRef} className="engraved-canvas" role="img" aria-label={label} />;
});

export default EngravedFace;
