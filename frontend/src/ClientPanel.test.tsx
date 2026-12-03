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


it('requires confirmation and a reason to remove a mistaken landlord relation',async()=>{
 const client={id:3,reference:'12345678-1234',name:'Client test',kind:'person',first_name:'Client',last_name:'test',company_name:'',phone:'',whatsapp:'',email:'',address:'',is_landlord:true,is_tenant:true,active:true};
 vi.mocked(clientGet).mockImplementation(async path=>path.includes('documents/')?[]:path==='org/landlord/3/'?client:{items:[client],count:1,page:1,pages:1});
 vi.mocked(clientMutate).mockResolvedValue({...client,is_landlord:false});
 render(<ClientPanel org={org} tab="landlords"/>);
 expect(await screen.findByText('Bailleur et locataire')).toBeTruthy();
 fireEvent.click(screen.getByRole('button',{name:'Détails'}));
 fireEvent.click(await screen.findByRole('button',{name:'Retirer la relation bailleur'}));
 const confirm=screen.getByRole('button',{name:'Confirmer le retrait'}) as HTMLButtonElement;
 expect(confirm.disabled).toBe(true);
 expect(clientMutate).not.toHaveBeenCalled();
 fireEvent.change(screen.getByLabelText('Motif du retrait'),{target:{value:'Ajout par erreur'}});
 fireEvent.click(confirm);
 await waitFor(()=>expect(clientMutate).toHaveBeenCalledWith('org/landlord/3/role/',{role:'landlord',action:'remove',reason:'Ajout par erreur'}));
 await waitFor(()=>expect(screen.queryByRole('dialog')).toBeNull());
});
it('does not add a second relation before confirmation',async()=>{
 const client={id:3,reference:'12345678-1234',name:'Client test',kind:'person',first_name:'Client',last_name:'test',company_name:'',phone:'',whatsapp:'',email:'',address:'',is_landlord:false,is_tenant:true,active:true};
 vi.mocked(clientGet).mockImplementation(async path=>path.includes('documents/')?[]:path==='org/tenant/3/'?client:{items:[client],count:1,page:1,pages:1});
 render(<ClientPanel org={org} tab="tenants"/>);
 fireEvent.click(await screen.findByRole('button',{name:'Détails'}));
 fireEvent.click(await screen.findByRole('button',{name:'Ajouter la relation bailleur'}));
 expect(screen.getByRole('button',{name:'Confirmer l’ajout'})).toBeTruthy();
 expect(clientMutate).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Annuler'}));
 expect(clientMutate).not.toHaveBeenCalled();
});

it('adds a second relationship only after explicit confirmation',async()=>{
 const client={id:3,reference:'12345678-1234',name:'Client test',kind:'person',first_name:'Client',last_name:'test',company_name:'',phone:'',whatsapp:'',email:'',address:'',is_landlord:false,is_tenant:true,active:true};
 vi.mocked(clientGet).mockImplementation(async path=>path.includes('documents/')?[]:path==='org/tenant/3/'?client:{items:[client],count:1,page:1,pages:1});
 vi.mocked(clientMutate).mockResolvedValue({...client,is_landlord:true});
 render(<ClientPanel org={org} tab="tenants"/>);
 fireEvent.click(await screen.findByRole('button',{name:'Détails'}));
 fireEvent.click(await screen.findByRole('button',{name:'Ajouter la relation bailleur'}));
 expect(clientMutate).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Confirmer l’ajout'}));
 await waitFor(()=>expect(clientMutate).toHaveBeenCalledWith('org/tenant/3/role/',{role:'landlord',action:'add',confirmed:true}));
});

it('opens the quick tenant form and offers a lease only after successful creation',async()=>{
 vi.mocked(clientGet).mockResolvedValue({items:[],count:0,page:1,pages:1});
 vi.mocked(clientMutate).mockResolvedValue({id:42,name:'Awa Diallo',active:true});
 const onCreateLease=vi.fn();
 render(<ClientPanel org={org} tab="tenants" initialCreate onCreateLease={onCreateLease}/>);
 expect(screen.getByRole('dialog',{name:'Nouveau locataire'})).toBeTruthy();
 fireEvent.change(screen.getByLabelText('Prénom'),{target:{value:'Awa'}});
 fireEvent.change(screen.getByLabelText('Nom',{exact:true}),{target:{value:'Diallo'}});
 fireEvent.click(screen.getByRole('button',{name:'Enregistrer'}));
 const next=await screen.findByRole('button',{name:'Créer son bail'});
 expect(onCreateLease).not.toHaveBeenCalled();
 fireEvent.click(next);
 expect(onCreateLease).toHaveBeenCalledWith({id:42,name:'Awa Diallo'});
});
