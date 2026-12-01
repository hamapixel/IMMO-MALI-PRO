import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, fireEvent, waitFor } from '@testing-library/react';
import Workspace from './Workspace';
import { getOrganizations,getOrg,mutateOrg } from './organizations';
import {propertyGet} from './propertyApi';
import {saleGet} from './saleApi';
vi.mock('./propertyApi',async(original)=>({...await original<typeof import('./propertyApi')>(),propertyGet:vi.fn()}));
vi.mock('./saleApi',async(original)=>({...await original<typeof import('./saleApi')>(),saleGet:vi.fn()}));
vi.mock('./organizations',()=>({getOrganizations:vi.fn(),getOrg:vi.fn(),mutateOrg:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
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
  const field=await screen.findByLabelText('Code d’invitation');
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
