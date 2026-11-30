import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor} from '@testing-library/react';
import LeasePanel from './LeasePanel';
import {leaseGet,leaseMutate} from './leaseApi';
import type {Organization} from './organizations';
vi.mock('./leaseApi',async(original)=>({...await original<typeof import('./leaseApi')>(),leaseGet:vi.fn(),leaseMutate:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
const org:Organization={id:'org',name:'Agence test',kind:'agency',is_owner:true,permissions:['lease.create','lease.validate']};
const page=(items:unknown[])=>({items,count:items.length,page:1,pages:1});
describe('P08 leases',()=>{
 it('selects tenant and property then creates a draft',async()=>{
  vi.mocked(leaseGet).mockImplementation(async(path)=>path.includes('choices/tenants/')?page([{id:1,name:'Locataire test'}]):path.includes('choices/properties/')?page([{id:2,name:'Boutique test',rent_xof:35000,container:false}]):page([]));
  vi.mocked(leaseMutate).mockResolvedValue({});
  render(<LeasePanel org={org}/>);
  fireEvent.click(screen.getByRole('button',{name:'Nouveau bail'}));
  fireEvent.click(await screen.findByRole('button',{name:'Locataire test'}));
  fireEvent.click(await screen.findByRole('button',{name:'Boutique test'}));
  fireEvent.change(screen.getByLabelText('Date de début'),{target:{value:'2026-11-30'}});
  fireEvent.click(screen.getByRole('button',{name:'Enregistrer'}));
  await waitFor(()=>expect(leaseMutate).toHaveBeenCalledWith('org/',expect.objectContaining({tenant_id:1,property_id:2,rent_xof:35000}),'POST'));
 });
 it('shows templates to the founder and creates a model',async()=>{
  vi.mocked(leaseGet).mockResolvedValue(page([]));vi.mocked(leaseMutate).mockResolvedValue({});
  render(<LeasePanel org={org}/>);
  fireEvent.click(screen.getByRole('button',{name:'Modèles de contrats'}));
  fireEvent.click(screen.getByRole('button',{name:'Nouveau modèle'}));
  fireEvent.change(screen.getByLabelText('Nom du modèle'),{target:{value:'Standard'}});
  fireEvent.click(screen.getByRole('button',{name:'Enregistrer'}));
  await waitFor(()=>expect(leaseMutate).toHaveBeenCalledWith('org/templates/',expect.objectContaining({name:'Standard'}),'POST'));
 });
 it('does not show new lease to a validation-only collaborator',()=>{
  vi.mocked(leaseGet).mockResolvedValue(page([]));
  render(<LeasePanel org={{...org,is_owner:false,permissions:['lease.validate','property.view','tenant.view']}}/>);
  expect(screen.queryByRole('button',{name:'Nouveau bail'})).toBeNull();
  expect(screen.queryByRole('button',{name:'Modèles de contrats'})).toBeNull();
 });
});
