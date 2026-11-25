// Isometric terrain cross-section, projected from a fixed elevation field.
const width = 49;
const depth = 26;
function project(x: number, z: number) {
  const peak = (cx: number, cz: number, rx: number, rz: number, h: number) =>
    h * Math.exp(-(((x-cx)/rx)**2 + ((z-cz)/rz)**2));
  const high = peak(23,12,8,7,67) + peak(32,13,5,8,48) + peak(12,7,6,5,26);
  const noise = Math.sin(x*1.63+z*.72)*.06 + Math.cos(z*1.12-x*.59)*.10;
  return [20+x*6.1+z*4.2, 90+z*1.83-x*.43-high*(1+noise)].map(n=>n.toFixed(1)).join(",");
}
const paths = [
  ...Array.from({length:depth},(_,z)=>Array.from({length:width},(_,x)=>project(x,z)).join(" ")),
  ...Array.from({length:width},(_,x)=>Array.from({length:depth},(_,z)=>project(x,z)).join(" ")),
];
export function Terrain() {
  return <svg className="terrain" viewBox="0 0 440 149" aria-hidden="true" preserveAspectRatio="xMidYMid meet">
    <defs><linearGradient id="ridge" x1="0" x2="0.98" y1="1" y2=".1" gradientUnits="objectBoundingBox">
      <stop stopColor="#28454a"/><stop offset=".34" stopColor="#3a9e91"/><stop offset=".65" stopColor="#cfdb55"/><stop offset="1" stopColor="#63743f"/>
    </linearGradient></defs>
    <g fill="none" stroke="url(#ridge)" strokeWidth=".74">{paths.map((points,i)=><polyline key={i} points={points}/>)}</g>
    <g stroke="#c0d85b" fill="none" strokeWidth="1"><path d="M151 14h10m-5 -5v10m174 27h8m-4 -4v8M67 110h8m-4 -4v8"/></g>
  </svg>;
}
