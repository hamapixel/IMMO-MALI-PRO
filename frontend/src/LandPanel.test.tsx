import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor,within} from '@testing-library/react';
import LandPanel from './LandPanel';
import {landGet,landMutate} from './landApi';
import {clientGet} from './clientApi';
import type {Organization} from './organizations';
vi.mock('./landApi',async(original)=>({...await original<typeof import('./landApi')>(),landGet:vi.fn(),landMutate:vi.fn()}));
vi.mock('./clientApi',async(original)=>({...await original<typeof import('./clientApi')>(),clientGet:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
const org:Organization={id:'org',name:'Agence',kind:'agency',is_owner:true,permissions:['land.view','land.manage','land.reserve','report.financial']};
const branch={id:1,name:'Siège',active:true};
const p={id:5,reference:'ref',code:'A-01',name:'Terrain A',branch_id:1,branch:'Siège',series_id:null,series:'',development:'',seller_id:2,seller:'Vendeur test',area_m2:300,price_xof:2500000,region:'Bamako',city:'Bamako',district:'',latitude:null,longitude:null,title_kind:'',title_reference:'',authorization_reference:'AUT-1',description:'',status:'available',branch_active:true};
const buyer={id:3,name:'Acheteur test',reference:'buy12345'};
const page=(items:unknown[])=>({items,count:items.length,page:1,pages:1});
function setup(status='available'){
 vi.mocked(landGet).mockImplementation(async path=>path.includes('overview/')?{total:1,counts:{[status]:1},lots:0,parcels:1,area_m2:300,developments:0,expired:0,branches:[branch]}:path.includes('parcels/?')?page([{...p,status}]):page([]));
 vi.mocked(clientGet).mockResolvedValue(page([buyer]));
 vi.mocked(landMutate).mockResolvedValue({});
}
describe('Land registry',()=>{
 it('uses the wide reservation form and explicit buyer selection',async()=>{
  setup();render(<LandPanel org={org}/>);
  fireEvent.click(await screen.findByRole('button',{name:'Réserver'}));
  const dialog=screen.getByRole('dialog',{name:'Réserver la parcelle'});
  expect(dialog.classList.contains('premium-dialog-wide')).toBe(true);
  const button=within(dialog).getByRole('button',{name:'Confirmer la réservation'}) as HTMLButtonElement;
  expect(button.disabled).toBe(true);
  fireEvent.click(await within(dialog).findByRole('button',{name:/Acheteur test/}));
  fireEvent.click(button);
  await waitFor(()=>expect(landMutate).toHaveBeenCalledWith('org/parcels/5/reserve/',expect.objectContaining({buyer_id:3,expires_on:expect.any(String),request_key:expect.any(String)})));
 },15000);
 it('does not offer a second reservation or edit for a reserved parcel',async()=>{
  setup('reserved');render(<LandPanel org={org}/>);
  await screen.findByText('Terrain A');
  expect(screen.queryByRole('button',{name:'Réserver'})).toBeNull();
  expect(screen.queryByRole('button',{name:'Modifier'})).toBeNull();
 });
 it('keeps read-only users away from management actions',async()=>{
  setup();render(<LandPanel org={{...org,permissions:['land.view']}}/>);
  await screen.findByText('Terrain A');
  expect(screen.queryByRole('button',{name:'Réserver'})).toBeNull();
  expect(screen.queryByRole('button',{name:'Nouvelle parcelle / lot'})).toBeNull();
  expect(screen.queryByRole('link',{name:'Excel'})).toBeNull();
 });
 it('opens a parcel form without making an automatic GPS request',async()=>{
  setup();render(<LandPanel org={org}/>);
  await screen.findByText('Terrain A');
  fireEvent.click(screen.getByRole('button',{name:'Nouvelle parcelle / lot'}));
  const d=screen.getByRole('dialog',{name:'Nouvelle parcelle / lot'});
  expect(d.classList.contains('premium-dialog-wide')).toBe(true);
  expect(within(d).getByRole('button',{name:'Utiliser ma position GPS'})).toBeTruthy();
  expect(landMutate).not.toHaveBeenCalled();
  fireEvent.click(within(d).getByRole('button',{name:'Annuler'}));
  expect(screen.queryByRole('dialog')).toBeNull();
 });
});
