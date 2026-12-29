import {mkdir, copyFile, writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
const docs=resolve('docs');
await mkdir(docs,{recursive:true});
for(const f of ['index.html','style.css','app.js','provider-client.js'])await copyFile(resolve('public',f),resolve(docs,f));
await writeFile(resolve(docs,'deployment.json'),JSON.stringify({mode:'github-pages'}));
await writeFile(resolve(docs,'.nojekyll'),'');
console.log('GitHub Pages files built into docs/');
