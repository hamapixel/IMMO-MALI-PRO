import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor} from '@testing-library/react';
import CashPanel from './CashPanel';
import {cashGet,cashMutate} from './cashApi';
import type {Organization} from './organizations';
vi.mock('./cashApi',async(original)=>({...await original<typeof import('./cashApi')>(),cashGet:vi.fn(),cashMutate:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
const org:Organization={id:'org',name:'Agence',kind:'agency',is_owner:true,permissions:['cash.view','cash.manage','expense.create','expense.approve','report.financial']};
const date=new Date().toISOString().slice(0,10);
const branch={id:1,name:'Siège',active:true};
const overview={initial:0,closing:50000,current:50000,inflows:0,outflows:0,net:50000,opening_net:50000,transfers_net:0,breakdown:[],branches:[branch],days:[{branch_id:1,branch:'Siège',day:date,state:'not_open',expected:50000}],accounts:[{method:'cash',label:'Espèces',balance:50000,opening:0,closing:50000}]};
function setup(){vi.mocked(cashGet).mockImplementation(async path=>path.includes('overview/')?overview:{items:[],count:0,page:1,pages:1});vi.mocked(cashMutate).mockResolvedValue({});}
describe('P10 cashbook',()=>{
 it('requires an opening discrepancy reason',async()=>{
  setup();render(<CashPanel org={org}/>);
  fireEvent.click(await screen.findByRole('button',{name:'Ouvrir',exact:true}));
  fireEvent.change(screen.getByLabelText('Espèces réellement comptées (FCFA)'),{target:{value:'49000'}});
  expect((screen.getByRole('button',{name:'Ouvrir la caisse'}) as HTMLButtonElement).disabled).toBe(true);
  fireEvent.change(screen.getByLabelText('Motif obligatoire'),{target:{value:'Comptage réel'}});
  fireEvent.click(screen.getByRole('button',{name:'Ouvrir la caisse'}));
  await waitFor(()=>expect(cashMutate).toHaveBeenCalledWith('org/branches/1/open/',{count:49000,reason:'Comptage réel'}));
 });
 it('submits a transfer with distinct accounts',async()=>{
  setup();render(<CashPanel org={org}/>);
  fireEvent.click(await screen.findByRole('button',{name:'Transfert',exact:true}));
  fireEvent.change(screen.getByLabelText('Montant (FCFA)'),{target:{value:'12000'}});
  fireEvent.change(screen.getByLabelText('Libellé / motif'),{target:{value:'Dépôt OM'}});
  fireEvent.click(screen.getByRole('button',{name:'Confirmer',exact:true}));
  await waitFor(()=>expect(cashMutate).toHaveBeenCalledWith('org/branches/1/manual/',expect.objectContaining({kind:'transfer',method:'cash',destination:'om',amount:12000})));
 });
 it('does not expose writes or reports to a viewer',async()=>{
  setup();render(<CashPanel org={{...org,permissions:['cash.view']}}/>);
  await screen.findByText('Comptes financiers');
  expect(screen.queryByRole('button',{name:'Ouvrir',exact:true})).toBeNull();
  expect(screen.queryByRole('button',{name:'Nouvelle dépense'})).toBeNull();
  expect(screen.queryByRole('link',{name:'Excel'})).toBeNull();
 });
});
