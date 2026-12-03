import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor,within} from '@testing-library/react';
import PayoutPanel from './PayoutPanel';
import {payoutGet,payoutMutate} from './payoutApi';
import type {Organization} from './organizations';
vi.mock('./payoutApi',async(original)=>({...await original<typeof import('./payoutApi')>(),payoutGet:vi.fn(),payoutMutate:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
const org:Organization={id:'org',name:'Agence',kind:'agency',is_owner:true,permissions:['cash.view','payout.create','payout.approve','expense.approve','report.financial']};
const day=new Date().toISOString().slice(0,10);
const account={branch_id:1,branch:'Siège',branch_active:true,landlord_id:2,landlord:'Bailleur A',reference:'ref',gross:35000,commission:1750,charges:0,paid:0,pending:0,balance:33250,available:33250};
const payout={id:3,reference:'r',branch:'Siège',branch_id:1,landlord:'Bailleur A',landlord_id:2,amount:10000,method:'cash',note:'Test',external_reference:'',state:'pending',created_at:day,paid_at:null,decided_at:null,decision_reason:'',actor:'Agent'};
const page=(items:unknown[])=>({items,count:items.length,page:1,pages:1});
function setup(){
 vi.mocked(payoutGet).mockImplementation(async path=>path.includes('overview/')?{period:{gross:35000,commission:1750,charges:0,paid:0},balance:33250,available:33250,pending:0,debt:0,review:0,review_count:0,branches:[{id:1,name:'Siège',active:true}]}:path.includes('accounts/')?page([account]):path.includes('requests/')?page([payout]):page([]));
 vi.mocked(payoutMutate).mockResolvedValue({});
}
describe('P11 owner payouts',()=>{
 it('prepares a partial payout in a wide form with no cash movement yet',async()=>{
  setup();render(<PayoutPanel org={org}/>);
  fireEvent.click(await screen.findByRole('button',{name:'Nouveau reversement'}));
  const d=screen.getByRole('dialog',{name:'Nouveau reversement'});
  expect(d.classList.contains('premium-dialog-wide')).toBe(true);
  fireEvent.click(within(d).getByRole('button',{name:'Moitié'}));
  expect((within(d).getByLabelText('Montant (FCFA)') as HTMLInputElement).value).toBe('16625');
  fireEvent.change(within(d).getByLabelText('Motif du reversement'),{target:{value:'Novembre'}});
  fireEvent.click(within(d).getByRole('button',{name:'Soumettre le reversement'}));
  await waitFor(()=>expect(payoutMutate).toHaveBeenCalledWith('org/requests/',expect.objectContaining({branch_id:1,landlord_id:2,amount:16625,method:'cash',note:'Novembre'})));
 },15000);
 it('requires explicit confirmation of actual payment',async()=>{
  setup();render(<PayoutPanel org={org}/>);
  fireEvent.click(screen.getByRole('button',{name:'Reversements'}));
  fireEvent.click(await screen.findByRole('button',{name:'Confirmer le paiement'}));
  const d=screen.getByRole('dialog',{name:'Confirmer le paiement'});
  const button=within(d).getByRole('button',{name:'Confirmer'}) as HTMLButtonElement;
  expect(button.disabled).toBe(true);
  fireEvent.click(within(d).getByRole('checkbox'));
  fireEvent.click(button);
  await waitFor(()=>expect(payoutMutate).toHaveBeenCalledWith('org/requests/3/decision/',{action:'pay',reason:'',confirmed:true}));
 },15000);
 it('hides financial writes from a report-only collaborator',async()=>{
  setup();render(<PayoutPanel org={{...org,permissions:['cash.view','report.financial']}}/>);
  await screen.findByText('Bailleur A');
  expect(screen.queryByRole('button',{name:'Nouveau reversement'})).toBeNull();
  expect(screen.queryByRole('button',{name:'Imputer une dépense'})).toBeNull();
 });
});


describe('P19F compact landlord accounts',()=>{
 it('keeps the actual balances visible and reveals secondary amounts and actions on demand',async()=>{
  setup();render(<PayoutPanel org={org}/>);
  const card=await screen.findByRole('article');
  const available=within(card).getByText('Disponible après demandes en attente').parentElement!;
  expect(available.querySelector('strong')?.textContent?.replace(/\s/g,'')).toBe('33250FCFA');
  expect(within(card).getByRole('button',{name:'Détails et relevé'})).toBeTruthy();
  expect(within(card).getByRole('button',{name:'Nouveau reversement'})).toBeTruthy();
  const details=card.querySelector('details')!;
  expect(details.open).toBe(false);
  fireEvent.click(within(card).getByText('Autres soldes et opérations'));
  expect(details.open).toBe(true);
  expect(within(details).getByText('Dépenses imputées')).toBeTruthy();
  expect(within(details).getByText('Déjà reversé')).toBeTruthy();
  expect(within(details).getByText('Réservé')).toBeTruthy();
  fireEvent.click(within(details).getByRole('button',{name:'Imputer une dépense'}));
  expect(screen.getByRole('dialog',{name:'Imputer une dépense'})).toBeTruthy();
  expect(payoutMutate).not.toHaveBeenCalled();
 });
});
