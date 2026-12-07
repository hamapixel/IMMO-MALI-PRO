import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, fireEvent, waitFor } from '@testing-library/react';
import Workspace from './Workspace';
import {paymentPost} from './subscriptionApi';
vi.mock('./subscriptionApi',async original=>({...await original<typeof import('./subscriptionApi')>(),paymentPost:vi.fn()}));
import { getOrganizations,getOrg,mutateOrg } from './organizations';
import {propertyGet} from './propertyApi';
import {saleGet} from './saleApi';
vi.mock('./propertyApi',async(original)=>({...await original<typeof import('./propertyApi')>(),propertyGet:vi.fn()}));
vi.mock('./saleApi',async(original)=>({...await original<typeof import('./saleApi')>(),saleGet:vi.fn()}));
vi.mock('./organizations',()=>({getOrganizations:vi.fn(),getOrg:vi.fn(),mutateOrg:vi.fn()}));
afterEach(()=>{cleanup();sessionStorage.clear();history.replaceState(null,'','/');vi.resetAllMocks();});
const user={id:1,name:'BARIKA IMMO',account_type:'agency' as const,mfa_enabled:true};
const org={id:'abc',name:'BARIKA IMMO',kind:'agency' as const,is_owner:true,permissions:['role.manage','property.view']};
function renderSpace(){return render(<Workspace user={user} onLogout={vi.fn()} onReauthenticate={vi.fn()} busy={false} error=""/>);}
describe('workspace P03',()=>{
 it('shows founder navigation and creates a role',async()=>{
  vi.mocked(getOrganizations).mockResolvedValue([org]);
  vi.mocked(getOrg).mockResolvedValue({roles:[],catalog:{'property.view':'Consulter les biens'}});
  vi.mocked(mutateOrg).mockResolvedValue({});
  renderSpace();fireEvent.click(await screen.findByRole('button',{name:'Rôles et permissions'}));
  fireEvent.change(screen.getByLabelText('Nom du rôle'),{target:{value:'Agent terrain'}});
  fireEvent.click(await screen.findByLabelText('Consulter les biens'));
  fireEvent.click(screen.getByRole('button',{name:'Enregistrer le rôle'}));
  await waitFor(()=>expect(mutateOrg).toHaveBeenCalledWith('abc/roles/',{name:'Agent terrain',permissions:['property.view']},'POST'));
 });
 it('does not show administration navigation for an employee',async()=>{
  vi.mocked(getOrganizations).mockResolvedValue([{...org,is_owner:false,permissions:['property.view']}]);
  renderSpace();await screen.findByText(/Accès collaborateur/);
  expect(screen.queryByRole('button',{name:'Personnel'})).toBeNull();
  expect(screen.queryByRole('button',{name:'Rôles et permissions'})).toBeNull();
 });
 it('accepts an invitation and requests new authentication',async()=>{
  vi.mocked(getOrganizations).mockResolvedValue([]);
  vi.mocked(mutateOrg).mockResolvedValue({state:'reauthenticate'});
  const reauth=vi.fn();
  render(<Workspace user={{...user,account_type:'client'}} initialNavigation={{orgId:'',tab:'join'}} onLogout={vi.fn()} onReauthenticate={reauth} busy={false} error=""/>);
  // Enter the professional workspace directly for invitation tests.
  const field=await screen.findByLabelText('Lien ou code d’invitation');
  const token='a'.repeat(43);fireEvent.change(field,{target:{value:token}});
  fireEvent.click(screen.getByRole('button',{name:'Accepter l’invitation'}));
  await waitFor(()=>expect(reauth).toHaveBeenCalledOnce());
  expect(mutateOrg).toHaveBeenCalledWith('invitations/accept/',{token});
 });
});

describe('design P04',()=>{
 it('collapses and expands the sidebar',async()=>{
  vi.mocked(getOrganizations).mockResolvedValue([org]);
  renderSpace();await screen.findByRole('button',{name:'Personnel'});
  fireEvent.click(screen.getByRole('button',{name:'Réduire le menu'}));
  expect(document.querySelector('.sidebar-collapsed')).not.toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Développer le menu'}));
  expect(document.querySelector('.sidebar-collapsed')).toBeNull();
 });
 it('filters roles and paginates without changing permissions',async()=>{
  vi.mocked(getOrganizations).mockResolvedValue([org]);
  vi.mocked(getOrg).mockResolvedValue({roles:Array.from({length:10},(_,i)=>({id:i+1,name:'Rôle '+(i+1),permissions:[]})),catalog:{}});
  renderSpace();fireEvent.click(await screen.findByRole('button',{name:'Rôles et permissions'}));
  await screen.findByText('Rôle 1',{exact:true});expect(screen.queryByText('Rôle 10',{exact:true})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Page suivante'}));
  expect(screen.getByText('Rôle 10',{exact:true})).toBeTruthy();
  fireEvent.change(screen.getByLabelText('Rechercher un rôle'),{target:{value:'Rôle 2'}});
  expect(screen.getByText('Rôle 2',{exact:true})).toBeTruthy();expect(screen.queryByText('Rôle 10',{exact:true})).toBeNull();
 });
});

it('loads populated property, sales and property again through the real lazy workspace',async()=>{
 vi.mocked(getOrganizations).mockResolvedValue([{...org,permissions:['property.view','land.view','land.sell']}]);
 const b={id:1,name:'Siège',city:'Bamako',address:'',active:true,is_main:true};
 const p={id:1,reference:'ref',name:'Villa existante',kind:'villa',status:'available',rent_xof:35000,sale_xof:2500000,area_m2:300,description:'',branch:b,region:'Bamako',city:'Bamako',commune:'',district:'',landmark:'',latitude:null,longitude:null,container:false,unit_count:0,photos:[]};
 vi.mocked(propertyGet).mockImplementation(async path=>path.endsWith('context/')?{branches:[b],owner:true}:{items:[p],count:1,page:1,pages:1});
 vi.mocked(saleGet).mockImplementation(async path=>path.includes('overview/')?{count:0,contracted:0,paid:0,remaining:0,late:0,commission:0,seller_remaining:0,remitted:0,branches:[b]}:{items:[],count:0,page:1,pages:1});
 renderSpace();
 // Cold Vite transforms and lazy imports may take longer than the default 1s query timeout.
 fireEvent.click(await screen.findByRole('button',{name:'Patrimoine immobilier'}, {timeout:6000}));
 await screen.findByText('Villa existante',{}, {timeout:6000});
 fireEvent.click(screen.getByRole('button',{name:'Ventes immobilières'}));
 await screen.findByText('Aucune vente enregistrée.',{}, {timeout:6000});
 fireEvent.click(screen.getByRole('button',{name:'Patrimoine immobilier'}));
 await screen.findByText('Villa existante',{}, {timeout:6000});
 expect(screen.queryByText('Cet écran n’a pas pu s’afficher')).toBeNull();
 expect(document.querySelector('.app-loader-mark')).toBeNull();
},25000);

it('shows the actual account, organization and security with permitted profile shortcuts',async()=>{
 vi.mocked(getOrganizations).mockResolvedValue([org]);
 renderSpace();
 fireEvent.click(await screen.findByRole('button',{name:'Mon profil'}));
 expect(screen.getByRole('heading',{name:'Informations du compte'})).toBeTruthy();
 expect(screen.getByRole('heading',{name:'Organisation active'})).toBeTruthy();
 expect(screen.getByText('Double authentification : Activée')).toBeTruthy();
 expect(screen.getByRole('button',{name:'Consulter mon abonnement'})).toBeTruthy();
 expect(screen.getByRole('link',{name:'Voir les annonces publiques'}).getAttribute('href')).toBe('/annonces');
 fireEvent.click(screen.getByRole('button',{name:'Vérifier ma connexion'}));
 expect(await screen.findByRole('heading',{name:'Connexion et synchronisation'})).toBeTruthy();
});
it('does not expose founder shortcuts to collaborators in the profile',async()=>{
 vi.mocked(getOrganizations).mockResolvedValue([{...org,is_owner:false}]);
 renderSpace();await screen.findByText(/Accès collaborateur/);
 fireEvent.click(screen.getByRole('button',{name:'Mon profil'}));
 expect(screen.getByRole('heading',{name:'Informations du compte'})).toBeTruthy();
 expect(screen.queryByRole('button',{name:'Consulter mon abonnement'})).toBeNull();
 expect(screen.queryByRole('button',{name:'Consulter le journal d’audit'})).toBeNull();
});
it('translates audit actions and preserves searchable technical references',async()=>{
 vi.mocked(getOrganizations).mockResolvedValue([org]);
 vi.mocked(getOrg).mockImplementation(async path=>path.endsWith('/audit/')?[
  {id:1,action:'report.exported',actor_id:1,created_at:'2026-12-03T15:00:00Z',target:'report',details:{}},
  {id:2,action:'subscription.assigned',actor_id:2,created_at:'2026-12-03T14:00:00Z',target:'plan',details:{}},
  {id:3,action:'verification.reviewed',actor_id:2,created_at:'2026-12-03T13:00:00Z',target:'dossier',details:{}}
 ]:{roles:[],catalog:{}});
 renderSpace();fireEvent.click(await screen.findByRole('button',{name:'Journal d’audit'}));
 expect(await screen.findByText('Rapport exporté')).toBeTruthy();
 expect(screen.getByText('Abonnement attribué')).toBeTruthy();
 expect(screen.getByText('Décision de vérification administrative')).toBeTruthy();
 expect(screen.getByText('BARIKA IMMO (vous)')).toBeTruthy();
 fireEvent.change(screen.getByLabelText('Rechercher une opération'),{target:{value:'subscription.assigned'}});
 expect(screen.getByText('Abonnement attribué')).toBeTruthy();
 expect(screen.queryByText('Rapport exporté')).toBeNull();
});


it('shows the payment return alone and only loads the workspace after an explicit choice',async()=>{
 const id='12345678-1234-1234-1234-123456789abc';
 history.replaceState(null,'','/?sandbox_return='+id);
 vi.mocked(getOrganizations).mockResolvedValue([org]);
 vi.mocked(getOrg).mockResolvedValue({roles:[],catalog:{}});
 vi.mocked(paymentPost).mockResolvedValue({intent_id:id,organization_id:org.id,amount_xof:5000,state:'completed',sandbox:true,accounting_applied:false,checkout_url:null});
 renderSpace();
 expect(screen.queryByRole('navigation',{name:'Navigation principale'})).toBeNull();
 await screen.findByText('Paiement de test confirmé');
 expect(screen.queryByRole('navigation',{name:'Navigation principale'})).toBeNull();
 expect(getOrganizations).not.toHaveBeenCalled();
 expect(paymentPost).toHaveBeenCalledWith('intents/'+id+'/sandbox/refresh/',{});
 fireEvent.click(screen.getByRole('button',{name:'Accéder à mon logiciel'}));
 await screen.findByRole('navigation',{name:'Navigation principale'});
 expect(getOrganizations).toHaveBeenCalled();
 expect(screen.queryByText('Paiement de test confirmé')).toBeNull();
 expect(location.search).toBe('');
});


it('opens a private invitation link directly and clears it only after acceptance',async()=>{
 const token='a'.repeat(43);
 history.replaceState(null,'','/#invite='+token);
 try{
  vi.mocked(getOrganizations).mockResolvedValue([]);
  vi.mocked(mutateOrg).mockResolvedValue({state:'reauthenticate'});
  const reauth=vi.fn();
  render(<Workspace user={{...user,account_type:'client'}} onLogout={vi.fn()} onReauthenticate={reauth} busy={false} error=""/>);
  const field=await screen.findByLabelText('Lien ou code d’invitation');
  expect(field).toHaveProperty('value',token);
  fireEvent.click(screen.getByRole('button',{name:'Accepter l’invitation'}));
  await waitFor(()=>expect(reauth).toHaveBeenCalledOnce());
  expect(mutateOrg).toHaveBeenCalledWith('invitations/accept/',{token});
  expect(location.hash).toBe('');
 }finally{history.replaceState(null,'','/');}
});
