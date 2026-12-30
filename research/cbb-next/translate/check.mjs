import fs from 'fs'; import {translate} from './translate.mjs';
const d=JSON.parse(fs.readFileSync('translate.json')), t=JSON.parse(fs.readFileSync(process.argv[2])); let worst=0,w='';
for(const p of t.p){const o=translate(d,p,{league:t.L}); for(const s in p.want) p.want[s].forEach((v,i)=>{const e=Math.abs(v-o[s][i]); if(!(e<=worst)){worst=e;w=s}})}
console.log(t.p.length,'men, every stat: largest gap',worst.toFixed(4),w); if(!(worst<.05)) process.exit(1);
