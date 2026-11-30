import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor} from '@testing-library/react';
import ClientPanel from './ClientPanel';
import {clientGet,clientMutate} from './clientApi';
import type {Organization} from './organizations';
vi.mock('./clientApi',async(original)=>({...await original<typeof import('./clientApi')>(),clientGet:vi.fn(),clientMutate:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
const org:Organization={id:'org',name:'Agence test',kind:'agency',is_owner:true,permissions:['property.landlord.view','property.landlord.manage','tenant.view','tenant.manage','property.mandate.manage']};
describe('P07 client directory',()=>{
 it('creates a landlord using the horizontal form',async()=>{
  vi.mocked(clientGet).mockResolvedValue({items:[],count:0,page:1,pages:1});
  vi.mocked(clientMutate).mockResolvedValue({});
  render(<ClientPanel org={org} tab="landlords"/>);
  fireEvent.click(screen.getByRole('button',{name:'Nouveau bailleur'}));
  expect(screen.getByRole('dialog',{name:'Nouveau bailleur'}).classList.contains('premium-dialog-wide')).toBe(true);
  fireEvent.change(screen.getByLabelText('Prénom'),{target:{value:'Moussa'}});
  fireEvent.change(screen.getByLabelText('Nom',{exact:true}),{target:{value:'Traoré'}});
  fireEvent.click(screen.getByRole('button',{name:'Enregistrer'}));
  await waitFor(()=>expect(clientMutate).toHaveBeenCalledWith('org/landlord/',expect.objectContaining({kind:'person',first_name:'Moussa',last_name:'Traoré'}),'POST'));
 });
 it('explains the official company name in plain French',()=>{
  vi.mocked(clientGet).mockResolvedValue({items:[],count:0,page:1,pages:1});
  render(<ClientPanel org={org} tab="landlords"/>);
  fireEvent.click(screen.getByRole('button',{name:'Nouveau bailleur'}));
  fireEvent.change(screen.getByLabelText('Type de client'),{target:{value:'company'}});
  expect(screen.getByLabelText(/Nom officiel de l’entreprise/)).toBeTruthy();
  expect(screen.queryByLabelText('Prénom')).toBeNull();
 });
 it('hides creation for a read-only tenant agent',async()=>{
  vi.mocked(clientGet).mockResolvedValue({items:[],count:0,page:1,pages:1});
  render(<ClientPanel org={{...org,is_owner:false,permissions:['tenant.view']}} tab="tenants"/>);
  await screen.findByText('Aucun client pour le moment.');
  expect(screen.queryByRole('button',{name:'Nouveau locataire'})).toBeNull();
 });
 it('shows private fields only for the director',()=>{
  vi.mocked(clientGet).mockResolvedValue({items:[],count:0,page:1,pages:1});
  render(<ClientPanel org={{...org,is_owner:false,permissions:['tenant.view','tenant.manage']}} tab="tenants"/>);
  fireEvent.click(screen.getByRole('button',{name:'Nouveau locataire'}));
  expect(screen.queryByLabelText('Numéro de pièce (facultatif)')).toBeNull();
  expect(screen.getByLabelText('Téléphone')).toBeTruthy();
 });
});
