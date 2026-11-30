import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor} from '@testing-library/react';
import RentPanel from './RentPanel';
import {rentGet,rentMutate} from './rentApi';
import type {Organization} from './organizations';
vi.mock('./rentApi',async(original)=>({...await original<typeof import('./rentApi')>(),rentGet:vi.fn(),rentMutate:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
const org:Organization={id:'org',name:'Agence test',kind:'agency',is_owner:true,permissions:['rent.collect','rent.reverse','receipt.print']};
const lease={id:1,reference:'lease-ref',tenant:'Client test',property:'Boutique B1',unit:null,phone:'',status:'active',rent:35000,deposit_planned:35000,advance_planned:70000};
const due={id:2,lease,period:'2026-11-01',due_on:'2026-11-05',amount:35000,paid:0,remaining:35000,advance_balance:70000,status:'unpaid',late:true};
const page=(items:unknown[])=>({items,count:items.length,page:1,pages:1});
function setup(){vi.mocked(rentGet).mockImplementation(async(path)=>path.includes('summary/')?{expected:35000,paid:0,remaining:35000,late:35000}:path.includes('dues/')?page([due]):path.includes('/operations/')?page([]):page([{...lease,deposit_received:0,deposit_balance:0,advance_received:0,advance_balance:0}]));vi.mocked(rentMutate).mockResolvedValue({});}
describe('P09 rent payments',()=>{
 it('calculates half and other amounts and submits a partial payment',async()=>{
  setup();render(<RentPanel org={org}/>);
  fireEvent.click(await screen.findByRole('button',{name:'Encaisser'}));
  fireEvent.click(screen.getByRole('button',{name:'Moitié'}));
  expect((screen.getByLabelText('Montant (FCFA)') as HTMLInputElement).value).toBe('17500');
  fireEvent.click(screen.getByRole('button',{name:'Autre'}));
  fireEvent.change(screen.getByLabelText('Montant (FCFA)'),{target:{value:'12000'}});
  fireEvent.click(screen.getByRole('button',{name:'Confirmer l’opération'}));
  await waitFor(()=>expect(rentMutate).toHaveBeenCalledWith('org/leases/1/operations/',expect.objectContaining({kind:'rent',amount:12000,due_id:2,method:'cash'})));
 });
 it('switches from dues to deposit and advance accounts',async()=>{
  setup();render(<RentPanel org={org}/>);
  await screen.findByRole('button',{name:'Encaisser'});
  fireEvent.click(screen.getByRole('button',{name:'Cautions, avances et historique'}));
  expect(await screen.findByRole('button',{name:'Encaisser la caution'})).toBeTruthy();
 });
 it('uses a paper parameter for all receipt sizes',async()=>{
  setup();
  const operation={id:8,reference:'payment-ref',lease,due_id:2,period:'2026-11-01',kind:'rent',method:'cash',amount:17500,note:'',external_reference:'',created_at:'2026-11-30T12:00:00Z',actor:'Agent',voided_at:null,void_reason:''};
  vi.mocked(rentGet).mockImplementation(async(path)=>path.includes('summary/')?{expected:35000,paid:17500,remaining:17500,late:0}:path.includes('/operations/')?page([operation]):page([due]));
  render(<RentPanel org={org}/>);
  fireEvent.click(await screen.findByRole('button',{name:'Historique'}));
  const link=await screen.findByRole('link',{name:'Justificatif'});
  expect(link.getAttribute('href')).toContain('/receipt/?paper=a5');
  fireEvent.change(screen.getByLabelText('Format des justificatifs'),{target:{value:'a4'}});
  expect(link.getAttribute('href')).toContain('/receipt/?paper=a4');
  fireEvent.change(screen.getByLabelText('Format des justificatifs'),{target:{value:'compact'}});
  expect(link.getAttribute('href')).toContain('/receipt/?paper=compact');
 });
 it('hides payment for read-only receipt access',async()=>{
  setup();render(<RentPanel org={{...org,is_owner:false,permissions:['receipt.print']}}/>);
  await screen.findByRole('button',{name:'Historique'});
  expect(screen.queryByRole('button',{name:'Encaisser'})).toBeNull();
 });
});
