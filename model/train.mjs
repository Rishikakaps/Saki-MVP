import fs from "node:fs";
const examples={
  "specificity": [
    "binding antibody target specificity",
    "cross reactivity in the sample matrix",
    "off target detection antibody binding",
    "cross reactants and interferent documentation",
    "reference antigen and capture selectivity"
  ],
  "chemistry": [
    "substrate and enzyme compatibility",
    "label enzyme detection mode",
    "chromogenic substrate signal chemistry",
    "readout reagent and reporter label",
    "enzyme substrate documentation"
  ],
  "environment": [
    "storage temperature exposure",
    "stability and measured temperature",
    "reagent heat sensitivity",
    "storage interval and transport evidence",
    "thermal stability of reagent"
  ],
  "timing": [
    "incubation time interval",
    "duration of incubation",
    "timing window and endpoint",
    "incubation minimum maximum",
    "planned duration in minutes"
  ],
  "controls": [
    "blocking buffer and wash controls",
    "reference control and blank layout",
    "background control in immunoassay",
    "wash buffer and blocking",
    "calibration standards and replicates"
  ]
};
function train(examples){
  const tokens = text => text.toLowerCase().match(/[a-z]+/g) || [];
  const vocabulary = [...new Set(Object.values(examples).flat().flatMap(tokens))].sort();
  return Object.fromEntries(Object.entries(examples).map(([label,documents])=>{
    const words=documents.flatMap(tokens);
    const counts=new Map();
    for(const word of words) counts.set(word,(counts.get(word)||0)+1);
    return [label,Object.fromEntries(vocabulary.map(word=>[word,Math.log((1+(counts.get(word)||0))/(words.length+vocabulary.length))]))];
  }));
}
const scorer="function evidenceVector(text){const tokens=text.toLowerCase().match(/[a-z]+/g)||[];const scores=Object.values(SAKI_WEIGHTS).map(w=>tokens.reduce((s,t)=>s+(Object.hasOwn(w,t)?w[t]:0),0));const peak=Math.max(...scores),e=scores.map(x=>Math.exp(x-peak)),total=e.reduce((a,b)=>a+b,0);return e.map(x=>x/total)}\nfunction rankEvidence(query,passage){const a=evidenceVector(query),b=evidenceVector(passage);return a.reduce((s,x,i)=>s+x*b[i],0)}";
const output="const SAKI_WEIGHTS="+JSON.stringify(train(examples))+";\n"+scorer+"\n";
fs.writeFileSync(new URL("../web/model.js",import.meta.url),output);
