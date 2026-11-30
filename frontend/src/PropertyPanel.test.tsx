import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor} from '@testing-library/react';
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
