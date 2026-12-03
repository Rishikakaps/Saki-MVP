import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {webcrypto} from 'node:crypto';
const context=vm.createContext({crypto:webcrypto});
for(const file of ['engine','model'])vm.runInContext(fs.readFileSync(new URL('../web/'+file+'.js',import.meta.url),'utf8'),context);
function runChecks(E,rank,check){
const c={c1:'10',v1:'2',v2:'20'};
check(E.calc(c).text.includes('1 µg/mL'),'forward dilution');
check(E.calc({c2:'1',v1:'2',v2:'20'}).text.includes('10 µg/mL'),'backward concentration');
check(E.calc({c1:2,c2:1,v2:2,v2u:'mL',v1u:'µL'}).text.includes('1000'),'volume conversion');
check(!!E.calc({c1:1}).error,'missing quantities');
check(!!E.calc({c1:1,c1u:'mM',c2:2,v2:1}).error,'unit mismatch');
for(const format of E.types){const p=E.blank(format);const missing=E.issues(p);check(missing.some(i=>i.id==='wash')&&missing.some(i=>i.id==='block'),'wash and blocking checks for '+format);check(E.formatParts[format].every(k=>missing.some(i=>i.id===k)),'format-specific inputs for '+format)}
const p=E.blank(),n=E.node('storage',0,0);p.nodes=[n];n.fields={'Measured temperature °C':'30','Documented minimum °C':'5','Documented maximum °C':'20',Source:'synthetic test record'};
check(E.issues(p).some(i=>i.text.includes('outside')),'recorded exposure against documented interval');
const sample=E.node('sample',0,0),det=E.node('detector',0,0);sample.fields['Other antigens']='reference B';det.fields['Known cross-reactants']='reference B';p.nodes=[sample,det];check(E.issues(p).some(i=>i.text.includes('cross-reactant')),'documented overlap');
check(rank('temperature storage','heat temperature storage')>rank('temperature storage','binding antibody specificity'),'ranker smoke check');
}
runChecks(vm.runInContext('Engine',context),vm.runInContext('rankEvidence',context),(ok,label)=>assert.ok(ok,label));
console.log('Format, calculation, review and synthetic ranking checks passed');
