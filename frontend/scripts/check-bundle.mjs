import {readFileSync,statSync} from 'node:fs';
import {join} from 'node:path';
import {gzipSync} from 'node:zlib';

const dist='dist';
const manifest=JSON.parse(readFileSync(join(dist,'.vite/manifest.json'),'utf8'));
const initial=new Set();
function visit(key){
 if(initial.has(key))return;
 const chunk=manifest[key];
 if(!chunk)throw new Error('Missing build manifest entry: '+key);
 initial.add(key);
 for(const dep of chunk.imports??[])visit(dep);
}
const entries=Object.keys(manifest).filter(k=>manifest[k].isEntry);
if(!entries.length)throw new Error('No application entry found.');
for(const key of entries)visit(key);
const screens=['LandingPage','PricingPage','PlatformPanel','DossierPanel','MyPlanPanel','PropertyPanel','ClientPanel','LeasePanel','RentPanel','CashPanel','PayoutPanel','LandPanel','SalePanel','OperationsPanel','ClientPortal','ListingPanel','MarketplacePage','ReportsPanel'];
for(const screen of screens){
 const key='src/'+screen+'.tsx';
 if(!manifest[key]?.isDynamicEntry||initial.has(key))throw new Error(screen+' must remain a separately loaded screen.');
}
const jsFiles=new Set([...initial].map(k=>manifest[k].file).filter(f=>f.endsWith('.js')));
const initialBytes=[...jsFiles].reduce((n,f)=>n+statSync(join(dist,f)).size,0);
const gzipBytes=[...jsFiles].reduce((n,f)=>n+gzipSync(readFileSync(join(dist,f))).length,0);
const allJs=[...new Set(Object.values(manifest).map(c=>c.file).filter(f=>f.endsWith('.js')))];
const largest=Math.max(...allJs.map(f=>statSync(join(dist,f)).size));
console.log('Initial JavaScript (including static imports): '+(initialBytes/1000).toFixed(2)+' kB / '+(gzipBytes/1000).toFixed(2)+' kB gzip');
console.log('Lazy screens: '+screens.length+'; largest JavaScript chunk: '+(largest/1000).toFixed(2)+' kB');
if(initialBytes>400000)throw new Error('Initial JavaScript budget exceeded (400 kB).');
if(largest>500000)throw new Error('JavaScript chunk budget exceeded (500 kB).');
console.log('Bundle budgets OK.');
