import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor,within} from '@testing-library/react';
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
  fireEvent.click(await screen.findByRole('button',{name:'Ouvrir'}));
  fireEvent.change(screen.getByLabelText('Espèces réellement comptées (FCFA)'),{target:{value:'49000'}});
  expect((screen.getByRole('button',{name:'Ouvrir la caisse'}) as HTMLButtonElement).disabled).toBe(true);
  fireEvent.change(screen.getByLabelText('Motif obligatoire'),{target:{value:'Comptage réel'}});
  fireEvent.click(screen.getByRole('button',{name:'Ouvrir la caisse'}));
  await waitFor(()=>expect(cashMutate).toHaveBeenCalledWith('org/branches/1/open/',{count:49000,reason:'Comptage réel'}));
 });
 it('submits a transfer with distinct accounts',async()=>{
  setup();render(<CashPanel org={org}/>);
  fireEvent.click(await screen.findByRole('button',{name:'Transfert'}));
  fireEvent.change(screen.getByLabelText('Montant (FCFA)'),{target:{value:'12000'}});
  fireEvent.change(screen.getByLabelText('Libellé / motif'),{target:{value:'Dépôt OM'}});
  fireEvent.click(screen.getByRole('button',{name:'Confirmer'}));
  await waitFor(()=>expect(cashMutate).toHaveBeenCalledWith('org/branches/1/manual/',expect.objectContaining({kind:'transfer',method:'cash',destination:'om',amount:12000})));
 });
 it('shows clean action labels and wide expense form with a live amount',async()=>{
  setup();render(<CashPanel org={org}/>);
  const actions=await screen.findByRole('group',{name:'Opérations financières'});
  for(const label of ['Recette diverse','Transfert','Fonds initiaux','Nouvelle dépense']){
   const button=within(actions).getByRole('button',{name:label});
   expect(button.textContent?.trim()).toBe(label);
   expect(button.querySelector('svg')?.getAttribute('aria-hidden')).toBe('true');
  }
  fireEvent.click(within(actions).getByRole('button',{name:'Nouvelle dépense'}));
  const dialog=screen.getByRole('dialog',{name:'Nouvelle dépense'});
  expect(dialog.classList.contains('premium-dialog-wide')).toBe(true);
  expect(within(dialog).getByText('Informations financières')).toBeTruthy();
  expect(within(dialog).getByText('Justification de l’opération')).toBeTruthy();
  fireEvent.change(within(dialog).getByLabelText('Montant (FCFA)'),{target:{value:'25000'}});
  expect(dialog.querySelector('.cash-amount-preview strong')?.textContent?.replace(/\s/g,'')).toBe('25000FCFA');
  expect((within(dialog).getByRole('button',{name:'Soumettre pour validation'}) as HTMLButtonElement).disabled).toBe(true);
  fireEvent.change(within(dialog).getByLabelText('Libellé / motif'),{target:{value:'Réparation'}});
  fireEvent.click(within(dialog).getByRole('button',{name:'Soumettre pour validation'}));
  await waitFor(()=>expect(cashMutate).toHaveBeenCalledWith('org/branches/1/manual/',expect.objectContaining({kind:'expense',amount:25000,note:'Réparation'})));
 });
 it('opens the other financial forms and cancels without recording',async()=>{
  setup();render(<CashPanel org={org}/>);
  const actions=await screen.findByRole('group',{name:'Opérations financières'});
  for(const [label,title] of [['Recette diverse','Nouvelle recette diverse'],['Transfert','Transfert entre comptes'],['Fonds initiaux','Fonds initiaux']]){
   fireEvent.click(within(actions).getByRole('button',{name:label}));
   const dialog=screen.getByRole('dialog',{name:title});
   expect(dialog.classList.contains('premium-dialog-wide')).toBe(true);
   fireEvent.click(within(dialog).getByRole('button',{name:'Annuler'}));
   expect(screen.queryByRole('dialog')).toBeNull();
  }
  expect(cashMutate).not.toHaveBeenCalled();
 });
 it('does not expose writes or reports to a viewer',async()=>{
  setup();render(<CashPanel org={{...org,permissions:['cash.view']}}/>);
  await screen.findByText('Comptes financiers');
  expect(screen.queryByRole('button',{name:'Ouvrir'})).toBeNull();
  expect(screen.queryByRole('button',{name:'Nouvelle dépense'})).toBeNull();
  expect(screen.queryByRole('link',{name:'Excel'})).toBeNull();
 });
});
