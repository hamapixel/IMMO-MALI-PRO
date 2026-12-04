import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor,within} from '@testing-library/react';
import RentPanel from './RentPanel';
import {rentGet,rentMutate} from './rentApi';
import type {Organization} from './organizations';
vi.mock('./rentApi',async(original)=>({...await original<typeof import('./rentApi')>(),rentGet:vi.fn(),rentMutate:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
const org:Organization={id:'org',name:'Agence test',kind:'agency',is_owner:true,permissions:['rent.collect','rent.reverse','receipt.print']};
const lease={id:1,reference:'lease-ref',tenant:'Client test',property:'Boutique B1',unit:null,phone:'',status:'active',rent:35000,deposit_planned:35000,advance_planned:70000};
const due={id:2,lease,period:'2026-11-01',due_on:'2026-11-05',amount:35000,paid:0,remaining:35000,advance_balance:70000,status:'unpaid',late:true};
const page=(items:unknown[])=>({items,count:items.length,page:1,pages:1});
function setup(){vi.mocked(rentGet).mockImplementation(async(path)=>path.includes('summary/')?{expected:35000,paid:0,remaining:35000,late:35000}:path.includes('dues/')?page([due]):path.includes('/operations/')?page([]):page([{...lease,deposit_received:17500,deposit_balance:17500,deposit_remaining:17500,advance_received:70000,advance_applied:17500,advance_refunded:10000,advance_balance:42500}]));vi.mocked(rentMutate).mockResolvedValue({});}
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
 },15000);
 it('switches from dues to deposit and advance accounts',async()=>{
  setup();render(<RentPanel org={org}/>);
  await screen.findByRole('button',{name:'Encaisser'});
  fireEvent.click(screen.getByRole('button',{name:'Cautions, avances et historique'}));
  expect(await screen.findByRole('button',{name:'Encaisser la caution'})).toBeTruthy();
  expect(screen.getByText('Reste à verser')).toBeTruthy();
  expect(screen.getByText('Reçues')).toBeTruthy();
  fireEvent.click(screen.getByText('Soldes détaillés et autres opérations'));
  expect(screen.getByText('Utilisées')).toBeTruthy();
  expect(screen.getByText('Restituées')).toBeTruthy();
  expect(screen.getByText('Avance disponible')).toBeTruthy();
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
 it('filters the summary and dues by month, year and custom date range',async()=>{
  setup();render(<RentPanel org={org}/>);
  await screen.findByRole('button',{name:'Encaisser'});
  const filter=screen.getByRole('region',{name:'Filtrer les échéances'});
  fireEvent.change(within(filter).getByLabelText('Période'),{target:{value:'month'}});
  fireEvent.change(within(filter).getByLabelText('Mois'),{target:{value:'2024-02'}});
  fireEvent.click(within(filter).getByRole('button',{name:'Appliquer'}));
  await waitFor(()=>expect(vi.mocked(rentGet).mock.calls.some(([p])=>p.includes('summary/')&&p.includes('start=2024-02-01')&&p.includes('end=2024-02-29'))).toBe(true));
  await waitFor(()=>expect(vi.mocked(rentGet).mock.calls.some(([p])=>p.includes('dues/')&&p.includes('start=2024-02-01')&&p.includes('end=2024-02-29'))).toBe(true));
  fireEvent.change(within(filter).getByLabelText('Période'),{target:{value:'year'}});
  fireEvent.change(within(filter).getByLabelText('Année'),{target:{value:'2025'}});
  fireEvent.click(within(filter).getByRole('button',{name:'Appliquer'}));
  await waitFor(()=>expect(vi.mocked(rentGet).mock.calls.some(([p])=>p.includes('summary/')&&p.includes('start=2025-01-01')&&p.includes('end=2025-12-31'))).toBe(true));
  fireEvent.change(within(filter).getByLabelText('Période'),{target:{value:'custom'}});
  fireEvent.change(within(filter).getByLabelText('Date de début'),{target:{value:'2026-05-03'}});
  fireEvent.change(within(filter).getByLabelText('Date de fin'),{target:{value:'2026-05-20'}});
  fireEvent.click(within(filter).getByRole('button',{name:'Appliquer'}));
  await waitFor(()=>expect(vi.mocked(rentGet).mock.calls.some(([p])=>p.includes('dues/')&&p.includes('start=2026-05-03')&&p.includes('end=2026-05-20'))).toBe(true));
  fireEvent.click(screen.getByRole('button',{name:'Cautions, avances et historique'}));
  await waitFor(()=>expect(vi.mocked(rentGet).mock.calls.some(([p])=>p.includes('leases/?')&&!p.includes('start='))).toBe(true));
  vi.mocked(rentGet).mockClear();
  fireEvent.click(within(filter).getByRole('button',{name:'Réinitialiser'}));
  await waitFor(()=>expect(vi.mocked(rentGet).mock.calls.some(([p])=>p.includes('summary/')&&!p.includes('start='))).toBe(true));
 });
 it('shows recovery percentage and a non-warning zero overdue amount',async()=>{
  setup();
  vi.mocked(rentGet).mockImplementation(async(path)=>path.includes('summary/')?{expected:35000,paid:35000,remaining:0,late:0}:page([due]));
  render(<RentPanel org={org}/>);
  expect(await screen.findByText('100 %')).toBeTruthy();
  expect(screen.getByRole('progressbar').getAttribute('aria-valuenow')).toBe('100');
  expect(screen.getByText('Impayés en retard').closest('.rent-stat')?.getAttribute('data-late')).toBe('false');
  expect(screen.getByText('Impayés en retard').closest('.rent-stat')?.getAttribute('data-clear')).toBe('true');
 });
 it('hides payment for read-only receipt access',async()=>{
  setup();render(<RentPanel org={{...org,is_owner:false,permissions:['receipt.print']}}/>);
  await screen.findByRole('button',{name:'Historique'});
  expect(screen.queryByRole('button',{name:'Encaisser'})).toBeNull();
 });
});

it('opens the remaining-rent filter and links to the actual confirmed receipt',async()=>{
 setup();
 vi.mocked(rentMutate).mockResolvedValue({id:77,amount:35000});
 render(<RentPanel org={org} initialFilter="remaining"/>);
 expect((screen.getByLabelText('Statut du loyer') as HTMLSelectElement).value).toBe('remaining');
 fireEvent.click(await screen.findByRole('button',{name:'Encaisser'}));
 expect(rentMutate).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Confirmer l’opération'}));
 const receipt=await screen.findByRole('link',{name:'Voir le nouveau justificatif'});
 expect(receipt.getAttribute('href')).toBe('/api/v1/rentals/org/operations/77/receipt/?paper=a5');
 fireEvent.change(screen.getByLabelText('Format des justificatifs'),{target:{value:'a4'}});
 expect(receipt.getAttribute('href')).toContain('paper=a4');
});


describe('P19F compact rental balances',()=>{
 it('distinguishes contractual advance from funds available without booking a payment',async()=>{
  const planned={...due,lease:{...lease,advance_planned:90000},advance_balance:0};
  setup();vi.mocked(rentGet).mockImplementation(async path=>path.includes('summary/')?{expected:35000,paid:0,remaining:35000,late:0}:page([planned]));
  render(<RentPanel org={org}/>);
  const card=await screen.findByRole('article');
  const expected=within(card).getByText('Avance prévue au bail').parentElement!;
  const available=within(card).getByText('Avance disponible').parentElement!;
  expect(expected.querySelector('strong')?.textContent?.replace(/\s/g,'')).toBe('90000FCFA');
  expect(available.querySelector('strong')?.textContent?.replace(/\s/g,'')).toBe('0FCFA');
  expect(within(card).queryByRole('button',{name:/Imputer une avance/})).toBeNull();
  expect(within(card).queryByRole('button',{name:'Page suivante'})).toBeNull();
  expect(rentMutate).not.toHaveBeenCalled();
 });
 it('only offers an advance allocation against the actual available balance and remaining rent',async()=>{
  setup();render(<RentPanel org={org}/>);
  fireEvent.click(await screen.findByRole('button',{name:/Imputer une avance/}));
  expect((screen.getByLabelText('Montant (FCFA)') as HTMLInputElement).value).toBe('35000');
  expect(rentMutate).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button',{name:'Confirmer l’opération'}));
  await waitFor(()=>expect(rentMutate).toHaveBeenCalledWith('org/leases/1/operations/',expect.objectContaining({kind:'apply',amount:35000,due_id:2,method:'internal'})));
 });
});
