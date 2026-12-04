// The preview and installed app consume the same field definitions and fitted weights.
import fs from 'node:fs';
import vm from 'node:vm';
const scope = vm.createContext({});
for (const name of ['engine', 'model']) {
  vm.runInContext(fs.readFileSync(new URL('../web/' + name + '.js', import.meta.url), 'utf8'), scope);
}
const assets = {
  'assay': vm.runInContext('({blocks: Engine.blocks, formats: Engine.formatParts})', scope),
  'weights': vm.runInContext('SAKI_WEIGHTS', scope),
};
for (const [name, value] of Object.entries(assets)) {
  fs.writeFileSync(new URL('../desktop/assets/' + name + '.json', import.meta.url), JSON.stringify(value, null, 2) + '\n');
}
