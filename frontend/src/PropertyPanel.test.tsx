import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor,within} from '@testing-library/react';
import PropertyPanel from './PropertyPanel';
import {propertyGet,propertyMutate} from './propertyApi';
import type {Organization} from './organizations';
vi.mock('./propertyApi',async(original)=>({...await original<typeof import('./propertyApi')>(),propertyGet:vi.fn(),propertyMutate:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
const org:Organization={id:'org',name:'Agence test',kind:'agency',is_owner:true,permissions:['property.view','property.create','property.update']};
const branch={id:1,name:'Siège principal',city:'Bamako',address:'',is_main:true,active:true};
describe('P06 property inventory',()=>{
 it('creates a property with explicit branch and location',async()=>{
  vi.mocked(propertyGet).mockImplementation(async(path)=>path.endsWith('context/')?{branches:[branch],owner:true,usage:{max_agencies:1,max_properties:0}}:{items:[],count:0,page:1,pages:1});
  vi.mocked(propertyMutate).mockResolvedValue({});
  render(<PropertyPanel org={org} tab="properties"/>);
  const button=await screen.findByRole('button',{name:'Nouveau bien'});
  await waitFor(()=>expect(button.hasAttribute('disabled')).toBe(false));
  fireEvent.click(button);
  expect(screen.getByRole('dialog',{name:'Nouveau bien'}).classList.contains('premium-dialog-wide')).toBe(true);
  expect(screen.getByRole('region',{name:'Informations générales'})).toBeTruthy();
  expect(screen.getByRole('region',{name:'Localisation et détails'})).toBeTruthy();
  fireEvent.change(screen.getByLabelText('Nom du bien'),{target:{value:'Villa test'}});
  fireEvent.change(screen.getByLabelText('Région'),{target:{value:'Bamako'}});
  fireEvent.change(screen.getByLabelText('Ville',{exact:true}),{target:{value:'Bamako'}});
  fireEvent.click(screen.getByRole('button',{name:'Enregistrer'}));
  await waitFor(()=>expect(propertyMutate).toHaveBeenCalledWith('org/',expect.objectContaining({name:'Villa test',branch_id:1,city:'Bamako'}),'POST'));
 });
 it('cancels the wide property form without sending data',async()=>{
  vi.mocked(propertyGet).mockImplementation(async(path)=>path.endsWith('context/')?{branches:[branch],owner:true}:{items:[],count:0,page:1,pages:1});
  render(<PropertyPanel org={org} tab="properties"/>);
  const button=await screen.findByRole('button',{name:'Nouveau bien'});
  await waitFor(()=>expect(button.hasAttribute('disabled')).toBe(false));
  fireEvent.click(button);
  fireEvent.change(screen.getByLabelText('Nom du bien'),{target:{value:'Brouillon'}});
  fireEvent.click(screen.getByRole('button',{name:'Annuler'}));
  expect(screen.queryByRole('dialog',{name:'Nouveau bien'})).toBeNull();
  expect(propertyMutate).not.toHaveBeenCalled();
 });
 it('does not display creation to a read-only agent',async()=>{
  vi.mocked(propertyGet).mockImplementation(async(path)=>path.endsWith('context/')?{branches:[],owner:false}:{items:[],count:0,page:1,pages:1});
  render(<PropertyPanel org={{...org,is_owner:false,permissions:['property.view']}} tab="properties"/>);
  await screen.findByText('Aucun élément pour le moment.');
  expect(screen.queryByRole('button',{name:'Nouveau bien'})).toBeNull();
 });
});

it('displays populated legacy and sale-protected properties and their details',async()=>{
 const house={id:11,reference:'old-ref',name:'Villa existante',kind:'villa',status:'available',rent_xof:35000,sale_xof:2500000,area_m2:300,description:'',branch,region:'Bamako',city:'Bamako',commune:'',district:'',landmark:'',latitude:null,longitude:null,container:false,unit_count:0,photos:[]};
 const sold={...house,id:12,reference:'sold-ref',name:'Maison vendue',status:'sold',photos:[5]};
 vi.mocked(propertyGet).mockImplementation(async(path)=>path.endsWith('context/')?{branches:[branch],owner:true}:path==='org/12/'?sold:path.includes('/units/')?{items:[],count:0,page:1,pages:1}:{items:[house,sold],count:2,page:1,pages:1});
 render(<PropertyPanel org={org} tab="properties"/>);
 await screen.findByText('Villa existante');expect(screen.getByText('Maison vendue')).toBeTruthy();
 expect(screen.getByRole('img',{name:'Maison vendue'})).toBeTruthy();
 fireEvent.click(screen.getAllByRole('button',{name:'Détails'})[1]);
 fireEvent.click(await screen.findByText('Référence technique'));
 await screen.findByText('Référence : sold-ref');
 expect(screen.queryByRole('button',{name:'Modifier'})).toBeNull();
 expect(screen.queryByRole('alert')).toBeNull();
});


it('records a door with its own residential layout, bathroom and rent',async()=>{
 const house={id:11,reference:'residence-ref',name:'Résidence Diarra',kind:'building',status:'available',rent_xof:0,sale_xof:0,area_m2:null,description:'',branch,region:'Bamako',city:'Bamako',commune:'',district:'Sogoniko',landmark:'',latitude:null,longitude:null,container:true,unit_count:0,photos:[]};
 vi.mocked(propertyGet).mockImplementation(async path=>path.endsWith('context/')?{branches:[branch],owner:true}:path==='org/11/'?house:path.includes('/units/')?{items:[],count:0,page:1,pages:1}:{items:[house],count:1,page:1,pages:1});
 vi.mocked(propertyMutate).mockResolvedValue({});
 render(<PropertyPanel org={org} tab="properties"/>);
 await screen.findByText('Résidence Diarra');
 fireEvent.click(screen.getByRole('button',{name:'Détails'}));
 fireEvent.click(await screen.findByRole('button',{name:'Ajouter',exact:true}));
 fireEvent.change(screen.getByLabelText('Nom du logement'),{target:{value:'Porte 05'}});
 fireEvent.click(screen.getByRole('button',{name:'2 chambres-salon'}));
 expect((screen.getByLabelText('Nombre de chambres') as HTMLInputElement).value).toBe('2');
 expect((screen.getByLabelText('Nombre de salons') as HTMLInputElement).value).toBe('1');
 fireEvent.change(screen.getByLabelText('Emplacement de la douche'),{target:{value:'inside'}});
 fireEvent.change(screen.getByLabelText('Accès à la douche'),{target:{value:'private'}});
 fireEvent.change(screen.getByLabelText('Loyer mensuel (FCFA)'),{target:{value:'75000'}});
 fireEvent.change(screen.getByLabelText('Description'),{target:{value:'Cour commune'}});
 fireEvent.click(screen.getByRole('button',{name:'Enregistrer'}));
 await waitFor(()=>expect(propertyMutate).toHaveBeenCalledWith('org/11/units/',expect.objectContaining({name:'Porte 05',bedrooms:2,living_rooms:1,bathroom_location:'inside',bathroom_access:'private',rent_xof:75000,description:'Cour commune'}),'POST'));
});


describe('P19F property detail redesign',()=>{
 const residence={id:11,reference:'residence-ref',name:'Résidence Diarra',kind:'building',status:'available',rent_xof:45000,sale_xof:500000,area_m2:50,description:'Cour calme',branch,region:'Bamako',city:'Bamako',commune:'Commune 6',district:'Sogoniko',landmark:'Près de la mosquée',latitude:'12.640854',longitude:'-7.995340',container:true,unit_count:2,photos:[5]};
 const door={id:51,reference:'door-ref',name:'Porte 01',kind:'room',status:'available',rent_xof:35000,sale_xof:0,area_m2:20,description:'Cuisine extérieure',bedrooms:2,living_rooms:1,bathroom_location:'inside',bathroom_access:'private'};
 const sold={...door,id:52,reference:'sold-door-ref',name:'Porte 02',status:'sold',sale_xof:500000};
 function mockDetails(){
  vi.mocked(propertyGet).mockImplementation(async path=>path.endsWith('context/')?{branches:[branch],owner:true}:path==='org/11/'?residence:path.includes('/units/')?{items:[door,sold],count:2,page:1,pages:1}:{items:[residence],count:1,page:1,pages:1});
 }
 it('groups actual characteristics, reveals references and preserves editing protections',async()=>{
  mockDetails();render(<PropertyPanel org={org} tab="properties"/>);
  fireEvent.click(await screen.findByRole('button',{name:'Détails'}));
  const dialog=await screen.findByRole('dialog',{name:'Détails du bien'});
  expect(await within(dialog).findByRole('region',{name:'Informations et localisation'})).toBeTruthy();
  expect(within(dialog).getByRole('region',{name:'Photos du bien'})).toBeTruthy();
  const region=await within(dialog).findByRole('region',{name:'Logements et portes'});
  await within(region).findByRole('heading',{name:'Porte 01'});
  const cards=within(region).getAllByRole('article');
  expect(within(cards[0]).getByText('2 chambres')).toBeTruthy();
  expect(within(cards[0]).getByText('1 salon')).toBeTruthy();
  expect(within(cards[0]).getByText('Douche intérieure privée')).toBeTruthy();
  expect(within(cards[0]).getByText('Cuisine extérieure')).toBeTruthy();
  fireEvent.click(within(cards[0]).getByText('Plus de détails'));
  expect(cards[0].querySelector('details')?.open).toBe(true);
  expect(within(cards[0]).getByText('Référence : door-ref')).toBeTruthy();
  expect(within(cards[1]).queryByRole('button',{name:'Modifier'})).toBeNull();
  expect(within(region).queryByRole('button',{name:'Page suivante'})).toBeNull();
  fireEvent.click(within(cards[0]).getByRole('button',{name:'Modifier'}));
  expect((await within(dialog).findByLabelText('Nom du logement') as HTMLInputElement).value).toBe('Porte 01');
  expect(propertyMutate).not.toHaveBeenCalled();
 });
 it('keeps detail consultation read-only for agents without edit or create permissions',async()=>{
  mockDetails();render(<PropertyPanel org={{...org,is_owner:false,permissions:['property.view']}} tab="properties"/>);
  fireEvent.click(await screen.findByRole('button',{name:'Détails'}));
  const dialog=await screen.findByRole('dialog',{name:'Détails du bien'});
  await within(dialog).findByRole('heading',{name:'Porte 01'});
  expect(within(dialog).queryByRole('button',{name:'Modifier'})).toBeNull();
  expect(within(dialog).queryByRole('button',{name:'Ajouter',exact:true})).toBeNull();
  expect(within(dialog).queryByLabelText('Photo JPEG ou PNG (2 Mio maximum)')).toBeNull();
  expect(within(dialog).queryByRole('button',{name:'Retirer la photo 1'})).toBeNull();
  expect(propertyMutate).not.toHaveBeenCalled();
 });
});
