import fs from 'node:fs';
function bundle(html,css,engine,model,app,pages,services){
 const boot=app.indexOf("(async()=>{for(const path of ['pages','services'])");
 if(boot<0)throw Error("Unrecognized application bootstrap");
 const code=[model,engine,app.slice(0,boot),pages,services,"draw();monitor();startAccount();"].join("\n");
 return html.replace('<link rel="stylesheet" href="style.css">',()=>'<style>'+css+'</style>').replace(/<script defer src="model.js"><\/script>[\s\S]*?<\/body>/,()=>'<script>'+code.replace(/<\/script/gi,'<\\/script')+'</script></body>');
}
const files=['index.html','style.css','engine.js','model.js','app.js','pages.js','services.js'];
const sources=files.map(p=>fs.readFileSync(new URL('../web/'+p,import.meta.url),'utf8'));
fs.mkdirSync(new URL('../demo/',import.meta.url),{recursive:true});
fs.writeFileSync(new URL('../demo/SAKI.html',import.meta.url),bundle(...sources));
