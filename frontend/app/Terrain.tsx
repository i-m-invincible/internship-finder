// A decorative bundle of branching paths. No plotted quantities.
const paths = [
 'M4 105 C102 104 106 41 192 54 S289 144 378 95 S468 11 559 22',
 'M9 99 C109 99 110 31 192 54 S309 119 378 95 S473 2 556 35',
 'M4 105 C105 113 118 58 192 54 S299 8 366 45 S465 131 556 81',
 'M9 111 C100 122 132 72 192 54 S297 -2 366 45 S469 122 548 92',
 'M34 117 C151 119 128 91 235 88 S300 22 366 45 S450 95 556 81',
 'M4 105 C120 103 127 86 235 88 S308 79 366 45 S490 17 559 22',
 'M70 73 C133 44 174 89 235 88 S329 124 378 95 S488 46 548 59',
 'M4 105 C139 117 136 58 235 88 S301 142 378 95 S480 43 556 81',
];
const nodes = [[70,73],[127,67],[192,54],[235,88],[366,45],[378,95],[472,29],[548,59]];
export function Terrain(){
 return <svg className="network" viewBox="0 0 566 140" aria-hidden="true" fill="none">
   <defs><linearGradient id="thread"><stop stopColor="#173e36" stopOpacity="0"/>
     <stop offset=".32" stopColor="#245347"/><stop offset=".75" stopColor="#245347"/>
     <stop offset="1" stopColor="#173e36" stopOpacity="0"/></linearGradient></defs>
   {paths.map((d,i)=><path key={d} d={d} pathLength="1" stroke="url(#thread)" strokeWidth={i%3===0?1.45:0.9} opacity={i%3===0?.87:.42}/>)}
   {nodes.map(([x,y],i)=><g key={x} transform={`translate(${x} ${y})`}>
     {(i===2||i===4)&&<circle r="12" stroke="#b9c7bc"/>}
     <circle r={i===2||i===4?6:3.5} stroke="#173e36" strokeWidth="1.4" fill={i===4||i===2?'#b9d77d':i%2?'#173e36':'#f5f6f3'}/>
   </g>)}
 </svg>;
}
