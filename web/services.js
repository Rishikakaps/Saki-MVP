async function xlsxParts(file){
  const data=new Uint8Array(await file.arrayBuffer()),view=new DataView(data.buffer);
  const u16=i=>view.getUint16(i,true),u32=i=>view.getUint32(i,true),decode=b=>new TextDecoder().decode(b);
  let end=data.length-22;while(end>=Math.max(0,data.length-65557)&&u32(end)!==0x06054b50)end--;
  if(end<0||u32(end)!==0x06054b50)throw Error('Invalid XLSX archive');
  let pos=u32(end+16),total=0;const entries=new Map();
  for(let i=0;i<u16(end+10);i++){
    if(u32(pos)!==0x02014b50)throw Error('Invalid ZIP directory');
    const name=decode(data.slice(pos+46,pos+46+u16(pos+28)));total+=u32(pos+24);
    if(total>30_000_000)throw Error('Expanded workbook exceeds 30 MB');
    entries.set(name,{size:u32(pos+20),raw:u32(pos+24),method:u16(pos+10),offset:u32(pos+42)});
    pos+=46+u16(pos+28)+u16(pos+30)+u16(pos+32);
  }
  async function xml(name){
    const r=entries.get(name);if(!r)return null;const start=r.offset+30+u16(r.offset+26)+u16(r.offset+28);
    let bytes=data.slice(start,start+r.size);
    if(r.method===8){const reader=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader(),chunks=[];let count=0;
      for(;;){const {done,value}=await reader.read();if(done)break;count+=value.length;if(count>r.raw||count>30_000_000){await reader.cancel();throw Error('Invalid expansion size')}chunks.push(value)}bytes=new Uint8Array(await new Blob(chunks).arrayBuffer())}
    else if(r.method!==0)throw Error('Unsupported Excel compression');
    const doc=new DOMParser().parseFromString(decode(bytes),'application/xml');if(doc.getElementsByTagName('parsererror').length)throw Error('Invalid Excel XML');return doc;
  }
  const all=(root,n)=>Array.from(root?.getElementsByTagNameNS('*',n)||[]);
  const book=await xml('xl/workbook.xml'),rels=await xml('xl/_rels/workbook.xml.rels'),strings=all(await xml('xl/sharedStrings.xml'),'si').map(si=>all(si,'t').map(t=>t.textContent).join(''));
  const targets=Object.fromEntries(all(rels,'Relationship').map(r=>[r.getAttribute('Id'),r.getAttribute('Target')]));
  const out=[];for(const sheet of all(book,'sheet')){
    if(out.length>=20)throw Error('Maximum 20 sheets');const rel=targets[sheet.getAttribute('r:id')];
    if(!rel||rel.includes('..'))continue;const doc=await xml(rel.startsWith('/')?rel.slice(1):'xl/'+rel),rows=[];
    for(const row of all(doc,'row')){if(rows.length>=2000)throw Error('Maximum 2000 rows per sheet');const values=[];
      for(const c of all(row,'c')){const addr=c.getAttribute('r')?.match(/^[A-Z]+/);if(!addr)continue;const col=[...addr[0]].reduce((s,t)=>s*26+t.charCodeAt(0)-64,0)-1;if(col>=96)throw Error('Maximum 96 columns');const type=c.getAttribute('t'),raw=all(c,'v')[0]?.textContent??'';values[col]=type==='s'?(strings[+raw]||''):type==='inlineStr'?all(c,'t').map(t=>t.textContent).join(''):raw}rows.push(values)}
    out.push({source:file.name+' / '+sheet.getAttribute('name'),rows});
  }return out;
}
'use strict';
let queryTimer,epoch=0,papers=[],searchStatus='Waiting for literature search',candidate,dirty=false,busy=false,blocked=false,pushTimer;
const paperCache = new Map();
const CACHE_MS = 300000;
let shownFormat = '';
function displayEvidence() {
  const container = $('results');
  if (!container) return;
  const scholar = 'https://scholar.google.com/scholar?q=' + encodeURIComponent(plan().format + ' ELISA immunoassay validation');
  container.innerHTML = '<p>' + h(searchStatus) + '</p>' + papers.map(p =>
    '<p><a target="_blank" rel="noreferrer" href="' + h(p.url) + '">' + h(p.title) +
    '</a><br><small>' + h(p.provider + ' · ' + p.access) + '</small></p>').join('') +
    '<p><a href="' + h(scholar) + '" target="_blank" rel="noreferrer">Continue this search in Google Scholar ↗</a></p>';
}
async function loadPapers(format) {
  // Coalesce edits and requests across branches. Only the format leaves the device.
  const cached = paperCache.get(format);
  if (cached && Date.now() < cached.expires) return cached.value;
  const value = (async () => {
    if (location.protocol !== 'file:' && !location.hostname.endsWith('.github.io')) {
      try {
        const data = await api('literature/' + encodeURIComponent(format));
        const sources = data.sources.filter(s => s.refreshed);
        if (sources.length) {
          const notes = data.sources.map(s => s.provider + (s.failed ? ' (refresh failed)' : ''));
          const stamp = Math.min(...sources.map(s => Date.parse(s.refreshed)));
          return {records: sources.flatMap(s => s.records.map(r => ({...r, provider: s.provider}))),
            status: notes.join(' + ') + ' · oldest source update ' + new Date(stamp).toLocaleString()};
        }
      } catch { /* The static build and a starting worker use direct discovery. */ }
    }
    const query = '"ELISA" AND "' + format + '" AND (immunoassay OR validation)';
    const res = await fetch('https://www.ebi.ac.uk/europepmc/webservices/rest/search?format=json&pageSize=12&resultType=core&query=' + encodeURIComponent(query), {signal: AbortSignal.timeout(9000)});
    if (!res.ok) throw Error('Search unavailable');
    const data = await res.json();
    return {status: 'Europe PMC · ' + new Date().toLocaleTimeString(), records: data.resultList.result.map(x => ({
      title: x.title, abstract: x.abstractText || '', provider: 'Europe PMC',
      access: x.isOpenAccess === 'Y' ? 'Open access' : 'Check publisher access',
      url: 'https://europepmc.org/article/' + encodeURIComponent(x.source) + '/' + encodeURIComponent(x.id)}))};
  })();
  paperCache.set(format, {expires: Date.now() + CACHE_MS, value});
  try {return await value} catch (err) {paperCache.delete(format); throw err}
}
function monitor() {
  clearTimeout(queryTimer);
  const gen = ++epoch, format = plan().format;
  if (shownFormat !== format) {
    shownFormat = format; papers = []; searchStatus = 'Checking literature'; displayEvidence();
  }
  queryTimer = setTimeout(async () => {
    try {
      const result = await loadPapers(format);
      if (gen !== epoch) return;
      const terms = E.issues(plan()).map(i => i.text).join(' ') || 'controls and calibration';
      papers = result.records.map(p => ({...p, score: rankEvidence(terms, p.title + ' ' + p.abstract)}))
        .sort((a, b) => b.score - a.score).slice(0, 8);
      searchStatus = result.status + (papers.length ? ' · review applicability before citing' : ' · no matching records returned');
    } catch {
      if (gen !== epoch) return;
      papers = [{title:'Assay Guidance Manual — Immunoassay Methods', url:'https://www.ncbi.nlm.nih.gov/books/NBK92434/', provider:'NCBI Bookshelf', access:'Reference handbook'}];
      searchStatus = 'Live search unavailable. Showing the reference handbook.';
    }
    displayEvidence();
  }, 900);
}
setInterval(()=>{if(!document.hidden)monitor()},300000);
async function api(path,method='GET',body){const token=sessionStorage.getItem('saki-token');const res=await fetch('/api/'+path,{method,headers:{...(token?{Authorization:'Bearer '+token}:{}),...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined});let data;try{data=await res.json()}catch{throw Error('Open the full-stack service to use shared accounts and document processing.')}if(!res.ok){const err=Error(typeof data.detail==='string'?data.detail:'Service unavailable');err.code=res.status;throw err}return data}
function queueSync(){dirty=true;clearTimeout(pushTimer);pushTimer=setTimeout(push,600)}
async function push(){if(busy||blocked||!space||!dirty)return;busy=true;dirty=false;const id=space;try{const r=await api('spaces/'+id,'PUT',{state,revision,reason:state.audit?.at(-1)?.reason||'Edited workspace'});if(id===space){revision=r.revision;$('sync').textContent='Synced · '+revision}}
catch(err){dirty=true;blocked=err.code===409||err.code===403;$('sync').textContent=blocked?'Conflict · local draft retained':'Sync pending';notify(err.message)}finally{busy=false;if(dirty&&!blocked&&space)setTimeout(push,4000)}}
async function useSpace(data){space=data.id;owner=data.owner;revision=data.revision;state=data.state;active=state.branches[active]?active:'main';dirty=false;blocked=false;selected='';$('sync').textContent='Synced · '+revision;draw();monitor()}
async function pull(){if(!space||dirty||busy||blocked||document.hidden||$('modal').open||['INPUT','TEXTAREA','SELECT'].includes(document.activeElement?.tagName))return;const id=space,rev=revision;try{const data=await api('spaces/'+id);if(space===id&&revision===rev&&!dirty&&!busy&&data.revision>rev)await useSpace(data)}catch{$('sync').textContent='Offline · local draft retained'}}
setInterval(pull,8000);document.addEventListener('visibilitychange',pull);
async function account(){if(!identity){modal('<h2>Email sync</h2>'+input('Email address','','auth','email')+button('send','Send code')+input('One-time code','','auth','code')+button('verify','Sign in'));return}
 const list=await api('spaces');modal('<h2>Workspaces</h2><p>'+h(identity)+'</p>'+list.spaces.map(s=>'<div class="panel">'+h(s.id)+' '+button('openSpace','Open',s.id)+'</div>').join('')+button('share','Create shared copy of this board')+(identity===owner&&space?button('invite','Grant collaborator access'):'')+button('logout','Sign out'))}
async function startAccount(){if(!sessionStorage.getItem('saki-token'))return;try{const list=await api('spaces');identity=list.email;$('account').textContent='Workspaces';if(list.spaces.length)await useSpace(await api('spaces/'+list.spaces[0].id))}catch{notify('Workspace service unavailable. Device draft is open.')}}
function importBox(){modal('<h2>Import file</h2><label class="field">Purpose<select id="purpose"><option value="method">Paper or SOP</option><option value="plate">96-well plate map</option><option value="calc">Bench calculation sheet</option></select></label><p>Review the extracted data before applying it to your draft.</p>'+button('file','Choose file'));$('file').value=''}
$('importBtn').onclick=importBox;$('emptyImport').onclick=importBox;$('account').onclick=()=>account().catch(e=>notify(e.message));
function csvRows(text){let rows=[],row=[],s='',quoted=false;for(let i=0;i<text.length;i++){const c=text[i];if(c==='"'){if(quoted&&text[i+1]==='"'){s+='"';i++}else quoted=!quoted}else if(!quoted&&c===','){row.push(s);s=''}else if(!quoted&&c==='\n'){row.push(s.replace(/\r$/,''));rows.push(row);row=[];s=''}else s+=c}if(quoted)throw Error('Unclosed CSV quote');row.push(s.replace(/\r$/,''));rows.push(row);return rows}
function parse(parts,c){const terms={sample:'sample',wash:'wash',block:'block',capture:'capture antibody',primary:'primary antibody',detector:'detection antibody',secondary:'secondary antibody',competitor:'competit',timing:'incubat',readout:'substrate',storage:'storage',controls:'control'};
const well=(a,b)=>{if(a in c.wells)throw Error('Duplicate well '+a);c.wells[a]=String(b)};
for(const part of parts){c.sources.push(part.source);if(c.mode==='method'){const text=part.text||part.rows?.map(r=>r.join(' ')).join('\n')||'';for(const line of text.split(/\n|(?<=\.)\s/))for(const [k,term] of Object.entries(terms))if(line.toLowerCase().includes(term)&&!c.nodes.some(n=>n.kind===k)){const n=E.node(k,0,0);n.fields.Imported=part.source+' — '+line.trim().slice(0,350);c.nodes.push(n)}}
for(const row of part.rows||[]){const key=String(row[0]??'').trim(),value=String(row[1]??'').trim();if(c.mode==='plate'){const a=key.toUpperCase();if(E.wellIds.includes(a)&&value)well(a,value);else if(/^[A-H]$/.test(a))row.slice(1,13).forEach((v,i)=>{if(v)well(a+(i+1),v)})}
if(c.mode==='calc'){const k=({'stock concentration':'c1','stock volume':'v1','final concentration':'c2','final volume':'v2','perwell':'perWell'})[key.toLowerCase()]||key.toLowerCase();if(['c1','c2','v1','v2','perWell','wells','excess'].includes(k)&&value&&Number.isFinite(+value)){c.calc[k]=value;if(row[2]&&['c1','v1','c2','v2'].includes(k)){const u=String(row[2]).trim().replaceAll('μ','µ'),allowed=k[0]==='v'?['µL','mL','L']:['µM','mM','ng/mL','µg/mL','mg/mL'];if(!allowed.includes(u))throw Error('Unrecognized units for '+k);c.calc[k+'u']=u}}}}}}
$('file').onchange=async e=>{const f=e.target.files[0];if(!f)return;const mode=$('purpose').value,ext=f.name.split('.').pop().toLowerCase(),c={name:f.name,mode,nodes:[],wells:{},calc:{},sources:[],image:''};try{if(f.size>4*1024*1024)throw Error('Choose a file under 4 MB');if(mode==='plate'&&['jpg','jpeg','png','webp'].includes(ext)){c.image=await new Promise((ok,no)=>{const r=new FileReader();r.onload=()=>ok(r.result);r.onerror=no;r.readAsDataURL(f)})}else{let parts;if(ext==='xlsx'&&typeof DecompressionStream!=='undefined')parts=await xlsxParts(f);else if(ext==='csv')parts=[{source:f.name,rows:csvRows(await f.text())}];else if(ext==='txt'||ext==='md')parts=[{source:f.name,text:await f.text()}];else{const res=await fetch('/api/import?name='+encodeURIComponent(f.name),{method:'POST',headers:{Authorization:'Bearer '+(sessionStorage.getItem('saki-token')||'')},body:f});if(!res.ok)throw Error('Sign in on the full-stack service for Excel, PDF, Word and OCR imports');parts=(await res.json()).parts}parse(parts,c)}candidate=c;modal('<h2>Review '+h(f.name)+'</h2><p>'+c.nodes.length+' draft blocks · '+Object.keys(c.wells).length+' wells · '+Object.keys(c.calc).length+' calculation fields</p><pre>'+h(JSON.stringify({wells:c.wells,calculator:c.calc,passages:c.nodes.map(n=>n.fields.Imported)},null,2))+'</pre>'+(mode==='plate'?'<label><input type="checkbox" id="standard"> Save as my standard 96-well template</label>':'')+button('acceptImport','Apply import'))}catch(err){notify(err.message)}};
async function serviceAction(a,id){if(a==='file')return $('file').click();if(a==='acceptImport'){const c=candidate;if(!c)return;if(!c.image&&!c.nodes.length&&!Object.keys(c.calc).length&&!Object.keys(c.wells).length)return notify('No recognized fields. Review your source format.');const keep=$('standard')?.checked;if(modify('Imported '+c.name,()=>{const p=plan();p.files.push({name:c.name,anchors:c.sources});for(const n of c.nodes){const i=p.nodes.length;n.x=26+i%3*203;n.y=30+Math.floor(i/3)*92;p.nodes.push(n)}Object.assign(p.calc,c.calc);if(c.mode==='plate'){p.wells=c.wells;p.plateImage=c.image;if(keep)state.template={wells:clone(c.wells),image:c.image}}})){candidate=null;closeDialog();if(c.mode==='plate')view='plate';draw()}return}
const auth=k=>document.querySelector('[data-auth="'+k+'"]')?.value;
if(a==='send'){await api('login','POST',{email:auth('email')});notify('Check your email for a code')}
if(a==='verify'){const d=await api('verify','POST',{email:auth('email'),code:auth('code')});sessionStorage.setItem('saki-token',d.token);identity=d.email;$('account').textContent='Workspaces';await account()}
if(a==='share'){const d=await api('spaces','POST',{state});await useSpace(d);closeDialog()}
if(a==='openSpace'){if(dirty&&!confirm('Export your unsynced device draft before switching? Cancel to stay.'))return;if(dirty)download('saki-draft.json',JSON.stringify(state));await useSpace(await api('spaces/'+id));closeDialog()}
if(a==='invite'){const email=ask('Collaborator email');if(email){await api('spaces/'+space+'/members','POST',{email});notify('Access granted. They can sign in with that email.')}}
if(a==='logout'){if(dirty){notify('Sync or export your draft before signing out');return}sessionStorage.removeItem('saki-token');location.reload()}}
