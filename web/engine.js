'use strict';
const Engine=(()=>{
 const types=['Direct','Indirect','Sandwich','Competitive'];
 const blocks={
 sample:['Sample & matrix','S','#d4e9e1',['Reference antigen','Matrix','Other antigens']],
 capture:['Capture antibody','C','#cde5ec',['Reagent ID','Documented target','Source']],
 primary:['Primary antibody','P','#d7e5f2',['Reagent ID','Documented target','Known cross-reactants','Source']],
 detector:['Detection antibody','D','#dadff2',['Reagent ID','Documented target','Known cross-reactants','Source']],
 secondary:['Secondary antibody','2','#eadff2',['Reagent ID','Recognizes primary','Source']],
 competitor:['Competitor','±','#eadff2',['Format description','Reference material','Expected signal direction','Source']],
 block:['Blocking buffer','B','#f2e5cc',['Buffer ID','Source']],
 wash:['Wash buffer','W','#cde8e5',['Buffer ID','Source']],
 timing:['Incubation record','T','#f3e2c9',['Planned minutes','Source minimum minutes','Source maximum minutes','Source']],
 readout:['Detection & substrate','R','#dfe8c9',['Detection mode','Label enzyme','Substrate','Documented compatible enzyme','Source']],
 storage:['Storage & exposure','°','#f0dfd5',['Reagent ID','Measured temperature °C','Documented minimum °C','Documented maximum °C','Source']],
 controls:['Controls & readout','Q','#d9e8d7',['Blank label','Reference control','Readout unit']],
 note:['Method note','N','#e6e6de',['Notes','Source']]};
 const formatParts={Direct:['primary'],Indirect:['primary','secondary'],Sandwich:['capture','detector'],Competitive:['competitor','detector']};
 const required=f=>['sample',...formatParts[f],'block','wash','timing','readout','controls'];
 const uid=()=>globalThis.crypto?.randomUUID?.()||('id'+Date.now().toString(36)+Math.random().toString(36).slice(2));
 const blank=(format='Sandwich')=>({title:'Untitled ELISA',format,nodes:[],edges:[],wells:{},plateImage:'',calc:{},files:[],observed:{},exceptions:{}});
 const node=(kind,x,y)=>({id:uid(),kind,x,y,fields:{}});
 const eq=(a,b)=>String(a||'').trim().toLowerCase()===String(b||'').trim().toLowerCase();
 const list=a=>String(a||'').split(/[,;\n]/).map(x=>x.trim().toLowerCase()).filter(Boolean);
 const issues=p=>{
  const out=[],add=(severity,text,id,field)=>out.push({severity,text,id,field});
  for(const kind of required(p.format))if(!p.nodes.some(n=>n.kind===kind)&&!p.exceptions[kind])add('Missing','Add or account for '+blocks[kind][0].toLowerCase(),kind,'');
  const sample=p.nodes.find(n=>n.kind==='sample')?.fields||{};
  for(const n of p.nodes){const f=n.fields;
   const review=(text,field)=>add('Review',text,n.id,field);
   if(['detector','primary','capture'].includes(n.kind)){
    if(!f['Source']||!f['Documented target'])review('Add reagent specificity evidence','Documented target');
    const overlap=list(f['Known cross-reactants']).filter(a=>list(sample['Other antigens']).includes(a));
    if(overlap.length)review('Documented cross-reactant also listed in sample: '+overlap.join(', '),'Known cross-reactants');
    if(['primary','capture','detector'].includes(n.kind)&&p.format!=='Competitive'&&sample['Reference antigen']&&f['Documented target']&&!eq(f['Documented target'],sample['Reference antigen']))review('Recorded binding target differs from reference antigen','Documented target');
   }
   if(n.kind==='timing'||n.kind==='storage'){
    const k=n.kind==='timing'?['Planned minutes','Source minimum minutes','Source maximum minutes']:['Measured temperature °C','Documented minimum °C','Documented maximum °C'];
    if(k.some(key=>f[key]===undefined||String(f[key]).trim()==='')||!f.Source)review('Supply the measured or planned value and its sourced limits',k.find(key=>!String(f[key]??'').trim())||'Source');
    else{const [x,lo,hi]=k.map(key=>Number(f[key]));if(![x,lo,hi].every(Number.isFinite)||lo>hi)review('Check the recorded numeric bounds',k[1]);else if(x<lo||x>hi)review('Value falls outside the recorded source interval',k[0]);}
   }
   if(n.kind==='readout'&&!eq(f['Detection mode'],'nonenzymatic')){if(!f['Label enzyme']||!f['Documented compatible enzyme']||!f['Substrate']||!f.Source)review('Document substrate and label compatibility','Substrate');else if(!eq(f['Label enzyme'],f['Documented compatible enzyme']))review('Label and substrate documentation name different enzymes','Label enzyme');}
   if(n.kind==='secondary'&&!f['Recognizes primary'])review('Record which primary antibody this secondary recognizes','Recognizes primary');
   if(n.kind==='competitor'&&!f['Format description'])review('Identify the competitive configuration from the method','Format description');
   if(['block','wash'].includes(n.kind)&&!f['Buffer ID'])review('Add the '+blocks[n.kind][0].toLowerCase()+' identity','Buffer ID');
  }
  const missing=Object.entries(p.calc).length?calc(p.calc):null;if(missing?.error)add('Calculation',missing.error,'calc',missing.field);
  return out;
 };
 const wellIds=Array.from({length:96},(_,i)=>'ABCDEFGH'[Math.floor(i/12)]+(i%12+1));
 const calc=c=>{
  const keys=['c1','v1','c2','v2'], scales={ 'µL':1,'mL':1000,'L':1000000,'µg/mL':1,'mg/mL':1000,'ng/mL':0.001,'µM':1,'mM':1000};
  const unit=k=>c[k+'u']||(k[0]==='v'?'µL':'µg/mL');
  const mol=k=>['µM','mM'].includes(unit(k));if(mol('c1')!==mol('c2'))return {error:'Use matching concentration dimensions.',field:'c2u'};
  const unknown=keys.filter(k=>c[k]==null||String(c[k]).trim()==='');if(unknown.length>1)return {error:'Supply one more known value to solve the dilution.',field:unknown[0]};
  const v=Object.fromEntries(keys.map(k=>[k,Number(c[k])*scales[unit(k)]]));
  for(const k of keys.filter(k=>!unknown.includes(k)))if(!Number.isFinite(v[k])||v[k]<=0)return {error:'Enter a positive finite value.',field:k};
  const k=unknown[0];if(!k&&Math.abs(v.c1*v.v1-v.c2*v.v2)>1e-7*Math.max(v.c1*v.v1,v.c2*v.v2))return {error:'The two sides of C₁V₁ = C₂V₂ disagree.',field:'v2'};
  if(k)v[k]={c1:v.c2*v.v2/v.v1,v1:v.c2*v.v2/v.c1,c2:v.c1*v.v1/v.v2,v2:v.c1*v.v1/v.c2}[k];
  if(v.v1>v.v2+1e-9)return {error:'Stock volume exceeds final volume.',field:'v1'};
  return {text:k?k.toUpperCase()+' = '+Number((v[k]/scales[unit(k)]).toPrecision(7))+' '+unit(k):'All four values balance.',diluent:Number((v.v2-v.v1).toPrecision(7))};
 };
 function state(){const p=blank(),id=uid(),b='main';return {schema:1,active:b,branches:{main:{head:id,draft:p,base:null,working:null}},commits:{[id]:{id,at:new Date().toISOString(),message:'Workspace created',plan:structuredClone(p),parent:null}},template:null};}
 return {types,blocks,required,formatParts,blank,node,issues,uid,wellIds,calc,state};
})();
