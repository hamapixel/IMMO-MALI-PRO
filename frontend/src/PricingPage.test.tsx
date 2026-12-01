import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent} from '@testing-library/react';
import PricingPage from './PricingPage';
import {platformGet,limitKeys} from './platform';
vi.mock('./platform',async(importOriginal)=>({...await importOriginal<typeof import('./platform')>(),platformGet:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
describe('public pricing',()=>{
 it('shows real published offers and switches billing periods',async()=>{
  const plan={...Object.fromEntries(limitKeys.map(k=>[k,null])),id:1,name:'Pro test',monthly_xof:12000,annual_xof:100000,pricing_kind:'paid',published:true,active:true,trial_days:14,modules:['property']};
  vi.mocked(platformGet).mockResolvedValue({items:[plan],page:1,pages:1,count:1});
  render(<PricingPage/>);
  expect(await screen.findByText(/FCFA \/ mois/)).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Annuel'}));
  expect(screen.getByText(/FCFA \/ an/)).toBeTruthy();
  expect(screen.getByText('Comparaison détaillée')).toBeTruthy();
  expect(platformGet).toHaveBeenCalledWith('public/plans/?page=1',expect.anything());
 });
 it('does not invent offers when none are published',async()=>{
  vi.mocked(platformGet).mockResolvedValue({items:[],page:1,pages:1,count:0});
  render(<PricingPage/>);
  expect(await screen.findByText('Aucune offre d’abonnement publiée pour le moment.')).toBeTruthy();
  expect(screen.queryByText('Comparaison détaillée')).toBeNull();
  expect(screen.queryByText(/FCFA \/ mois/)).toBeNull();
 });
});
