import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor,within} from '@testing-library/react';
import ReportsPanel from './ReportsPanel';
import {apiFetch} from './sessionEvents';
import type {Organization} from './organizations';

vi.mock('./sessionEvents',()=>({apiFetch:vi.fn()}));
const org:Organization={id:'org',name:'Agence test',kind:'agency',is_owner:true,permissions:['report.financial','cash.view','property.view','tenant.view','rent.collect','land.view']};
const payload={title:'Rapport financier',period:'Période test',headers:['Nature','Montant'],rows:[['Loyer',35000]],metrics:[{label:'Entrées',value:35000,money:true}],totals:[{label:'Total net',value:70000,money:true}],chart:{title:'Évolution des flux',money:true,groups:[{label:'2026-12',values:[{label:'Encaissements',value:35000}]}]},note:'Flux de trésorerie',count:24,page:1,pages:2,branches:[{id:1,name:'Siège'}]};
const response=(data:unknown,status=200)=>Promise.resolve(new Response(JSON.stringify(data),{status,headers:{'Content-Type':'application/json'}}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
describe('P17 reports',()=>{
 it('shows real analytics and totals across pages, and direct PDF with chosen paper',async()=>{
  vi.mocked(apiFetch).mockImplementation(()=>response(payload));
  render(<ReportsPanel org={org}/>);
  const chart=await screen.findByRole('region',{name:'Évolution des flux'});
  expect(within(chart).getByText('Encaissements')).toBeTruthy();
  expect(within(screen.getByRole('region',{name:'Totaux de la sélection'})).getByText('Total net')).toBeTruthy();
  fireEvent.change(screen.getByLabelText('Orientation'),{target:{value:'portrait'}});
  expect(screen.getByRole('link',{name:'Télécharger PDF'}).getAttribute('href')).toContain('export=pdf&paper=portrait');
  expect(screen.getByRole('link',{name:'Excel'}).getAttribute('href')).toContain('export=xlsx');
  expect(screen.getByRole('link',{name:'Impression'}).getAttribute('href')).toContain('export=print');
  fireEvent.click(screen.getByRole('button',{name:'Page suivante'}));
  await waitFor(()=>expect(apiFetch).toHaveBeenCalledWith(expect.stringContaining('page=2'),expect.anything()));
 });
 it('reloads selected period, branch, search and report type',async()=>{
  vi.mocked(apiFetch).mockImplementation(()=>response(payload));
  render(<ReportsPanel org={org}/>);
  await screen.findByRole('link',{name:'Excel'});
  fireEvent.change(screen.getByLabelText('Période'),{target:{value:'custom'}});
  fireEvent.change(screen.getByLabelText('Début'),{target:{value:'2026-11-01'}});
  fireEvent.change(screen.getByLabelText('Fin'),{target:{value:'2026-11-30'}});
  fireEvent.change(screen.getByLabelText('Agence'),{target:{value:'1'}});
  fireEvent.change(screen.getByLabelText('Recherche'),{target:{value:'villa'}});
  await waitFor(()=>expect(apiFetch).toHaveBeenCalledWith(expect.stringContaining('start=2026-11-01&end=2026-11-30&branch=1&q=villa'),expect.anything()));
  fireEvent.click(screen.getByRole('button',{name:'Immobilier'}));
  await waitFor(()=>expect(apiFetch).toHaveBeenCalledWith(expect.stringContaining('/property/'),expect.anything()));
  expect(screen.queryByLabelText('Période')).toBeNull();
 });
 it('does not request reports without the subscription permission',()=>{
  render(<ReportsPanel org={{...org,permissions:['cash.view']}}/>);
  expect(screen.getByText('Aucun rapport autorisé pour ce compte.')).toBeTruthy();
  expect(apiFetch).not.toHaveBeenCalled();
 });
 it('handles empty results and API errors',async()=>{
  vi.mocked(apiFetch).mockImplementationOnce(()=>response({...payload,rows:[],chart:{...payload.chart,groups:[]}})).mockImplementation(()=>response({detail:'Accès refusé.'},403));
  render(<ReportsPanel org={org}/>);
  expect(await screen.findByText('Aucune donnée pour ces filtres.')).toBeTruthy();
  expect(screen.getByText('Aucune activité à représenter pour cette sélection.')).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Actualiser'}));
  expect((await screen.findByRole('alert')).textContent).toContain('Accès refusé.');
  expect(screen.queryByRole('link',{name:'Télécharger PDF'})).toBeNull();
 });
});
