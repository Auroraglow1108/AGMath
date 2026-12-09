import { useEffect, useRef } from "react";

export function ShelfArt() {
  const chart = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = chart.current;
    const ctx = canvas?.getContext("2d");
    if (!ctx) return;
    ctx.scale(2, 2);
    const w = 234, h = 147;
    ctx.lineWidth = 1;
    ctx.strokeStyle = "#738eb83b";
    for (let x = 10; x < w; x += 18) {
      ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke();
    }
    for (let y = 12; y < h; y += 18) {
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
    }
    ctx.strokeStyle = "#a4baf099";
    ctx.beginPath(); ctx.moveTo(65, 0); ctx.lineTo(65, h); ctx.moveTo(0, 84); ctx.lineTo(w, 84); ctx.stroke();
    ctx.beginPath();
    for (let x = 0; x <= w; x++) {
      const y = 83 - 41 * Math.sin((x - 62) / 36) - (x - 93) * .21;
      if (!x) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    }
    ctx.lineWidth = 2.4;
    ctx.strokeStyle = "#b2d7ff";
    ctx.stroke();
    ctx.fillStyle = "#e3edff";
    for (const [x, y] of [[65,85], [117,37], [183,74]]) {
      ctx.beginPath(); ctx.arc(x, y, 2.7, 0, Math.PI * 2); ctx.fill();
    }
  }, []);
  return <div className="shelf-art" aria-hidden="true">
    <div className="shelf-orbit"/>
    <div className="art-sheet art-sheet-back"/>
    <div className="art-sheet art-sheet-middle"/>
    <div className="art-sheet art-sheet-front">
      <span className="sheet-formula">lim <i>f</i>(<i>x</i>)</span>
      <canvas ref={chart} width={468} height={294}/>
      <span className="sheet-baseline"/>
    </div>
  </div>;
}
