import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor,within} from '@testing-library/react';
import SalePanel from './SalePanel';
import {saleGet,saleMutate} from './saleApi';
import {clientGet} from './clientApi';
import type {Organization} from './organizations';
vi.mock('./saleApi',async(original)=>({...await original<typeof import('./saleApi')>(),saleGet:vi.fn(),saleMutate:vi.fn()}));
vi.mock('./clientApi',async(original)=>({...await original<typeof import('./clientApi')>(),clientGet:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
const org:Organization={id:'org',name:'Agence',kind:'agency',is_owner:true,permissions:['land.view','land.sell','land.collect','land.remit','land.reverse','cash.view','cash.manage','report.financial']};
const sale={id:5,reference:'ref',branch:'Siège',branch_id:1,state:'active',asset:'Terrain A',asset_reference:'asset-ref',buyer:'Acheteur test',seller:'Vendeur test',price_xof:2500000,commission_kind:'percent',commission_value:'5',created_at:'2026-12-01T00:00:00Z',closed_at:null,closed_reason:'',formalities_reference:'',has_seller:true,paid:500000,remaining:2000000,commission:25000,commission_expected:125000,seller_net:475000,remitted:0,seller_remaining:475000,installments:[]};
const page=(items:unknown[])=>({items,count:items.length,page:1,pages:1});
function setup(){
 vi.mocked(saleGet).mockImplementation(async path=>path.includes('overview/')?{count:1,contracted:2500000,paid:500000,remaining:2000000,late:0,commission:25000,seller_remaining:475000,remitted:0,branches:[{id:1,name:'Siège',active:true}]}:path.includes('choices/parcel/')?page([{id:7,label:'Terrain B',price_xof:2500000,seller_id:2,seller:'Vendeur test',authorization_reference:'AUT-1'}]):path.includes('/operations/')?page([]):path.endsWith('sales/5/')?sale:page([sale]));
 vi.mocked(clientGet).mockResolvedValue(page([{id:3,name:'Acheteur test',reference:'buyer-ref'}]));
 vi.mocked(saleMutate).mockResolvedValue({});
}
describe('Property sales',()=>{
 it('requires an explicit contract confirmation and does not submit an automatic payment',async()=>{
  setup();render(<SalePanel org={org}/>);
  fireEvent.click(await screen.findByRole('button',{name:'Nouvelle vente'}));
  const d=screen.getByRole('dialog',{name:'Nouvelle vente'});
  expect(d.classList.contains('premium-dialog-wide')).toBe(true);
  fireEvent.click(await within(d).findByRole('button',{name:/Terrain B/}));
  fireEvent.click(await within(d).findByRole('button',{name:/Acheteur test/}));
  const submit=within(d).getByRole('button',{name:'Valider le contrat'}) as HTMLButtonElement;
  expect(submit.disabled).toBe(true);
  fireEvent.click(within(d).getByLabelText(/Je confirme les parties/));
  fireEvent.click(submit);
  await waitFor(()=>expect(saleMutate).toHaveBeenCalledWith('org/sales/',expect.objectContaining({parcel_id:7,buyer_id:3,seller_id:2,price_xof:2500000,deposit:2500000,count:0,confirmed:true})));
  expect(saleMutate).toHaveBeenCalledTimes(1);
 });
 it('calculates half of the balance and requires confirmation before payment',async()=>{
  setup();render(<SalePanel org={org}/>);
  fireEvent.click(await screen.findByRole('button',{name:'Détails et paiements'}));
  fireEvent.click(await screen.findByRole('button',{name:'Encaisser'}));
  const d=screen.getByRole('dialog',{name:'Dossier de vente'});
  fireEvent.click(within(d).getByRole('button',{name:'Moitié'}));
  expect((within(d).getByLabelText('Montant (FCFA)') as HTMLInputElement).value).toBe('1000000');
  fireEvent.change(within(d).getByLabelText('Mode de paiement'),{target:{value:'om'}});
  const submit=within(d).getByRole('button',{name:'Enregistrer le règlement'}) as HTMLButtonElement;
  expect(submit.disabled).toBe(true);
  fireEvent.click(within(d).getByLabelText(/Je confirme que le mouvement/));
  fireEvent.click(submit);
  await waitFor(()=>expect(saleMutate).toHaveBeenCalledWith('org/sales/5/operations/payment/',expect.objectContaining({amount:1000000,method:'om',confirmed:true})));
 });
 it('does not expose sale or payment actions to a read-only collaborator',async()=>{
  setup();render(<SalePanel org={{...org,is_owner:false,permissions:['land.view']}}/>);
  fireEvent.click(await screen.findByRole('button',{name:'Détails et paiements'}));
  await screen.findByText('Échéancier');
  expect(screen.queryByRole('button',{name:'Nouvelle vente'})).toBeNull();
  expect(screen.queryByRole('button',{name:'Encaisser'})).toBeNull();
  expect(screen.queryByRole('button',{name:'Reverser au vendeur'})).toBeNull();
  expect(screen.queryByRole('button',{name:'Clôturer'})).toBeNull();
 });
});
