import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor} from '@testing-library/react';
import LeasePanel from './LeasePanel';
import {ClausePreview} from './TemplateEditor';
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
 },15000);
 it('shows templates to the founder and creates a model',async()=>{
  vi.mocked(leaseGet).mockResolvedValue(page([]));vi.mocked(leaseMutate).mockResolvedValue({});
  render(<LeasePanel org={org}/>);
  fireEvent.click(screen.getByRole('button',{name:'Modèles de contrats'}));
  fireEvent.click(screen.getByRole('button',{name:'Nouveau modèle'}));
  fireEvent.change(screen.getByLabelText('Nom du modèle'),{target:{value:'Standard'}});
  fireEvent.click(screen.getByRole('button',{name:'Enregistrer'}));
  await waitFor(()=>expect(leaseMutate).toHaveBeenCalledWith('org/templates/',expect.objectContaining({name:'Standard'}),'POST'));
 });
 it('loads a predefined model and previews formatted clauses before saving',async()=>{
  vi.mocked(leaseGet).mockResolvedValue(page([]));vi.mocked(leaseMutate).mockResolvedValue({});
  render(<LeasePanel org={org}/>);
  fireEvent.click(screen.getByRole('button',{name:'Modèles de contrats'}));
  fireEvent.click(screen.getByRole('button',{name:'Nouveau modèle'}));
  fireEvent.change(screen.getByLabelText('Modèle proposé'),{target:{value:'commerce'}});
  fireEvent.click(screen.getByRole('button',{name:'Utiliser ce modèle'}));
  expect((screen.getByLabelText('Nom du modèle') as HTMLInputElement).value).toBe('Location commerciale');
  fireEvent.click(screen.getByRole('button',{name:'Aperçu A4'}));
  expect(screen.getByRole('region',{name:'Aperçu A4'}).textContent).toContain('Article 1');
  fireEvent.click(screen.getByRole('button',{name:'Enregistrer'}));
  await waitFor(()=>expect(leaseMutate).toHaveBeenCalledWith('org/templates/',expect.objectContaining({clauses:expect.stringContaining('#!immo-clauses-v1')}),'POST'));
 });
 it('duplicates a template without editing the original',async()=>{
  vi.mocked(leaseGet).mockResolvedValue(page([{id:1,name:'Standard',header:'Adresse',clauses:'Clause originale',active:true,has_logo:false}]));
  vi.mocked(leaseMutate).mockResolvedValue({});
  render(<LeasePanel org={org}/>);
  fireEvent.click(screen.getByRole('button',{name:'Modèles de contrats'}));
  fireEvent.click(await screen.findByRole('button',{name:'Dupliquer'}));
  expect((screen.getByLabelText('Nom du modèle') as HTMLInputElement).value).toContain('copie');
  fireEvent.click(screen.getByRole('button',{name:'Enregistrer'}));
  await waitFor(()=>expect(leaseMutate).toHaveBeenCalledWith('org/templates/',expect.objectContaining({clauses:'Clause originale'}),'POST'));
 });
 it('does not show new lease to a validation-only collaborator',()=>{
  vi.mocked(leaseGet).mockResolvedValue(page([]));
  render(<LeasePanel org={{...org,is_owner:false,permissions:['lease.validate','property.view','tenant.view']}}/>);
  expect(screen.queryByRole('button',{name:'Nouveau bail'})).toBeNull();
  expect(screen.queryByRole('button',{name:'Modèles de contrats'})).toBeNull();
 });
});

it('renders legacy article titles without interpreting arbitrary text as HTML',()=>{
 render(<ClausePreview formatted={false} value={'**Article 1 — Objet**\nTexte <script>test</script>.\n**Article 8 — Litiges'}/>);
 expect(screen.getByRole('heading',{name:'Article 1 — Objet'})).toBeTruthy();
 expect(screen.getByRole('heading',{name:'Article 8 — Litiges'})).toBeTruthy();
 expect(screen.getByText('Texte <script>test</script>.')).toBeTruthy();
});

it('prefills a chosen tenant but does not create a lease automatically',async()=>{
 vi.mocked(leaseGet).mockImplementation(async path=>path.includes('choices/properties/')?page([{id:2,name:'Boutique test',rent_xof:35000,container:false}]):page([]));
 vi.mocked(leaseMutate).mockResolvedValue({});
 render(<LeasePanel org={org} initialCreate initialTenant={{id:42,name:'Awa Diallo'}}/>);
 expect(screen.getByRole('dialog',{name:'Nouveau bail'})).toBeTruthy();
 expect(screen.getByText('Awa Diallo')).toBeTruthy();
 expect(leaseMutate).not.toHaveBeenCalled();
 fireEvent.click(await screen.findByRole('button',{name:'Boutique test'}));
 fireEvent.change(screen.getByLabelText('Date de début'),{target:{value:'2026-11-30'}});
 fireEvent.click(screen.getByRole('button',{name:'Enregistrer'}));
 await waitFor(()=>expect(leaseMutate).toHaveBeenCalledWith('org/',expect.objectContaining({tenant_id:42,property_id:2,rent_xof:35000}),'POST'));
});
