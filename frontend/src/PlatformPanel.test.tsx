import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor} from '@testing-library/react';
import PlatformPanel from './PlatformPanel';
import {platformGet,platformMutate} from './platform';
vi.mock('./platform',async(importOriginal)=>({...await importOriginal<typeof import('./platform')>(),platformGet:vi.fn(),platformMutate:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
describe('P05 platform',()=>{
 it('renders real dashboard counts',async()=>{
  vi.mocked(platformGet).mockResolvedValue({agencies:11,owners:3,users:20,active_organizations:14,pending:2,verified:0,subscriptions:0,signups:[]});
  render(<PlatformPanel tab="home" onPasswordChanged={()=>{}}/>);
  expect(await screen.findByText('11')).toBeTruthy();
  expect(screen.getByText('Agences immobilières')).toBeTruthy();
 });
 it('requires a reason before suspending a user',async()=>{
  vi.mocked(platformGet).mockResolvedValue({items:[{id:7,name:'Client test',email:'test@example.invalid',kind:'client',active:true,mfa:false,protected:false}],page:1,pages:1,count:1});
  vi.mocked(platformMutate).mockResolvedValue({});
  render(<PlatformPanel tab="platform-users" onPasswordChanged={()=>{}}/>);
  fireEvent.click(await screen.findByRole('button',{name:'Suspendre'}));
  expect(screen.getByLabelText('Motif de la décision')).toBeTruthy();
  expect(platformMutate).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText('Motif de la décision'),{target:{value:'Contrôle'}});
  fireEvent.click(screen.getByRole('button',{name:'Confirmer'}));
  await waitFor(()=>expect(platformMutate).toHaveBeenCalledWith('users/7/',{active:false,reason:'Contrôle'},'PATCH'));
 });
});

describe('P05 plan configuration',()=>{
 it('saves selected modules and explicit limits',async()=>{
  vi.mocked(platformGet).mockImplementation(async(path)=>path==='plans/catalog/'?{modules:{property:'Patrimoine immobilier',rental:'Locataires et loyers'}}:{items:[],count:0,page:1,pages:1});
  vi.mocked(platformMutate).mockResolvedValue({});
  render(<PlatformPanel tab="plans" onPasswordChanged={()=>{}}/>);
  await screen.findByLabelText('Patrimoine immobilier');
  fireEvent.change(screen.getByLabelText('Nom'),{target:{value:'Essentiel'}});
  fireEvent.change(screen.getByLabelText('Prix mensuel (FCFA)'),{target:{value:'10000'}});
  fireEvent.change(screen.getByLabelText('Prix annuel (FCFA)'),{target:{value:'100000'}});
  fireEvent.change(screen.getByLabelText('Collaborateurs actifs et invitations'),{target:{value:'2'}});
  fireEvent.click(screen.getByLabelText('Patrimoine immobilier'));
  fireEvent.click(screen.getByRole('button',{name:'Créer la formule'}));
  await waitFor(()=>expect(platformMutate).toHaveBeenCalledWith('plans/',{name:'Essentiel',monthly_xof:10000,annual_xof:100000,pricing_kind:'paid',published:false,trial_days:0,modules:['property'],max_agencies:1,max_agents:2,max_properties:null,max_listings:null,max_roles:null,max_parcels:null,max_lots:null,max_clients:null,max_contracts:null,max_templates:null,max_documents:null,max_leases:null,max_social_housing:null,max_rent_to_own:null},'POST'));
 });
});

describe('P16 administrative subscription',()=>{
 it('suggests a month, validates in French and assigns only with a reason',async()=>{
  const org={id:'org1',name:'Agence test',kind:'agency',active:true,verification:'approved',created_at:'2026-11-30T10:00:00Z',founder:{email:'test@example.invalid'},subscription:null,dossier:null};
  vi.mocked(platformGet).mockImplementation(async(path)=>path==='organizations/org1/'?org:path.startsWith('plans/')?{items:[{id:1,name:'Premium',pricing_kind:'paid',monthly_xof:25000}],count:1,page:1,pages:1}:{items:[org],count:1,page:1,pages:1});
  vi.mocked(platformMutate).mockResolvedValue({});
  render(<PlatformPanel tab="agencies" onPasswordChanged={()=>{}}/>);
  fireEvent.click(await screen.findByRole('button',{name:'Voir le dossier'}));
  await screen.findByRole('option',{name:/Premium/});
  fireEvent.change(screen.getByLabelText('Formule'),{target:{value:'1'}});
  const start=screen.getByLabelText(/^Début/) as HTMLInputElement;
  const end=screen.getByLabelText(/^Fin/) as HTMLInputElement;
  expect(start.value).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  fireEvent.change(start,{target:{value:'2026-12-01'}});
  expect(end.value).toBe('2027-01-01');
  fireEvent.click(screen.getByRole('button',{name:'Attribuer la formule'}));
  expect((await screen.findByRole('alert')).textContent).toContain('Renseignez le motif');
  expect(platformMutate).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText('Motif'),{target:{value:'Test administratif'}});
  fireEvent.click(screen.getByRole('button',{name:'Attribuer la formule'}));
  await waitFor(()=>expect(platformMutate).toHaveBeenCalledWith('organizations/org1/subscription/',{plan_id:1,starts_on:'2026-12-01',ends_on:'2027-01-01',reason:'Test administratif'}));
 });
});


it('edits monthly and annual prices separately from existing conditions',async()=>{
 const premium={id:1,name:'Premium',pricing_kind:'paid',monthly_xof:25000,annual_xof:250000,published:true,active:true,trial_days:14,modules:['property']};
 vi.mocked(platformGet).mockImplementation(async path=>path==='plans/catalog/'?{modules:{property:'Patrimoine immobilier'}}:{items:[premium],count:1,page:1,pages:1});
 vi.mocked(platformMutate).mockResolvedValue({});
 render(<PlatformPanel tab="plans" onPasswordChanged={()=>{}}/>);
 fireEvent.click(await screen.findByRole('button',{name:'Modifier les tarifs'}));
 fireEvent.change(screen.getByLabelText('Prix mensuel (FCFA)'),{target:{value:'30000'}});
 fireEvent.change(screen.getByLabelText('Prix annuel (FCFA)'),{target:{value:'300000'}});
 expect(screen.queryByLabelText('Nom')).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Enregistrer les tarifs'}));
 await waitFor(()=>expect(platformMutate).toHaveBeenCalledWith('plans/1/',{monthly_xof:30000,annual_xof:300000},'PATCH'));
});
